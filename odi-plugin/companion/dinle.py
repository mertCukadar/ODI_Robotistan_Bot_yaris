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
    "Kullanici sana sesli olarak sunu soyledi: \"{text}\". Ortam: {ctx}. "
    "Sicak ve oz bir cevap ver; soru kisa cevap istiyorsa kisa tut, bilgi istiyorsa en fazla 3 cumle. "
    "Cevap robotun 320x240 ekraninda okunacak. SADECE su JSON'u yaz, baska hicbir sey yazma: "
    "{{\"yuz\": \"happy|relax|focus|surprise|sad|neutral|sleepy\", \"yazi\": \"en fazla 200 karakter, Turkce harf kullanma\"}}"
)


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
            requests.get(f"{base}/face/focus", params={"sec": 8}, timeout=3)  # dusunuyor
            r = subprocess.run([self.path, "-p", CLAUDE_PROMPT.format(text=text, ctx=ctx), "--model", "haiku",
                                "--output-format", "text", "--strict-mcp-config", "--tools", ""],
                               capture_output=True, text=True, encoding="utf-8", timeout=60, cwd=os.path.expanduser("~"))
            out = (r.stdout or "").strip()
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
            requests.get(f"{base}/event/{face}", params={"text": reply, "sec": 6}, timeout=5)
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
            requests.get(f"{base}/face/focus", params={"sec": 6}, timeout=3)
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
