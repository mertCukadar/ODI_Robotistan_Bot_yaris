"""Odi kulak: bu bilgisayarin mikrofonunu dinler.

Konusma bitince Whisper ile yaziya cevirir. Yalnizca "Odi, ..." diye baslayan
cumleleri robota yollar (GET /hear). Robot cumleyi taniyamazsa ve bu
bilgisayarda oturumu acik bir Claude Code varsa, cumle Claude'a sorulur ve
cevabi Odi'nin ekraninda gorunur.

Calistirma: genelde run.py baslatir. Elle:
    python dinle.py
Secenekler:
    --robot 192.168.1.50   robotun adresi (bos: agda aranir)
    --model small          tiny | base | small | medium (buyudukce dogru ama yavas)
    --herkes               "Odi" demeden de her cumleyi yolla
    --claudesuz            taninmayan cumleleri Claude'a sorma
    --cihazlar             mikrofonlari listele ve cik
Ortam degiskenleri: ODI_MIC (mikrofon adinin bir parcasi, varsayilan C270),
ODI_CLAUDE (claude programinin yolu).
Uyandirma: "Odi, oksijen" gibi. Sadece "Odi" denirse robot "Efendim?" der ve 6 sn
boyunca Odi demeden soylenen cumleyi de dinler.
"""
import argparse
import glob
import json
import os
import queue
import re
import shutil
import subprocess
import sys
import threading
import time

import numpy as np
import requests
import sounddevice as sd
try:  # PyAV yalnizca dosyadan ses okumak icin; Odi sesi mikrofondan numpy olarak verir.
    import av  # noqa: F401
except ImportError:  # Windows Akilli Uygulama Denetimi av DLL'ini engelleyebiliyor
    import types
    sys.modules["av"] = types.ModuleType("av")
from faster_whisper import WhisperModel

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import odi_common  # noqa: E402

RATE = 16000
FRAME = 480  # 30 ms
HALLUCINATIONS = [  # Whisper'in sessizlikte/gurultude uydurdugu tipik cumleler
    "izlediginiz icin", "abone ol", "altyazi", "tesekkurler", "m.k.", "videoyu begen",
    "bir sonraki videoda", "hosca kalin", "...",
]
PROMPT = ("Odi, oksijen, hava nasil, baslat, dur, devam, atla, sifirla, mola, "
          "kalan sure, sicaklik, nem, isik, merhaba, nasilsin.")
WAKE_WORDS = {"odi", "odie", "ody", "odiy", "hodi", "oddi", "odii", "odiye", "odicim"}
TR = str.maketrans("çğıöşüâîûÇĞİÖŞÜ", "cgiosuaiucgiosu")
FACES = {"neutral", "happy", "angry", "sleepy", "focus", "relax", "surprise", "sad"}
# "Sunum gorevini yaptim", "odevi bitirdim, tik at": robot "gorev" kelimesini yakalayip listeyi acar,
# cumle Claude'a hic ulasmaz. Bu cumleler dogrudan Claude'a gider (Plan Defteri'nde isaretlenir).
DONE_RE = re.compile(r"\b(yaptim|bitirdim|bitti|tamamladim|tamamlandi|hallettim|tik at\w*|tikle\w*|isaretle\w*|"
                     r"geri al\w*|yapmadim|"
                     # yeni gorev: "zeki optimizasyon odevi yapilacak", "gorev ekle ...", "plan defterine yaz ..."
                     r"ekle\w*|yapilacak|\w+m[ae]m (?:lazim|gerek)\w*|not al|unutma|"
                     # seriler: "Odi, seriler", "Ingilizce serisini yaptim". Robot "seriler"de takiliyor (5 sn+).
                     r"seri\w*)\b")
# Odi'de tek liste sayfasi var. "Odi, gorevlerim" / "Odi, serilerim" (yalnizca gosterme) bilgisayarda
# ayri saklanan listeyi aninda yollar; isaretleme/ekleme gibi islemler yine Claude'a gider.
ACTION_RE = re.compile(r"\b(yaptim|bitirdim|bitti|tamamladim|tamamlandi|hallettim|tik at\w*|tikle\w*|isaretle\w*|"
                       r"geri al\w*|yapmadim|ekle\w*|yapilacak|\w+m[ae]m (?:lazim|gerek)\w*|not al|unutma|"
                       r"tehlike\w*|kirildi|kac gun\w*)\b")
