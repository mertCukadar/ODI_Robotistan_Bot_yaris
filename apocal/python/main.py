"""Odi - Linux tarafi (robotun beyni).

MCU'dan gelen olaylari tutar, gun icinde olanlari deftere yazar, ag uzerinden
komut alir (port 7000). Claude eklentisi (odi-plugin) ve bilgisayardaki goz/kulak
programlari bu uclari kullanir:

  GET /status                       pomodoro, sensorler, yuz, masada mi, Wi-Fi
  GET /history?day=today            gunun ozeti + olaylar (day: today | yesterday | YYYY-MM-DD)
  GET /config?work=25&short=5&long=15   sureler (dakika, kalici)
  GET /task?name=Ingilizce&target=3     sayac ekraninda gorev etiketi (bos ad kaldirir)
  GET /cmd/{action}                 start | pause | toggle | skip | reset
  GET /say?text=...                 ekranin altina 6 sn mesaj
  GET /face/{name}?sec=3            yuz ifadesi
  GET /event/{name}?text=..&sec=4   tam ekran duygu ani
  GET /sound/{name}                 buzzer: on | off | done | goal | happy | angry ...
  GET /hear?text=...                duyulan cumleyi yorumla (kulak)
  GET /wave                         el sallama (goz)
  GET /see/{present|away|phone}     masada mi, telefon (goz)
  GET /ui/{wifi|stats|home|sleep|wake}  ekrani uzaktan ac/kapat, uyut/uyandir
Yuz ifadeleri: neutral happy angry sleepy focus relax surprise sad
"""
import json
import os
import random
import re
import threading
import time
import urllib.request
from datetime import datetime, timedelta, timezone

from arduino.app_bricks.web_ui import WebUI
from arduino.app_utils import App, Bridge

VERSION = "0.3"
TZ = timezone(timedelta(hours=3))  # Turkiye
DATA = "/app/data"
NET = "http://msgpack-rpc-router:7001"  # kartin kendisindeki Wi-Fi yardimcisi (odi-net)
os.makedirs(DATA, exist_ok=True)

state = {"phase": "idle", "running": False, "remaining": 0, "done": 0}
sensors = {"temp": None, "hum": None, "eco2": None, "tvoc": None, "light": None}
mood = {"name": "neutral"}
started_at = time.time()


# ---------- kalici ayarlar ----------
def load_config():
    try:
        with open(f"{DATA}/config.json") as f:
            return {"work": 25, "short": 5, "long": 15, **json.load(f)}
    except Exception:
        return {"work": 25, "short": 5, "long": 15}


config = load_config()


def save_config():
    with open(f"{DATA}/config.json", "w") as f:
        json.dump(config, f)


# ---------- gunluk defter ----------
_log_lock = threading.Lock()


def now_local():
    return datetime.now(TZ)


def log(kind, **data):
    """Olayi /app/data/history-YYYY-MM-DD.jsonl dosyasina ekle."""
    t = now_local()
    row = {"t": t.strftime("%H:%M:%S"), "kind": kind, **data}
    with _log_lock, open(f"{DATA}/history-{t:%Y-%m-%d}.jsonl", "a") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def read_day(day):
    rows = []
    try:
        with open(f"{DATA}/history-{day}.jsonl") as f:
            for line in f:
                try:
                    rows.append(json.loads(line))
                except ValueError:  # elektrik kesintisinde yarim kalan satir
                    pass
    except FileNotFoundError:
        pass
    return rows


