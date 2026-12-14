"""Odi MCP sunucusu: Claude'un Odi'yi yonettigi araclar.

Ek paket gerektirmez: MCP'nin stdio protokolunu (satir basina bir JSON-RPC
mesaji) dogrudan konusur. Claude Code / Claude masaustu uygulamasi bu dosyayi
eklentinin .mcp.json'u uzerinden baslatir.
"""
import json
import os
import subprocess
import sys
import time
import traceback

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import odi_common as odi  # noqa: E402

VERSION = "0.5.1"
FACES = ["neutral", "happy", "angry", "sleepy", "focus", "relax", "surprise", "sad"]
ACTIONS = {"basla": "start", "dur": "pause", "devam": "start", "atla": "skip", "sifirla": "reset"}
_host = {"value": None}


def log(*a):
    print(*a, file=sys.stderr, flush=True)


def robot():
    if not _host["value"]:
        _host["value"] = odi.find_robot()
    if not _host["value"]:
        raise RuntimeError("Odi agda bulunamadi. Odi acik mi, bu bilgisayarla ayni Wi-Fi'da mi? "
                           "Adresi biliyorsan odi_bul aracina 'adres' olarak ver.")
    return _host["value"]


def call(path, params=None, timeout=8):
    try:
        return odi.get(robot(), path, params, timeout)
    except OSError:
        _host["value"] = None  # adres degismis olabilir, bir kez yeniden ara
        return odi.get(robot(), path, params, timeout)


# ---------- araclar ----------
def t_bul(adres: str = ""):
    if adres:
        if not odi.is_odi(adres, 3):
            return f"{adres} adresinde Odi cevap vermedi."
        odi.save_config(host=adres)
        _host["value"] = adres
        return f"Odi bulundu ve kaydedildi: {adres}"
    host = odi.find_robot(force_scan=True)
    _host["value"] = host
    return f"Odi bulundu: {host}" if host else "Agda Odi bulunamadi. Odi acik ve ayni Wi-Fi'da mi?"


def t_durum():
    return call("/status")


def t_pomodoro(eylem: str):
    if eylem not in ACTIONS:
        raise ValueError(f"eylem su degerlerden biri olmali: {', '.join(ACTIONS)}")
    before = call("/status")["pomodoro"]
    call(f"/cmd/{ACTIONS[eylem]}")
    # Robot komutu hemen uygular ama yeni durumu bazen ~3 sn gec bildirir: beklenen degisikligi bekle.
    expect = {
        "basla": lambda p: p["running"],
        "devam": lambda p: p["running"],
        "dur": lambda p: not p["running"],
        "sifirla": lambda p: p["phase"] == "idle" and p["done"] == 0,
        "atla": lambda p: p["phase"] != before["phase"],
    }[eylem]
    deadline = time.time() + 4
    while True:
        time.sleep(0.3)
        p = call("/status")["pomodoro"]
        if expect(p) or time.time() > deadline:
            return p


def t_sureler(calisma: int = 0, kisa_mola: int = 0, uzun_mola: int = 0):
    return call("/config", {"work": calisma, "short": kisa_mola, "long": uzun_mola})


def t_goster(metin: str, yuz: str = "happy", saniye: int = 4, tam_ekran: bool = True):
    metin = metin.strip()
    ascii_ = metin.translate(str.maketrans("çğıöşüÇĞİÖŞÜâîû", "cgiosuCGIOSUaiu"))
    if tam_ekran:
        if yuz not in FACES:
            raise ValueError(f"yuz su degerlerden biri olmali: {', '.join(FACES)}")
        call(f"/event/{yuz}", {"text": ascii_[:234], "sec": max(1, min(int(saniye), 60))})
        where = ("yuzun altinda" if len(ascii_) <= 52 else "tam ekran mesaj sayfasinda (dokununca kapanir)")
        cut = "" if len(ascii_) <= 234 else " (234 karakterden sonrasi kesildi)"
        return f"Odi ekraninda {where} gosterildi{cut}."
    call("/say", {"text": ascii_})
    note = "" if len(ascii_) <= 26 else f" (alt serit 26 karakter: '{ascii_[:26]}')"
    return f"Odi'nin alt seridinde gosterildi{note}"


def t_yuz(ifade: str, saniye: int = 5):
    if ifade not in FACES:
        raise ValueError(f"ifade su degerlerden biri olmali: {', '.join(FACES)}")
    call(f"/face/{ifade}", {"sec": max(1, min(int(saniye), 300))})
    return f"Odi'nin yuzu {saniye} sn '{ifade}'"