SERI_RE = re.compile(r"\bseri\w*")
GOREV_RE = re.compile(r"\b(gorev\w*|yapilacaklar\w*)")
USAGE_RE = re.compile(r"\b(limit\w*|kullanim\w*|kota\w*|claude hakk\w*|ne kadar hakk\w*|kac mesaj\w*)\b")


def norm(s):
    return s.translate(TR).lower()


def find_mic(hint):
    for i, d in enumerate(sd.query_devices()):
        if d["max_input_channels"] > 0 and hint.lower() in d["name"].lower():
            return i
    return None


def load_model(name, threads=0):
    try:
        m = WhisperModel(name, device="cuda", compute_type="float16")
        list(m.transcribe(np.zeros(RATE, dtype=np.float32), language="tr")[0])  # DLL eksikse burada patlar
        print(f"Model: {name} (ekran karti)")
        return m
    except Exception as e:
        print(f"Ekran karti kullanilamadi ({type(e).__name__}), islemciyle devam.")
        # cekirdek: 0 = otomatik (cekirdeklerin yarisi, en az 4, en fazla 8; gerisi goz ve sisteme kalir)
        n = int(threads) or max(4, min(8, (os.cpu_count() or 4) // 2))
        m = WhisperModel(name, device="cpu", compute_type="int8", cpu_threads=n)
        list(m.transcribe(np.zeros(RATE // 2, dtype=np.float32), language="tr")[0])  # ilk cumle gecikmesin
        print(f"Model: {name} (islemci, {n} cekirdek)")
        return m


def transcribe(model, audio):
    peak = np.abs(audio).max()
    if peak > 0:
        audio = audio * min(0.9 / peak, 30.0)  # kamera mikrofonlari kisik, sesi yukselt
    segments, _ = model.transcribe(audio, language="tr", beam_size=1, initial_prompt=PROMPT,
                                   condition_on_previous_text=False, vad_filter=False,
                                   without_timestamps=True, temperature=0.0)
    texts = [s.text.strip() for s in segments if s.no_speech_prob <= 0.6 and s.avg_logprob >= -1.0]
    text = " ".join(texts).strip()
    n = norm(text)
    if len(re.sub(r"[^a-z]", "", n)) < 2 or any(h in n for h in HALLUCINATIONS):
        return ""
    return text


# ---------- Claude'a sorma (istege bagli) ----------
def find_claude():
    if os.environ.get("ODI_CLAUDE"):
        return os.environ["ODI_CLAUDE"]
    path = shutil.which("claude")
    if path:
        return path
    # Claude masaustu uygulamasinin icindeki Claude Code (Windows)
    pattern = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Claude-Data", "*", "claude-code", "*", "*", "claude.exe")
    found = sorted(glob.glob(pattern), key=os.path.getmtime)
    return found[-1] if found else None


CLAUDE_PROMPT = (
    "Sen Odi adinda kucuk, neseli, biraz sakaci bir masa robotusun; kullanicinin pomodoro arkadasisin. "
    "Kullanici sana sesli olarak sunu soyledi: \"{text}\". (Ses tanima bazen kelimeleri bozar; en makul anlami sec.) "
    "Ortam ozeti: {ctx}. "
    "Istege uyan Odi skill'ini (odi-ortam, odi-pomodoro, odi-mola, odi-odak-analizi, odi-gun-sonu, "
    "odi-verim-oruntusu, odi-netlestirme, odi-oneri-dogrulama, odi-karar-aciklama, odi-gorevler, odi-seriler) Skill araciyla ac "
    "ve talimatlarini uygula; veriyi odi_* araclariyla (gerekirse Plan Defteri ile) gercekten oku, sayi uydurma. "
    "Bir sey yapacagini soylediysen (sayaci baslatmak, sure ayarlamak, gorev eklemek ya da isaretlemek) araci gercekten cagir. "
    "odi_goster ve odi_yuz kullanma; cevabi ekrana ben yazacagim. "
    "Cevap robotun 320x240 ekraninda okunacak. En sonda SADECE su JSON'u yaz: "
    "{{\"yuz\": \"happy|relax|focus|surprise|sad|neutral|sleepy\", \"yazi\": \"en fazla 200 karakter, Turkce harf kullanma\"}}"
)

# Sesli istekte Claude'un kullanabilecegi araclar. Plan Defteri'nden yalnizca okuma.
CLAUDE_ALLOWED = [
    "Skill", "mcp__plugin_odi_odi",
    "mcp__claude_ai_plan_defteri__list_tasks", "mcp__claude_ai_plan_defteri__list_topics",
    "mcp__claude_ai_plan_defteri__get_tag_overview", "mcp__claude_ai_plan_defteri__get_daily_summary",
    "mcp__claude_ai_plan_defteri__get_current_date",
    # "X'i yaptim, tik at": kullanici sesle istediginde gorevi isaretler / geri alir. Silme izni yok.
    "mcp__claude_ai_plan_defteri__complete_task", "mcp__claude_ai_plan_defteri__reopen_task",
    # "X yapilacak", "gorev ekle X": yeni gorev ekler.
    "mcp__claude_ai_plan_defteri__create_task",
    # Seriler: "X serisini yaptim" isaretler, "geri al" kaldirir.
    "mcp__claude_ai_plan_defteri__check_in_topic", "mcp__claude_ai_plan_defteri__uncheck_topic",
]
CLAUDE_DENIED = ["mcp__plugin_odi_odi__odi_goster", "mcp__plugin_odi_odi__odi_yuz"]


class ClaudeHelper:
    def __init__(self, enabled):
        self.path = find_claude() if enabled else None
        self.disabled_reason = None if self.path else ("kapali" if not enabled else "claude bulunamadi")
        self.busy = False
        print(f"Claude: {self.path or self.disabled_reason}")

    def ask(self, text, base):
        if self.disabled_reason or self.busy:
            return
        self.busy = True
        threading.Thread(target=self._ask, args=(text, base), daemon=True).start()

    def _ask(self, text, base):
        try:
            try:
                s = requests.get(f"{base}/status", timeout=3).json()
                p, sn = s["pomodoro"], s["sensors"]
                ctx = (f"pomodoro {p['phase']} ({'calisiyor' if p['running'] else 'durdu'}), kalan "
                       f"{p['remaining_text']}, bugun {p['done']} pomodoro; {sn.get('temp')}C, eCO2 {sn.get('eco2')}")
            except Exception:
                ctx = "bilinmiyor"
            try:  # dusunuyor yuzu (skill + arac ~15 sn); robot gec cevap verirse soru yine Claude'a gitsin
                requests.get(f"{base}/face/focus", params={"sec": 30}, timeout=8)
            except Exception:
                pass
            # Istem stdin'den verilir: claude.CMD (npm) cmd.exe uzerinden calisir ve istemdeki "|" gibi
            # karakterleri komut sanip bozar. Skill'ler ve Odi araclari acik; yoksa Claude veriyi goremez, uydurur.
            r = subprocess.run([self.path, "-p", "--model", "sonnet", "--output-format", "json",
                                "--allowedTools", *CLAUDE_ALLOWED, "--disallowedTools", *CLAUDE_DENIED],
                               input=CLAUDE_PROMPT.format(text=text, ctx=ctx),
                               capture_output=True, text=True, encoding="utf-8", timeout=120, cwd=os.path.expanduser("~"))
            raw = (r.stdout or "").strip()
            if r.returncode != 0 and not raw:
                print(f"  -> Claude hata verdi ({r.returncode}): {(r.stderr or '').strip()[:200]}")
            try:
                res = json.loads(raw)
                out = str(res.get("result", ""))
                print(f"  -> Claude {res.get('num_turns')} adim, {res.get('duration_ms', 0) / 1000:.1f} sn")
            except ValueError:
                out = raw
            if "not logged in" in out.lower() or "/login" in out:
                self.disabled_reason = "Claude Code'da oturum acik degil (bir kez 'claude' calistirip giris yap)"
                print("Claude: " + self.disabled_reason)
                return
            m = re.search(r"\{.*\}", out, re.S)
            data = json.loads(m.group(0)) if m else {}
            face = data.get("yuz") if data.get("yuz") in FACES else "happy"
            reply = str(data.get("yazi", "")).translate(TR)[:220].strip() or "Hmm, bilemedim :)"
            print(f"  -> Claude: {reply} ({face})")
            # robot uzun cevabi kendisi tam ekran mesaj sayfasinda gosterir
            for _ in range(3):  # robot mesgulse cevap kaybolmasin
                try:
                    requests.get(f"{base}/event/{face}", params={"text": reply, "sec": max(10, len(reply) // 8)}, timeout=10)  # okuma suresi
                    break
                except Exception as e:
                    print(f"  -> ekrana yollanamadi, tekrar: {e}")
        except Exception as e:
            print(f"  -> Claude'a sorulamadi: {e}")
        finally:
            self.busy = False

    # ---------- Claude kullanimi ("Odi, limitim ne?") ----------
    def usage(self, base):
        if not self.path or self.busy:
            return
        self.busy = True
        threading.Thread(target=self._usage, args=(base,), daemon=True).start()

    def _usage(self, base):
        try:
            try:
                requests.get(f"{base}/face/focus", params={"sec": 6}, timeout=8)
            except Exception:
                pass
            r = subprocess.run([self.path, "-p", "/usage", "--output-format", "text"], capture_output=True,
                               text=True, encoding="utf-8", timeout=60, cwd=os.path.expanduser("~"))
            out = r.stdout or ""
            day = re.search(r"Last 24h\D*([\d,.]+)\s*requests\D*([\d,.]+)\s*sessions", out)
            week = re.search(r"Last 7d\D*([\d,.]+)\s*requests\D*([\d,.]+)\s*sessions", out)
            plan = "abonelik" if "subscription" in out else "API"
            if not day and not week:
                text = "Kullanim bilgisi alinamadi. Claude uygulamasinda Ayarlar > Kullanim'a bak."
            else:
                parts = []
                if day:
                    parts.append(f"Son 24 saat: {day.group(1)} istek, {day.group(2)} oturum.")
                if week:
                    parts.append(f"Son 7 gun: {week.group(1)} istek.")
                parts.append(f"({plan}) Kalan limit yuzdesi: Claude > Ayarlar > Kullanim.")
                text = " ".join(parts)
            print(f"  -> Kullanim: {text}")
            requests.get(f"{base}/event/relax", params={"text": text, "sec": 15}, timeout=5)
        except Exception as e:
            print(f"  -> Claude'a sorulamadi: {e}")
        finally:
            self.busy = False


def main():
    cfg = odi_common.settings("kulak")  # ~/.odi/config.json "kulak" bolumu
    ap = argparse.ArgumentParser()
    ap.add_argument("--robot", default=None)
    ap.add_argument("--model", default=cfg["model"])
    ap.add_argument("--herkes", action="store_true")
    ap.add_argument("--claudesuz", action="store_true", default=not cfg["claude"])
    ap.add_argument("--cihazlar", action="store_true")
    args = ap.parse_args()

    if args.cihazlar:
        print(sd.query_devices())
        return

    odi_common.watchdog("kulak")
    end_silence = float(cfg["sessizlik_sn"])
    awake_sec = float(cfg["uyanik_kalma_sn"])
    print(f"Ayarlar: model={args.model}, sessizlik={end_silence} sn")
    hint = os.environ.get("ODI_MIC", cfg["mikrofon"])
    mic = find_mic(hint)
    if mic is None:
        sys.exit(f"'{hint}' adli mikrofon bulunamadi. ODI_MIC ile baska bir mikrofon sec; liste: --cihazlar")
    print(f"Mikrofon: {sd.query_devices(mic)['name']}")
    host = args.robot or odi_common.find_robot()
    if not host:
        sys.exit("Odi agda bulunamadi. --robot <ip> ile adres ver.")
    print(f"Odi: {host}")
    model = load_model(args.model, cfg["cekirdek"])
    base = f"http://{host}:7000"
    http = requests.Session()  # baglanti acik kalir
    claude = ClaudeHelper(not args.claudesuz)
    awake_until = 0.0  # "Odi" dendikten sonra kisa sure uyandirma kelimesi gerekmez
    if not args.herkes:
        print('Yalnizca "Odi, ..." diye baslayan cumleler robota gider. (Herkesi dinlemek icin --herkes)')

    q = queue.Queue()
    stream = sd.InputStream(device=mic, channels=1, samplerate=RATE, blocksize=FRAME, dtype="float32",
                            callback=lambda data, *_: q.put(data[:, 0].copy()))
    noise, speech, silent, active, pre = 0.002, [], 0, False, []
    print("Dinliyorum... (cikmak icin Ctrl+C)")
    with stream:
        while True:
            f = q.get()
            rms = float(np.sqrt(np.mean(f ** 2)))
            if not active:
                a = 0.05 if rms < noise * 3 else 0.002  # gurultu artarsa yavasca uyum sagla
                noise = (1 - a) * noise + a * rms
                pre = (pre + [f])[-10:]
                if rms > max(noise * 3.5, 0.004):
                    active, speech, silent = True, list(pre), 0
                continue
            speech.append(f)
            silent = silent + 1 if rms < max(noise * 2.0, 0.003) else 0
            dur = len(speech) * FRAME / RATE
            if not (silent * FRAME / RATE > end_silence or dur > 8):
                continue
            active = False
            if dur < 0.5:
                continue
            t0 = time.time()
            text = transcribe(model, np.concatenate(speech))
            if not text:
                continue
            command = text
            if not args.herkes:
                words = re.findall(r"[a-z0-9']+", norm(text))
                idx = next((i for i, w in enumerate(words[:3]) if w.strip("'") in WAKE_WORDS), None)
                if idx is None:
                    if time.time() > awake_until:
                        continue  # odadaki baska konusma: yazdirma bile
                else:
                    command = " ".join(words[idx + 1:])
                    if not command:  # sadece "Odi" dendi: dinlemeye gecsin
                        awake_until = time.time() + awake_sec
                        print(f"Duydum: Odi -> dinliyor ({awake_sec:.0f} sn)")
                        try:
                            http.get(f"{base}/event/surprise", params={"text": "Efendim?", "sec": 3}, timeout=5)
                        except Exception as e:
                            print(f"  -> robota ulasilamadi: {e}")
                        continue
                awake_until = 0
            print(f"Duydum ({time.time() - t0:.1f} sn): {command}")
            n = norm(command)
            kind = None
            if not ACTION_RE.search(n):  # sadece "goster" istegi
                kind = "seriler" if SERI_RE.search(n) else "gorevler" if GOREV_RE.search(n) else None
            if kind:
                saved = odi_common.load_list(kind)
                if saved:
                    try:
                        http.get(f"{base}/tasks", params={"items": saved["items"], "title": saved["title"],
                                                         "show": 1}, timeout=8)
                        print(f"  -> {kind} listesi gosterildi (kayit: {saved.get('saved')})")
                    except Exception as e:
                        print(f"  -> robota ulasilamadi: {e}")
                    continue
                if not claude.disabled_reason:  # henuz kayitli liste yok: Claude Plan Defteri'nden getirsin
                    print(f"  -> kayitli {kind} listesi yok, Claude'a")
                    claude.ask(command, base)
                    continue
            if DONE_RE.search(n) and not claude.disabled_reason:  # gorev isaretleme: Claude'a
                print("  -> gorev/seri islemi, dogrudan Claude'a")
                claude.ask(command, base)
                continue
            if USAGE_RE.search(norm(command)):  # Claude kullanimi: robota degil Claude Code'a sorulur
                claude.usage(base)
                continue
            try:
                t1 = time.time()
                r = http.get(f"{base}/hear", params={"text": command}, timeout=5).json()
                res = r.get("result") or {}
                print(f"  -> robot ({time.time() - t1:.2f} sn): {res.get('text') or r.get('intent') or r.get('reason') or r}")
                if not r.get("ok") and r.get("reason") == "anlasilmadi":
                    claude.ask(command, base)
            except Exception as e:
                print(f"  -> robota ulasilamadi: {e}")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nGorusuruz!")