def history(day: str = "today"):
    if day == "today":
        day = now_local().strftime("%Y-%m-%d")
    elif day == "yesterday":
        day = (now_local() - timedelta(days=1)).strftime("%Y-%m-%d")
    events = read_day(day)
    count = lambda k: sum(1 for e in events if e["kind"] == k)
    done = [e for e in events if e["kind"] == "pomodoro_done"]
    co2 = [e["eco2"] for e in events if e.get("eco2")]
    summary = {
        "pomodoro": len(done),
        "odak_dakika": sum(e.get("minutes", 0) for e in done),
        "yarida_birakilan": count("gave_up"),
        "masadan_kalkma": count("away"),
        "masadan_uzak_dakika": round(sum(e.get("away_sec", 0) for e in events if e["kind"] == "back") / 60),
        "telefon_yakalandi": count("phone"),
        "mola": count("break_done"),
        "hava_uyarisi": sum(1 for e in events if e["kind"] == "alert" and e.get("what") == "co2"),
        "karanlik_uyarisi": sum(1 for e in events if e["kind"] == "alert" and e.get("what") == "light"),
        "en_yuksek_eco2": max(co2) if co2 else None,
        "ilk_olay": events[0]["t"] if events else None,
        "son_olay": events[-1]["t"] if events else None,
    }
    return {"day": day, "summary": summary, "events": events[-200:]}


# ---------- MCU'ya gidenler ----------
_mcu_lock = threading.Lock()


def mcu(method, *args):
    # Seri hatta komutlarin ~%10'u cevapsiz kaliyor (olculdu). Iki kez calismasi zararsiz
    # komutlari bir kez daha dene; "atla" ve "toggle" iki kez calisirsa zarar verir, denenmez.
    retry = not (method == "pomodoro" and args and args[0] in ("skip", "toggle"))
    for attempt in range(2 if retry else 1):
        try:
            with _mcu_lock:  # birden cok is parcacigi ayni anda cagirmasin
                Bridge.call(method, *args, timeout=2)
            return True
        except Exception as e:  # cevap yok, MCU mesgul ya da yeniden basliyor
            print(f"MCU {method} hata (deneme {attempt + 1}): {e}", flush=True)
    return False