def t_gorev(ad: str = "", hedef: int = 0):
    r = call("/task", {"name": ad, "target": hedef})
    if not ad:
        return "Gorev etiketi kaldirildi."
    t = r.get("task", {})
    return f"Sayac ekraninda gorev: '{t.get('name')}' hedef {t.get('target')} pomodoro (ilerleme ekranda n/hedef)."


def t_gorevler(gorevler: list = None, baslik: str = "Gorevler", goster: bool = True):
    """Gorev listesini (or. Plan Defteri'nden) Odi'nin gorevler sayfasina yollar."""
    lines = []
    for g in gorevler or []:
        if isinstance(g, dict):
            text = str(g.get("ad") or g.get("title") or g.get("metin") or "").strip()
            done = bool(g.get("bitti") or g.get("done"))
        else:
            text, done = str(g).strip(), False
            if text[:1] in "+-":
                done, text = text[0] == "+", text[1:].strip()
        if text:
            lines.append(("+" if done else "-") + text)
    r = call("/tasks", {"items": "\n".join(lines), "title": baslik, "show": 1 if goster else 0}, timeout=12)
    kind = odi.list_kind(baslik)  # "Serilerim" -> seriler, digerleri -> gorevler
    odi.save_list(kind, "\n".join(lines), baslik)  # sesli "gorevlerim"/"serilerim" kendi listesini acsin
    shown = "gosteriliyor" if goster else f"kaydedildi (gostermek icin 'Odi, {'serilerim' if kind == 'seriler' else 'gorevlerim'}')"
    return (f"{len(lines)} gorev Odi'ye yollandi, {shown}. Ekranda en fazla 7 satir gorunur; aciklar ustte. "
            f"Robot cevabi: {r}")


def t_rapor():
    r = call("/report", timeout=12)
    return f"Gun sonu raporu Odi'nin ekraninda. Ozet: {r.get('packed')}"


SETTING_HELP = {
    "goz": "kamera, uzaklasma_sn, gelme_sn, el_salinim, el_pencere_sn, telefon_tekrar, telefon_bekleme_sn, "
           "nesne_her_kac_karede",
    "kulak": "mikrofon, model (tiny|base|small|medium), sessizlik_sn, cekirdek, uyanik_kalma_sn, claude",
}


def t_ayarlar(goz: dict = None, kulak: dict = None, yeniden_baslat: bool = True):
    """Goz/kulak ayarlarini gosterir ya da degistirir (~/.odi/config.json)."""
    changed = []
    cfg = odi.load_config()
    for section, new in (("goz", goz), ("kulak", kulak)):
        if not new:
            continue
        bad = [k for k in new if k not in odi.DEFAULTS[section]]
        if bad:
            raise ValueError(f"{section} icin bilinmeyen ayar: {', '.join(bad)}. Gecerli: {SETTING_HELP[section]}")
        cur = {**(cfg.get(section) or {}), **new}
        odi.save_config(**{section: cur})
        changed.append(section)
    result = {"goz": odi.settings("goz"), "kulak": odi.settings("kulak"),
              "varsayilanlar": odi.DEFAULTS, "dosya": odi.CONFIG}
    if changed and yeniden_baslat:
        runner = os.path.join(ROOT, "companion", "run.py")
        running = "calisiyor" in subprocess.run([sys.executable, runner, "durum"], capture_output=True,
                                                text=True, timeout=60).stdout
        if running:
            subprocess.run([sys.executable, runner, "durdur"], capture_output=True, text=True, timeout=60)
            t_duyular("baslat")
            result["not"] = f"{', '.join(changed)} ayarlari kaydedildi; goz ve kulak yeniden baslatildi."
        else:
            result["not"] = f"{', '.join(changed)} ayarlari kaydedildi; goz/kulak calismiyordu."
    elif changed:
        result["not"] = "Kaydedildi; goz/kulak yeniden baslayinca gecerli olur."
    return result


def t_ekran(sayfa: str):
    if sayfa == "rapor":
        return t_rapor()
    names = {"istatistik": "stats", "ana": "home", "uyu": "sleep", "uyan": "wake", "wifi": "wifi",
             "gorevler": "tasks"}
    if sayfa not in names:
        raise ValueError(f"sayfa su degerlerden biri olmali: {', '.join(names)}")
    call(f"/ui/{names[sayfa]}")
    return f"Odi ekrani: {sayfa}"


def t_gecmis(gun: str = "today"):
    return call("/history", {"day": gun}, timeout=10)


