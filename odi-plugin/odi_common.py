"""Odi eklentisinin ortak parcasi: robotu agda bulma ve ona istek atma.

Sadece Python'un kendi kutuphanelerini kullanir (ek kurulum gerekmez).
Robot adresi su sirayla aranir:
  1. ODI_HOST ortam degiskeni
  2. ~/.odi/config.json icindeki "host"
  3. bu bilgisayarin yerel agini (x.x.x.1-254) tarayip /status'u "robot": "odi" diyen cihaz
Bulunan adres ~/.odi/config.json'a kaydedilir.
"""
import json
import os
import socket
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

HOME = os.path.join(os.path.expanduser("~"), ".odi")
CONFIG = os.path.join(HOME, "config.json")
PORT = 7000


def load_config():
    try:
        with open(CONFIG, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


# Goz ve kulagin ayarlari. ~/.odi/config.json icinde "goz": {...} ve "kulak": {...} ile degistirilir
# (ya da Claude'a "Odi'nin ayarlari" deyip odi_ayarlar araciyla). Degisiklik goz/kulak yeniden baslayinca gecer.
DEFAULTS = {
    "goz": {
        "kamera": 0,                 # kamera numarasi (0, 1, ...)
        "uzaklasma_sn": 5,           # bu kadar sn kimse gorulmezse "masadan kalkti"
        "gelme_sn": 0.8,             # bu kadar sn ust uste gorulurse "geldi"
        "el_salinim": 3,             # el sallama icin en az kac yon degisimi
        "el_pencere_sn": 1.5,        # salinimlar bu sure icinde olmali
        "telefon_tekrar": 3,         # son 2 sn'de kac kez elde telefon gorulmeli
        "telefon_bekleme_sn": 20,    # iki telefon uyarisi arasi en az
        "nesne_her_kac_karede": 2,   # insan/telefon modeli kac karede bir calissin (1 = her kare, daha cok islemci)
    },
    "kulak": {
        "mikrofon": "C270",          # mikrofon adinin bir parcasi
        "model": "small",            # tiny | base | small | medium: kucuk = hizli, buyuk = dogru
        "sessizlik_sn": 0.5,         # konusma bu kadar sessizlikle biter sayilir (kisa = hizli tepki)
        "cekirdek": 0,               # islemci cekirdegi (0 = otomatik)
        "uyanik_kalma_sn": 6,        # yalniz "Odi" dendikten sonra komut bekleme suresi
        "claude": True,              # anlasilmayan cumleleri Claude'a sor
    },
}


HEARTBEAT = os.path.join(HOME, "app_heartbeat")


def watchdog(name):
    """Goz/kulak icin bekci: kamera/mikrofon habersiz acik kalmasin.
    - Bilgisayar uykuya gidip donerse (saat 60 sn'den fazla atlar) program kapanir.
    - Odi uygulamasindan baslatildiysa (ODI_HEARTBEAT) ve uygulama 20 sn'dir sinyal vermiyorsa kapanir."""
    import threading
    import time as _t

    attached = os.environ.get("ODI_HEARTBEAT")

    def hard_exit():
        # Kamera kutuphanesi (DirectShow/MediaPipe) normal cikisi kilitleyebiliyor: sureci aninda sonlandir.
        if os.name == "nt":
            import ctypes
            k = ctypes.windll.kernel32
            k.TerminateProcess.argtypes = [ctypes.c_void_p, ctypes.c_uint]
            k.TerminateProcess(ctypes.c_void_p(-1), 0)  # -1 = bu surec (64 bit tanitici olarak gecmeli)
        os._exit(0)

    def loop():
        last = _t.time()
        while True:
            _t.sleep(2)
            now = _t.time()
            if now - last > 60:
                print(f"{name}: bilgisayar uykudan dondu, kapaniyorum (kamera/mikrofon kapandi).", flush=True)
                hard_exit()
            last = now
            if attached:
                try:
                    age = now - os.path.getmtime(attached)
                except OSError:
                    age = 999
                if age > 20:
                    print(f"{name}: Odi uygulamasi kapandi, ben de kapaniyorum.", flush=True)
                    hard_exit()

    threading.Thread(target=loop, daemon=True).start()


def settings(section):
    """Varsayilanlarin uzerine kullanicinin config.json'daki ayarlari."""
    user = load_config().get(section) or {}
    return {**DEFAULTS[section], **{k: v for k, v in user.items() if k in DEFAULTS[section]}}


def save_config(**kw):
    os.makedirs(HOME, exist_ok=True)
    cfg = {**load_config(), **kw}
    with open(CONFIG, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)
    return cfg


# Odi'de tek liste sayfasi var; gorevler ve seriler ayri ayri burada saklanir ki
# "Odi, gorevlerim" / "Odi, serilerim" her biri kendi listesini acsin.
LISTS = os.path.join(HOME, "listeler.json")


def list_kind(title):
    """Liste basligindan turunu cikarir: 'seriler' ya da 'gorevler'."""
    t = (title or "").lower().translate(str.maketrans("çğıöşü", "cgiosu"))
    return "seriler" if "seri" in t else "gorevler"


def save_list(kind, items, title):
    try:
        with open(LISTS, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        data = {}
    data[kind] = {"items": items, "title": title, "saved": time.strftime("%Y-%m-%d %H:%M")}
    os.makedirs(HOME, exist_ok=True)
    with open(LISTS, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def load_list(kind):
    try:
        with open(LISTS, encoding="utf-8") as f:
            return json.load(f).get(kind)
    except (OSError, ValueError):
        return None


def get(host, path, params=None, timeout=5):
    url = f"http://{host}:{PORT}{path}"
    if params:
        url += "?" + urllib.parse.urlencode(params)
    with urllib.request.urlopen(url, timeout=timeout) as r:
        return json.load(r)


def is_odi(host, timeout=1.5):
    try:
        return get(host, "/status", timeout=timeout).get("robot") == "odi"
    except Exception:
        return False


def local_ips():
    ips = set()
    try:  # varsayilan cikis arayuzu (paket gondermez)
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.255.255.255", 1))
        ips.add(s.getsockname()[0])
        s.close()
    except Exception:
        pass
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ips.add(info[4][0])
    except Exception:
        pass
    return [ip for ip in ips if not ip.startswith("127.") and not ip.startswith("169.254.")]


def scan_lan():
    candidates = []
    for ip in local_ips():
        base = ip.rsplit(".", 1)[0]
        candidates += [f"{base}.{i}" for i in range(1, 255) if f"{base}.{i}" != ip]
    if not candidates:
        return None
    with ThreadPoolExecutor(max_workers=64) as pool:
        for host, ok in zip(candidates, pool.map(lambda h: is_odi(h, 0.6), candidates)):
            if ok:
                return host
    return None


def find_robot(force_scan=False):
    """Robotun adresini dondur (bulunamazsa None)."""
    env = os.environ.get("ODI_HOST")
    if env and not force_scan:
        return env
    saved = load_config().get("host")
    if saved and not force_scan and is_odi(saved):
        return saved
    host = scan_lan()
    if host:
        save_config(host=host)
    return host