def event(face, text, sec=4):
    """Kisa yazi (<=52, iki satir) buyuk yuzun altinda; daha uzunu tam ekran mesaj sayfasinda."""
    text = ascii_tr(text)
    if len(text) <= 52:
        mcu("event", face, text, int(sec))
    else:  # okuma suresi: ~15 karakter/sn, en az verilen sure
        mcu("message", face, text[:234], max(int(sec), min(60, 3 + len(text) // 15)))
    return {"face": face, "text": text}


def later(sec, fn, *args):
    threading.Timer(sec, fn, args).start()


# ---------- MCU'dan gelenler ----------
def on_state(phase, running, remaining, done, asleep=False, task_done=0):
    changed = (phase, running) != (state["phase"], state["running"])
    if phase != state["phase"]:
        on_phase_change(phase, remaining)
    state.update(phase=phase, running=running, remaining=remaining, done=done, at=time.time())
    robot_flags["asleep"] = bool(asleep)  # 3 sn'de bir gercek durumla duzelir
    task["done"] = task_done
    if changed:
        print(f"STATE {phase} {'calisiyor' if running else 'durdu'} kalan={remaining}s seri={done}", flush=True)


def on_sensors(temp, hum, eco2, tvoc, light, ccs_ok, dht_ok):
    sensors.update(
        temp=temp if dht_ok else None,
        hum=hum if dht_ok else None,
        eco2=eco2 if ccs_ok else None,
        tvoc=tvoc if ccs_ok else None,
        light=light,
    )


_last_alert = {}


def on_alert(kind):
    print(f"ALERT {kind}", flush=True)
    now = time.time()
    if kind != "none" and now - _last_alert.get(kind, 0) > 600:  # ayni uyari 10 dk'da bir kez
        _last_alert[kind] = now
        log("alert", what=kind, eco2=sensors.get("eco2"), light=sensors.get("light"))


def on_phase_done(phase, done):
    print(f"PHASE_DONE {phase} seri={done}", flush=True)
    if phase == "work":
        log("pomodoro_done", n=done, minutes=config["work"])
    else:
        log("break_done", kind=phase)


def on_gave_up(seconds):
    print(f"GAVE_UP {seconds}s", flush=True)
    log("gave_up", after_sec=seconds)


def on_mood(name):
    mood["name"] = name


def on_touch(x, y):
    pass


robot_flags = {"asleep": False}
task = {"name": "", "target": 0, "done": 0}


def on_sleep(asleep):
    robot_flags["asleep"] = bool(asleep)
    print(f"SLEEP {asleep}", flush=True)
    log("sleep" if asleep else "wake")


def on_task_done(name, target):
    print(f"TASK_DONE {name} {target}", flush=True)
    log("task_done", name=name, target=target)


DAYS_TR = ["Pt", "Sa", "Ca", "Pe", "Cu", "Ct", "Pz"]


def stats_packed():
    """Istatistik ekrani icin: son 7 gun pomodoro, seri, bugun."""
    today = now_local().date()
    days, vals = [], []
    for i in range(6, -1, -1):
        d = today - timedelta(days=i)
        events = read_day(d.strftime("%Y-%m-%d"))
        days.append(DAYS_TR[d.weekday()])
        vals.append(sum(1 for e in events if e["kind"] == "pomodoro_done"))
    streak, i = 0, (0 if vals[-1] else 1)  # bugun henuz yoksa dunden say
    while True:
        d = today - timedelta(days=i)
        if not any(e["kind"] == "pomodoro_done" for e in read_day(d.strftime("%Y-%m-%d"))):
            break
        streak += 1
        i += 1
        if i > 365:
            break
    s = history("today")["summary"]
    return (",".join(days) + ";" + ",".join(map(str, vals)) +
            f";{streak};{s['pomodoro']};{s['odak_dakika']};{s['telefon_yakalandi']};{s['masadan_kalkma']}")


def on_stats_req():
    def send():
        try:
            packed = stats_packed()
        except Exception as e:
            print(f"STATS hata: {e}", flush=True)
            packed = "Pt,Sa,Ca,Pe,Cu,Ct,Pz;0,0,0,0,0,0,0;0;0;0;0;0"
        mcu("stats", packed)
    threading.Thread(target=send, daemon=True).start()


# ---------- gorevler ve gun sonu raporu sayfalari ----------
_TR = str.maketrans("çğıöşüÇĞİÖŞÜâîû", "cgiosuCGIOSUaiu")
MONTHS_TR = ["Ocak", "Subat", "Mart", "Nisan", "Mayis", "Haziran", "Temmuz", "Agustos",
             "Eylul", "Ekim", "Kasim", "Aralik"]
WEEKDAYS_TR = ["Pazartesi", "Sali", "Carsamba", "Persembe", "Cuma", "Cumartesi", "Pazar"]


def ascii_tr(s):
    """Ekran fontu Turkce harf bilmez: c, g, i, o, s, u'ya cevir, gerisini at."""
    s = str(s).translate(_TR)
    return "".join(ch for ch in s if 32 <= ord(ch) < 127 and ch not in "|;")


TASKS_FILE = f"{DATA}/tasks.json"


def set_tasks(items: str = "", title: str = "Gorevler", show: int = 1):
    """Claude'un gonderdigi gorev listesi. items: satirlar '\\n' ile; '+' basi bitti, '-' acik."""
    lines = [ln.strip() for ln in items.replace("\r", "").split("\n") if ln.strip()]
    tasks = []
    for ln in lines[:40]:
        done = ln.startswith("+")
        text = ln[1:].strip() if ln[:1] in "+-" else ln
        tasks.append({"done": done, "text": text})
    data = {"title": title, "tasks": tasks, "at": now_local().strftime("%Y-%m-%d %H:%M")}
    with open(TASKS_FILE, "w") as f:
        json.dump(data, f, ensure_ascii=False)
    return show_tasks() if int(show) else {"ok": True, "saved": len(tasks)}


def show_tasks():
    try:
        with open(TASKS_FILE) as f:
            data = json.load(f)
    except (FileNotFoundError, ValueError):
        data = {"title": "Gorevler", "tasks": []}
    open_first = sorted(data["tasks"], key=lambda t: t["done"])  # aciklar ustte
    packed = "|".join([ascii_tr(data["title"])[:25]] +
                      [("+" if t["done"] else "-") + ascii_tr(t["text"])[:30] for t in open_first[:12]])
    ok = mcu("tasks", packed)
    mcu("ui", "tasks")
    return {"ok": ok, "shown": len(data["tasks"]), "updated": data.get("at")}


def report_note(s, streak):
    if s["pomodoro"] == 0:
        return "Bugun henuz pomodoro yok. Hadi bir tane!" if now_local().hour < 20 else "Bugun pomodoro yok. Yarin basla!"
    if s["yarida_birakilan"] > s["pomodoro"]:
        return "Cok yarim kaldi, kisa hedef koy."
    if s["telefon_yakalandi"] >= 3:
        return "Telefon cok aradaydi :("
    if s["pomodoro"] >= 6:
        return "Muhtesem bir gun! Dinlenmeyi unutma."
    if streak >= 3:
        return f"{streak} gundur devam! Harika."
    return "Iyi is cikardin, aferin!"


def report_packed():
    t = now_local()
    s = history("today")["summary"]
    streak = int(stats_packed().split(";")[2])
    date = f"{WEEKDAYS_TR[t.weekday()]} {t.day} {MONTHS_TR[t.month - 1]}"
    return (f"{date};{s['pomodoro']};{s['odak_dakika']};{s['masadan_kalkma']};"
            f"{s['telefon_yakalandi']};{s['yarida_birakilan']};{streak};{s['en_yuksek_eco2'] or 0};"
            f"{ascii_tr(report_note(s, streak))}")


def show_report():
    packed = report_packed()
    ok = mcu("report", packed)
    mcu("ui", "report")
    log("report_shown")
    return {"ok": ok, "packed": packed}


gfx = {"big": None, "small": None, "frame_ms": None, "push_ms": None}


def on_gfx(big, small, frame_ms=None, push_ms=None):
    if (big, small) != (gfx["big"], gfx["small"]):
        print(f"GFX tuval buyuk={big} kucuk={small}", flush=True)
    gfx.update(big=big, small=small, frame_ms=frame_ms, push_ms=push_ms)


def on_cal(i, sx, sy, rx, ry):
    print(f"CAL {i} ekran=({sx},{sy}) ham=({rx},{ry})", flush=True)


# ---------- Wi-Fi (ekrandaki ayar sayfasi) ----------
def net_get(path, timeout=40):
    with urllib.request.urlopen(NET + path, timeout=timeout) as r:
        return json.load(r)


def net_post(path, data, timeout=60):
    req = urllib.request.Request(NET + path, data=json.dumps(data).encode(),
                                 headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


def _wifi_scan():
    try:
        d = net_get("/wifi/scan")
    except Exception as e:
        print(f"WIFI tarama hata: {e}", flush=True)
        mcu("wifi_info", "", "")
        mcu("wifi_list", "")
        return
    clean = lambda s: s.replace("\t", " ").replace("\n", " ")
    lines = []
    for n in d["networks"][:4]:
        flags = ("s" if n["secure"] else "") + ("a" if n["active"] else "") + ("k" if n["saved"] else "")
        lines.append(f"{clean(n['ssid'])}\t{n['signal']}\t{flags}")
    mcu("wifi_info", d.get("active", ""), d.get("ip", ""))
    mcu("wifi_list", "\n".join(lines))


def _wifi_connect(ssid, password):
    print(f"WIFI baglan: {ssid}", flush=True)  # sifre yazilmaz
    try:
        r = net_post("/wifi/connect", {"ssid": ssid, "password": password})
    except Exception as e:
        print(f"WIFI baglanti hata: {e}", flush=True)
        r = {"ok": False, "message": "Baglanamadi"}
    msg = f"Baglandi {r.get('ip', '')}" if r.get("ok") else r.get("message", "Baglanamadi")
    log("wifi", ok=bool(r.get("ok")), ssid=ssid)
    mcu("wifi_result", bool(r.get("ok")), msg[:26])


def on_wifi_scan():
    threading.Thread(target=_wifi_scan, daemon=True).start()


def on_wifi_connect(ssid, password):
    threading.Thread(target=_wifi_connect, args=(ssid, password), daemon=True).start()


for name, fn in [("state", on_state), ("sensors", on_sensors), ("alert", on_alert),
                 ("phase_done", on_phase_done), ("gave_up", on_gave_up), ("mood", on_mood),
                 ("touch", on_touch), ("cal", on_cal), ("gfx", on_gfx),
                 ("sleep", on_sleep), ("task_done", on_task_done), ("stats_req", on_stats_req),
                 ("wifi_scan", on_wifi_scan), ("wifi_connect", on_wifi_connect)]:
    Bridge.provide(name, fn)


# ---------- duyulan cumleyi yorumlama ----------
TR = str.maketrans("çğıöşüâîûÇĞİÖŞÜ", "cgiosuaiucgiosu")


def norm(text):
    return text.translate(TR).lower()


def remaining_sec():
    sec = state.get("remaining", 0)
    if state.get("running") and state.get("at"):
        sec = max(0, sec - int(time.time() - state["at"]))
    return sec


def remaining_text():
    sec = remaining_sec()
    return f"{sec // 60:02d}:{sec % 60:02d}"


def air_reply():
    eco2 = sensors.get("eco2")
    if eco2 is None:
        return event("sad", "Hava sensoru yok :(")
    if time.time() - started_at < 20 * 60 and eco2 <= 400:
        return event("neutral", f"eCO2 {eco2} (isiniyor)", 5)
    if eco2 < 800:
        return event("happy", f"Hava temiz: {eco2} ppm", 5)
    if eco2 < 1200:
        return event("neutral", f"Idare eder: {eco2} ppm", 5)
    return event("sad", f"Havalandir! {eco2} ppm", 5)


def climate_reply():
    t, h = sensors.get("temp"), sensors.get("hum")
    if t is None:
        return event("sad", "Sicaklik okunamadi")
    return event("neutral", f"{t:.1f}C, nem %{int(h)}", 5)


def light_reply():
    light = sensors.get("light")
    if light is not None and light < 15:
        return event("sleepy", "Cok karanlik, isigi ac!", 5)
    return event("happy", f"Isik iyi ({light})", 4)


# (kelime kaliplari, ne yapilacak). Kaliplar TAM kelimeye uyar ("gec" -> "geciyor" degil).
# "\w*" ek almaya izin verir. Sira onemli: ilk eslesen kazanir.
INTENTS = [
    ((r"gorev\w*", r"yapilacak\w*", r"listem\w*", r"ajanda\w*"), show_tasks),
    ((r"gun sonu\w*", r"rapor\w*", r"bugunu ozetle", r"ozet\w*"), show_report),
    ((r"sessiz ol\w*", r"sesi kapat\w*", r"sesini kapat\w*", r"sus"),
     lambda: (mcu("sound", "off"), event("neutral", "Sesim kapali", 3))[1]),
    ((r"sesi ac\w*", r"sesini ac\w*", r"sesli ol\w*"),
     lambda: (mcu("sound", "on"), event("happy", "Sesim acik!", 3))[1]),
    ((r"oksijen\w*", r"hava\w*", r"karbon\w*", r"co2"), air_reply),
    ((r"sicaklik\w*", r"derece\w*", r"nem\w*", r"sicak", r"soguk"), climate_reply),
    ((r"isik\w*", r"karanlik\w*", r"perde\w*"), light_reply),
    ((r"sifirla\w*",), lambda: (mcu("pomodoro", "reset"), event("neutral", "Sifirlandi", 2))[1]),
    ((r"atla", r"gec", r"molayi bitir"), lambda: (mcu("pomodoro", "skip"), {"text": "atla"})[1]),
    ((r"devam\w*",), lambda: (mcu("pomodoro", "start"), {"text": "devam"})[1]),
    ((r"baslat\w*", r"basla", r"baslayalim", r"calismaya basla\w*", r"odaklan\w*", r"pomodoro\w*"),
     lambda: (mcu("pomodoro", "start"), {"text": "basla"})[1]),
    ((r"kalan", r"ne kadar", r"kac dakika", r"sure", r"suresi", r"durum\w*"),
     lambda: event("focus", f"Kalan: {remaining_text()}", 4)),
    ((r"dur", r"durdur\w*", r"duraklat\w*", r"bekle"), lambda: (mcu("pomodoro", "pause"), {"text": "dur"})[1]),
    ((r"uyu", r"uyuyabilirsin", r"iyi geceler"), lambda: (mcu("ui", "sleep"), {"text": "uyku"})[1]),
    ((r"istatistik\w*", r"grafik\w*", r"haftam\w*"), lambda: (mcu("ui", "stats"), {"text": "istatistik"})[1]),
    ((r"nasilsin\w*",), lambda: event("happy", "Harikayim, sen?", 4)),
    ((r"adin ne\w*", r"kimsin", r"ismin ne"), lambda: event("happy", "Ben Odi!", 3)),
    ((r"merhaba", r"selam\w*", r"gunaydin", r"iyi aksamlar"), lambda: event("happy", "Merhaba!", 3)),
    ((r"tesekkur\w*", r"sagol\w*", r"aferin", r"harika\w*"), lambda: event("happy", "Rica ederim :)", 3)),
]
INTENT_RE = [(re.compile(r"\b(?:" + "|".join(keys) + r")\b"), keys[0].split("\\")[0], action)
             for keys, action in INTENTS]


def _run_quiet(action):
    try:
        action()
    except Exception as e:
        print(f"HEAR eylem hatasi: {e}", flush=True)


def hear(text: str = ""):
    t = norm(text.strip())
    if not t:
        return {"ok": False, "reason": "bos"}
    print(f"HEAR '{text}'", flush=True)
    for pattern, name, action in INTENT_RE:
        if pattern.search(t):
            log("voice", intent=name)
            # eylem arka planda: kulak cevap beklerken robotun seri hatti beklenmesin
            threading.Thread(target=_run_quiet, args=(action,), daemon=True).start()
            return {"ok": True, "heard": text, "intent": name}
    # odadaki baska konusmalar da duyulur: anlasilmayan cumleye tepki verme
    return {"ok": False, "heard": text, "reason": "anlasilmadi"}


# ---------- gozden gelenler: masada mi, telefon, mola kocu ----------
presence = {"present": True, "since": time.time(), "away_paused": False, "face_at": 0.0}
coach = {"start": None, "length": 0, "tip": False, "walk": False}
BREAK_TIPS = ["Bir bardak su ic!", "Kalk ve biraz esne!", "20 sn uzaga bak",
              "Omuzlarini gevset", "Derin bir nefes al"]


def working():
    return state.get("phase") == "work" and state.get("running")


def on_phase_change(phase, remaining):
    if phase in ("short_break", "long_break"):
        coach.update(start=time.time(), length=remaining, tip=False, walk=False)
    else:
        coach["start"] = None


_greeted = {"day": ""}


def first_seen_today():
    day = now_local().strftime("%Y-%m-%d")
    if _greeted["day"] == day:
        return False
    _greeted["day"] = day
    return True


def greeting():
    h = now_local().hour
    if 5 <= h < 11:
        return "Gunaydin! Hos geldin"
    if 11 <= h < 17:
        return "Merhaba, hos geldin!"
    if 17 <= h < 23:
        return "Iyi aksamlar!"
    return "Bu saatte mi? :)"


def see(what: str):
    now = time.time()
    if what == "away":
        presence.update(present=False, since=now)
        print("SEE away", flush=True)
        log("away", phase=state.get("phase"), working=bool(working()))
        if working():
            mcu("pomodoro", "pause")
            presence["away_paused"] = True
            presence["face_at"] = now
            return event("sad", "Neredesin?", 6)
        return {"ok": True, "text": "yok (tepki yok)"}

    if what == "present":
        away_for = now - presence["since"]
        presence.update(present=True, since=now)
        print(f"SEE present ({away_for:.0f} sn yoktu)", flush=True)
        log("back", away_sec=int(away_for))
        greet = greeting() if (away_for > 7200 or first_seen_today()) else None
        if presence["away_paused"]:  # once yarim kalan calisma (uyusa da uyanir)
            presence["away_paused"] = False
            later(4.2, mcu, "say", "Devam de ya da DEVAM'a bas")
            return event("happy", "Hos geldin! Devam mi?", 4)
        if robot_flags["asleep"]:  # uyuyorsa seni gorunce uyansin
            mcu("ui", "wake")
            if greet:
                return event("happy", greet, 4)
            return {"ok": True, "text": "uyandi"}
        if greet and not working():
            return event("happy", greet, 4)
        if coach["start"] and away_for > 30:
            return event("happy", "Aferin, iyi mola!", 3)
        if state.get("phase") == "idle" and away_for > 120:
            return event("happy", "Hos geldin!", 3)
        return {"ok": True, "text": "geldi (tepki yok)"}

    if what == "phone":
        print("SEE phone", flush=True)
        log("phone", working=bool(working()))
        if working():
            return event("angry", "Telefonu birak!", 4)
        return {"ok": True, "text": "telefon (calisma yok, sorun degil)"}

    return {"ok": False, "reason": f"bilinmeyen: {what}"}


def coach_loop():
    while True:
        try:
            coach_step()
        except Exception as e:  # bir hata saat/uyku dongusunu durdurmasin
            print(f"COACH hata: {e}", flush=True)
        time.sleep(1)


_coach = {"last_clock": 0.0, "night_said": "", "sleep_sent": 0.0}


def coach_step():
    now = time.time()
    t = now_local()
    if now - _coach["last_clock"] > 30:  # saat (ana ekran + gece modu)
        _coach["last_clock"] = now
        mcu("clock", t.hour, t.minute)
    # saat 23: bir kez yatma hatirlatmasi (uyuyorsa uyandirma)
    today = t.strftime("%Y-%m-%d")
    if t.hour == 23 and t.minute < 5 and _coach["night_said"] != today:
        _coach["night_said"] = today
        if working():
            mcu("say", "Saat 23! Son pomodoro olsun")
        elif not robot_flags["asleep"]:
            event("sleepy", "Saat 23, yatma vakti!", 6)
    # 3 dk'dan uzun masada kimse yoksa ve sayac calismiyorsa uyu (en fazla 3 dk'da bir dene)
    if (not presence["present"] and not state.get("running") and not robot_flags["asleep"]
            and now - presence["since"] > 180 and now - _coach["sleep_sent"] > 180):
        _coach["sleep_sent"] = now
        presence["away_paused"] = False  # uyurken uzgun yuz gonderip uyandirma
        mcu("ui", "sleep")
    # masadan kalktiysan "kizgin" degil "uzgun" bak (MCU 60 sn sonra kizgina gecerdi); en fazla 15 dk
    if presence["away_paused"] and now - presence["since"] > 900:
        presence["away_paused"] = False
    if presence["away_paused"] and now - presence["face_at"] > 10:
        presence["face_at"] = now
        mcu("face", "sad", 12)
    if coach["start"]:
            elapsed = now - coach["start"]
            if not coach["tip"] and elapsed > 6:
                coach["tip"] = True
                event("relax", random.choice(BREAK_TIPS), 5)
            if not coach["walk"] and elapsed > max(20, 0.4 * coach["length"]):
                coach["walk"] = True
                if presence["present"]:
                    event("surprise", "Kalk biraz yuru!", 5)


last_wave = {"at": 0.0}


def wave():
    """Bilgisayardaki kamera el sallama gorunce cagirir."""
    now = time.time()
    if now - last_wave["at"] < 10:  # arka arkaya selam verme
        return {"ok": False, "reason": "bekleme"}
    last_wave["at"] = now
    print("WAVE", flush=True)
    log("wave")
    if working():
        return event("happy", "Selam! Calismaya devam :)", 3)  # odagi bozma
    return event("happy", "Merhaba, hos geldin!", 4)


# ---------- ayarlar ve durum ----------
def set_config(work: int = 0, short: int = 0, long: int = 0):
    for k, v in (("work", work), ("short", short), ("long", long)):
        if 0 < int(v) <= 99:  # ekran en fazla 99:59 gosterir
            config[k] = int(v)
    save_config()
    ok = mcu("pomodoro_config", config["work"], config["short"], config["long"])
    return {"ok": ok, "config": config}


def set_task(name: str = "", target: int = 0):
    """Sayac ekraninda gorev etiketi. Bos ad kaldirir."""
    name = name.translate(TR).strip()[:12]
    target = max(0, min(int(target), 20))
    ok = mcu("task", name, target)
    task.update(name=name, target=target)
    log("task", name=name, target=target)
    return {"ok": ok, "task": task}


def status():
    try:
        wifi = net_get("/wifi/info", timeout=3)
    except Exception:
        wifi = {}
    return {
        "robot": "odi", "version": VERSION,
        "pomodoro": {**state, "remaining_sec": remaining_sec(), "remaining_text": remaining_text(),
                     "config": config},
        "sensors": sensors, "mood": mood["name"],
        "present": presence["present"], "away_paused": presence["away_paused"],
        "wifi": wifi, "gfx": gfx, "time": now_local().strftime("%Y-%m-%d %H:%M"),
        "asleep": robot_flags["asleep"],
        "task": dict(task) if task["name"] else None,
    }


def boot():
    time.sleep(5)  # MCU hazir olsun
    mcu("pomodoro_config", config["work"], config["short"], config["long"])
    log("boot", version=VERSION)


threading.Thread(target=coach_loop, daemon=True).start()
threading.Thread(target=boot, daemon=True).start()

# ---------- ag arayuzu ----------
ui = WebUI()
ui.expose_api("GET", "/status", status)
ui.expose_api("GET", "/history", history)
ui.expose_api("GET", "/config", set_config)
ui.expose_api("GET", "/task", set_task)
ui.expose_api("GET", "/stats", lambda: {"packed": stats_packed()})
ui.expose_api("GET", "/wave", wave)
ui.expose_api("GET", "/see/{what}", see)
ui.expose_api("GET", "/hear", hear)
ui.expose_api("GET", "/cmd/{action}", lambda action: {"ok": mcu("pomodoro", action)})
ui.expose_api("GET", "/say", lambda text="": {"ok": mcu("say", text[:26])})
ui.expose_api("GET", "/face/{name}", lambda name, sec=3: {"ok": mcu("face", name, int(sec))})
ui.expose_api("GET", "/event/{name}", lambda name, text="", sec=4: {"ok": True, **event(name, text, sec)})
ui.expose_api("GET", "/ui/{name}", lambda name: {"ok": mcu("ui", name)})
ui.expose_api("GET", "/sound/{name}", lambda name: {"ok": mcu("sound", name)})
ui.expose_api("GET", "/tasks", set_tasks)
ui.expose_api("GET", "/tasks/show", show_tasks)
ui.expose_api("GET", "/report", show_report)

App.run()