def t_duyular(eylem: str = "durum"):
    """Bu bilgisayardaki goz (kamera) ve kulak (mikrofon) programlari."""
    runner = os.path.join(ROOT, "companion", "run.py")
    if eylem == "baslat":
        flags = subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.DETACHED_PROCESS if os.name == "nt" else 0
        subprocess.Popen([sys.executable, runner, "baslat"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, creationflags=flags, start_new_session=os.name != "nt")
        return ("Goz ve kulak baslatiliyor. Ilk seferde gerekli paketler ve modeller indirilir (internete gore "
                f"5-20 dk). Ilerleme: {os.path.join(odi.HOME, 'logs', 'kurulum.log')}")
    out = subprocess.run([sys.executable, runner, eylem], capture_output=True, text=True, timeout=60)
    return (out.stdout or out.stderr).strip()


TOOLS = {
    "odi_bul": (t_bul, "Odi robotunu yerel agda bulur ya da verilen adresi kaydeder. Diger araclar adresi "
                       "kendisi bulur; bu araci sadece Odi bulunamazsa ya da adres degistiyse kullan.",
                {"adres": {"type": "string", "description": "Biliniyorsa Odi'nin IP adresi, ornek 192.168.1.50"}}, []),
    "odi_durum": (t_durum, "Odi'nin anlik durumu: pomodoro (faz, kalan sure, tamamlanan seri, sureler), "
                           "sensorler (sicaklik C, nem %, eCO2 ppm, TVOC ppb, isik 0-1023), yuz ifadesi, "
                           "kullanici masada mi, Wi-Fi.", {}, []),
    "odi_pomodoro": (t_pomodoro, "Pomodoro sayacini yonetir. basla: yeni calisma ya da devam; dur: duraklat; "
                                 "devam: kaldigi yerden; atla: calismadan vazgec ya da molayi bitir; "
                                 "sifirla: seriyi sifirla.",
                     {"eylem": {"type": "string", "enum": list(ACTIONS)}}, ["eylem"]),
    "odi_sureler": (t_sureler, "Calisma ve mola surelerini dakika olarak ayarlar (kalici). 0 verilen deger "
                               "degismez. Sayac calisirken degil, baslamadan once ayarla.",
                    {"calisma": {"type": "integer"}, "kisa_mola": {"type": "integer"},
                     "uzun_mola": {"type": "integer"}}, []),
    "odi_goster": (t_goster, "Odi'nin ekraninda mesaj gosterir; Turkce harfleri arac cevirir. tam_ekran=true: "
                             "52 karaktere kadar buyuk yuz + iki satir alt yazi (duygu ani); daha uzunu (234 "
                             "karaktere kadar) kelime bolmeden tam ekran mesaj sayfasinda, okuma suresi kadar "
                             "kalir. tam_ekran=false: alt seritte 26 karakterlik kucuk mesaj.",
                   {"metin": {"type": "string"}, "yuz": {"type": "string", "enum": FACES},
                    "saniye": {"type": "integer"}, "tam_ekran": {"type": "boolean"}}, ["metin"]),
    "odi_yuz": (t_yuz, "Odi'nin yuz ifadesini bir sureligine degistirir (yazi gostermeden).",
                {"ifade": {"type": "string", "enum": FACES}, "saniye": {"type": "integer"}}, ["ifade"]),
    "odi_gorev": (t_gorev, "Sayac ekraninda gorev etiketi ve hedef pomodoro sayisi gosterir (ornek "
                           "'Ingilizce 1/3'); hedefe ulasinca Odi kendisi kutlar. ad bos verilirse kaldirir. "
                           "Ad en fazla 12 karakter.",
                  {"ad": {"type": "string"}, "hedef": {"type": "integer"}}, []),
    "odi_ekran": (t_ekran, "Odi'nin ekranini degistirir: istatistik (haftalik pomodoro grafigi ve seri), "
                           "ana, uyu (Odi uyur, ekran kisilir), uyan, wifi (ag secimi), gorevler (son "
                           "yollanan gorev listesi), rapor (bugunun gun sonu raporu).",
                  {"sayfa": {"type": "string", "enum": ["istatistik", "ana", "uyu", "uyan", "wifi", "gorevler",
                                                        "rapor"]}}, ["sayfa"]),
    "odi_gorevler": (t_gorevler, "Gorev listesini Odi'nin ayri 'gorevler' sayfasinda gosterir (or. Plan "
                                 "Defteri'ndeki bugunku gorevler). Her gorev bir metin ('+' ile baslarsa bitti) "
                                 "ya da {ad, bitti} nesnesi. Turkce harfler cevrilir; ekranda en fazla 7 satir, "
                                 "satir basina ~23 karakter gorunur. Liste robotta saklanir; kullanici sonra "
                                 "'Odi, gorevlerim' diyerek tekrar acabilir.",
                     {"gorevler": {"type": "array", "items": {}},
                      "baslik": {"type": "string", "description": "Sayfa basligi, en fazla 25 karakter"},
                      "goster": {"type": "boolean", "description": "false: sadece kaydet, ekrani degistirme"}},
                     ["gorevler"]),
    "odi_rapor": (t_rapor, "Bugunun gun sonu raporunu Odi'nin ekraninda animasyonlu kutucuklarla gosterir "
                           "(pomodoro, odak dakikasi, seri, masadan kalkma, telefon, yarim kalan, en yuksek "
                           "eCO2, kisa yorum) ve ozeti dondurur.", {}, []),
    "odi_ayarlar": (t_ayarlar, "Bu bilgisayardaki goz (kamera) ve kulak (mikrofon) ayarlarini gosterir ya da "
                               "degistirir; bos cagrilirsa mevcut ayarlari ve varsayilanlari verir. goz: "
                               + SETTING_HELP["goz"] + ". kulak: " + SETTING_HELP["kulak"] + ". Daha hizli "
                               "tepki icin: goz.uzaklasma_sn ve gelme_sn kucult, kulak.sessizlik_sn kucult, "
                               "kulak.model 'base' yap (daha az dogru). Degisince goz/kulak yeniden baslar.",
                    {"goz": {"type": "object"}, "kulak": {"type": "object"},
                     "yeniden_baslat": {"type": "boolean"}}, []),
    "odi_gecmis": (t_gecmis, "Odi'nin gunluk defteri: o gunun ozeti (pomodoro sayisi, odak dakikasi, yarida "
                             "birakilan, masadan kalkma, telefon, hava uyarilari, en yuksek eCO2) ve olaylar.",
                   {"gun": {"type": "string", "description": "today, yesterday ya da YYYY-AA-GG"}}, []),
    "odi_duyular": (t_duyular, "Bu bilgisayarin kamerasi ve mikrofonuyla calisan goz/kulak programlarini "
                               "baslatir, durdurur ya da durumunu verir (el sallama, masada mi, telefon, "
                               "'Odi, ...' sesli komutlari).",
                    {"eylem": {"type": "string", "enum": ["baslat", "durdur", "durum"]}}, ["eylem"]),
}


# ---------- MCP protokolu ----------
def send(msg):
    sys.stdout.buffer.write((json.dumps(msg, ensure_ascii=False) + "\n").encode("utf-8"))
    sys.stdout.buffer.flush()


def handle(req):
    method, rid = req.get("method"), req.get("id")
    if method == "initialize":
        version = req.get("params", {}).get("protocolVersion", "2025-06-18")
        return {"protocolVersion": version, "capabilities": {"tools": {}},
                "serverInfo": {"name": "odi", "version": VERSION}}
    if method == "ping":
        return {}
    if method == "tools/list":
        return {"tools": [{"name": n, "description": d,
                           "inputSchema": {"type": "object", "properties": p, "required": r}}
                          for n, (_, d, p, r) in TOOLS.items()]}
    if method == "tools/call":
        name = req["params"]["name"]
        args = req["params"].get("arguments") or {}
        fn = TOOLS[name][0]
        try:
            result = fn(**args)
            text = result if isinstance(result, str) else json.dumps(result, ensure_ascii=False, indent=1)
            return {"content": [{"type": "text", "text": text}]}
        except Exception as e:
            log(traceback.format_exc())
            return {"content": [{"type": "text", "text": f"Hata: {e}"}], "isError": True}
    if rid is not None:
        raise LookupError(method)
    return None


def main():
    for line in sys.stdin.buffer:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except ValueError:
            continue
        if "id" not in req:  # bildirim (ornek: notifications/initialized)
            continue
        try:
            result = handle(req)
            send({"jsonrpc": "2.0", "id": req["id"], "result": result})
        except LookupError:
            send({"jsonrpc": "2.0", "id": req["id"], "error": {"code": -32601, "message": "Method not found"}})
        except Exception as e:
            send({"jsonrpc": "2.0", "id": req["id"], "error": {"code": -32603, "message": str(e)}})


if __name__ == "__main__":
    main()
