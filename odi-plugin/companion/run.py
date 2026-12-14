"""Odi goz + kulak yoneticisi (bu bilgisayarda).

    python run.py baslat   gerekirse kurar, sonra gor.py ve dinle.py'yi arka planda baslatir
    python run.py durdur   ikisini durdurur
    python run.py durum    calisiyorlar mi + son kayitlar

Kurulum ~/.odi altina yapilir:
    venv/      Python paketleri (ilk sefer ~1 GB)
    models/    el ve nesne modelleri (~12 MB)
    logs/      kurulum.log, goz.log, kulak.log
Paketleri zaten kurulu bir Python varsa ODI_PYTHON ortam degiskeniyle ya da
~/.odi/config.json icine "python": "<yol>" yazarak onu kullan.
"""
import json
import os
import signal
import subprocess
import sys
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import odi_common as odi  # noqa: E402

HOME = odi.HOME
VENV = os.path.join(HOME, "venv")
MODELS = os.path.join(HOME, "models")
LOGS = os.path.join(HOME, "logs")
PIDS = os.path.join(HOME, "pids.json")
MODEL_URLS = {
    "hand_landmarker.task": "https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/latest/hand_landmarker.task",
    "efficientdet_lite0.tflite": "https://storage.googleapis.com/mediapipe-models/object_detector/efficientdet_lite0/int8/latest/efficientdet_lite0.tflite",
}
PROGRAMS = {"goz": "gor.py", "kulak": "dinle.py"}


def say(msg):
    print(msg, flush=True)
    os.makedirs(LOGS, exist_ok=True)
    with open(os.path.join(LOGS, "kurulum.log"), "a", encoding="utf-8") as f:
        f.write(msg + "\n")


def venv_python():
    custom = os.environ.get("ODI_PYTHON") or odi.load_config().get("python")
    if custom:
        return custom
    return os.path.join(VENV, "Scripts" if os.name == "nt" else "bin", "python.exe" if os.name == "nt" else "python")


def has_deps(py):
    code = "import faster_whisper, sounddevice, mediapipe, cv2, requests"
    return subprocess.run([py, "-c", code], capture_output=True).returncode == 0


def install():
    py = venv_python()
    if os.path.exists(py) and has_deps(py):
        return py
    if not os.path.exists(py):
        say("Python ortami olusturuluyor: " + VENV)
        subprocess.run([sys.executable, "-m", "venv", VENV], check=True)
    say("Paketler kuruluyor (ilk sefer uzun surer)...")
    with open(os.path.join(LOGS, "kurulum.log"), "a", encoding="utf-8") as log:
        subprocess.run([py, "-m", "pip", "install", "--disable-pip-version-check", "--only-binary=:all:",
                        "-r", os.path.join(HERE, "requirements.txt")], stdout=log, stderr=log, check=True)
    say("Paketler tamam.")
    return py


def models():
    os.makedirs(MODELS, exist_ok=True)
    for name, url in MODEL_URLS.items():
        path = os.path.join(MODELS, name)
        if not os.path.exists(path):
            say(f"Model indiriliyor: {name}")
            urllib.request.urlretrieve(url, path)


def read_pids():
    try:
        with open(PIDS) as f:
            return json.load(f)
    except Exception:
        return {}


def alive(pid):
    if os.name == "nt":
        out = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True, text=True).stdout
        return str(pid) in out
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def baslat():
    running = {k: p for k, p in read_pids().items() if alive(p)}
    if len(running) == len(PROGRAMS):
        print("Goz ve kulak zaten calisiyor.")
        return
    os.makedirs(LOGS, exist_ok=True)
    open(os.path.join(LOGS, "kurulum.log"), "w").close()
    py = install()
    models()
    host = odi.find_robot()
    if not host:
        say("Odi agda bulunamadi; programlar yine de baslatiliyor, bulunca baglanacaklar.")
    pids = dict(running)
    env = {**os.environ, "PYTHONUNBUFFERED": "1", "PYTHONIOENCODING": "utf-8", "ODI_MODELS": MODELS}
    # Odi uygulamasindan baslatildiysa (ODI_HEARTBEAT) goz/kulak uygulama kapaninca kendiliginden kapanir
    flags = (subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW) if os.name == "nt" else 0
    for key, script in PROGRAMS.items():
        if key in running:
            continue
        log = open(os.path.join(LOGS, f"{key}.log"), "w", encoding="utf-8")
        args = [py, os.path.join(HERE, script)] + (["--robot", host] if host else [])
        p = subprocess.Popen(args, stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, env=env,
                             cwd=HERE, creationflags=flags, start_new_session=os.name != "nt")
        pids[key] = p.pid
    with open(PIDS, "w") as f:
        json.dump(pids, f)
    say(f"Basladi: goz ve kulak (Odi: {host or 'bulunamadi'}). Kayitlar: {LOGS}")


def durdur():
    pids = read_pids()
    for key, pid in pids.items():
        if not alive(pid):
            continue
        if os.name == "nt":
            subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True)
        else:
            os.killpg(os.getpgid(pid), signal.SIGTERM)
    if os.path.exists(PIDS):
        os.remove(PIDS)
    print("Goz ve kulak durduruldu." if pids else "Zaten calismiyordu.")


def tail(path, n=4):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            lines = [l.rstrip() for l in f if l.strip() and not l.startswith(("W0000", "I0000", "INFO:", "WARNING:"))]
        return lines[-n:]
    except FileNotFoundError:
        return []


def durum():
    pids = read_pids()
    for key in PROGRAMS:
        pid = pids.get(key)
        state = "calisiyor" if pid and alive(pid) else "calismiyor"
        print(f"{key}: {state}")
        for line in tail(os.path.join(LOGS, f"{key}.log")):
            print("   " + line)
    setup = tail(os.path.join(LOGS, "kurulum.log"), 2)
    if setup:
        print("kurulum: " + " | ".join(setup))


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "durum"
    {"baslat": baslat, "durdur": durdur, "durum": durum}.get(cmd, durum)()
