"""Odi masaustu uygulamasi: Odi'yi tek yerden gormek ve yonetmek.

Sekmeler:
  Durum     robot (sayac, sensorler), goz/kulak (kamera/mikrofon) ac-kapat, Claude hesabi ve modeli,
            Odi'ye bagli Claude oturumlari
  Seriler   Plan Defteri konulari (seri, en uzun, bugun); pomodoro bitince secili konuyu isaretler
  Skill'ler eklentideki skill'ler: ne yapar, ne zaman kullanilir
  Olaylar   robotun bugunku defteri + goz/kulagin son kayitlari (ne zaman ne yapti)
  Ayarlar   robot adresi, goz/kulak ayarlari, Plan Defteri API anahtari

Kurallar: goz ve kulak YALNIZCA dugmeyle acilir. Uygulama kapaninca, ya da bilgisayar uykuya gidip
donunce kapanir (odi_common.watchdog). Plan Defteri anahtari Windows Kimlik Bilgisi Yoneticisi'nde
saklanir, dosyaya yazilmaz.
"""
import ctypes
import glob
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
import tkinter as tk
import webbrowser
from datetime import date
from tkinter import messagebox, ttk

import keyring
import pystray
import requests
from PIL import Image, ImageDraw

FROZEN = getattr(sys, "frozen", False)


def _plugin_root():
    if not FROZEN:
        return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    try:
        with open(os.path.join(os.path.expanduser("~"), ".odi", "config.json"), encoding="utf-8") as f:
            r = json.load(f).get("plugin_root")
        if r and os.path.isdir(r):
            return r
    except Exception:
        pass
    return os.path.join(os.path.dirname(sys.executable), "odi-plugin")


ROOT = _plugin_root()
sys.path.insert(0, ROOT)
import odi_common as odi  # noqa: E402

RUN_PY = os.path.join(ROOT, "companion", "run.py")
LOGS = os.path.join(odi.HOME, "logs")
PIDS = os.path.join(odi.HOME, "pids.json")
PD_URL = "https://task.ta2kmk.com"
PD_API = PD_URL + "/api/v1"
KEYRING = ("odi-plan-defteri", "api-key")
NO_WINDOW = 0x08000000 if os.name == "nt" else 0
EAR_MODEL = "Claude Haiku (hizli model)"

C_BG, C_CARD, C_TEXT, C_MUTED = "#15171c", "#1f232b", "#e8e8e8", "#8a909c"
C_OK, C_WARN, C_BAD, C_ACCENT = "#4cc38a", "#f0b429", "#ef5350", "#f28c38"


# ---------- yardimcilar ----------
def pid_alive(pid):
    if not pid:
        return False
    if os.name != "nt":
        try:
            os.kill(pid, 0)
            return True
        except OSError:
            return False
    h = ctypes.windll.kernel32.OpenProcess(0x1000, False, int(pid))  # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return False
    code = ctypes.c_ulong()
    ctypes.windll.kernel32.GetExitCodeProcess(h, ctypes.byref(code))
    ctypes.windll.kernel32.CloseHandle(h)
    return code.value == 259  # STILL_ACTIVE


def companion_state():
    try:
        with open(PIDS) as f:
            pids = json.load(f)
    except Exception:
        pids = {}
    return {k: pid_alive(pids.get(k)) for k in ("goz", "kulak")}


def system_python():
    cfg = odi.load_config()
    for cand in (cfg.get("python"), shutil.which("python"), shutil.which("py")):
        if cand and os.path.exists(cand):
            return cand
    return "python"


def find_claude():
    path = shutil.which("claude")
    if path:
        return path
    pattern = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Claude-Data", "*", "claude-code", "*", "*", "claude.exe")
    found = sorted(glob.glob(pattern), key=os.path.getmtime)
    return found[-1] if found else None


def run_quiet(args, timeout=60):
    return subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=timeout, creationflags=NO_WINDOW, cwd=os.path.expanduser("~"))


def mcp_sessions():
    """Odi'ye bagli Claude oturumlari: her oturum kendi odi_mcp.py surecini acar."""
    if os.name != "nt":
        return []
    ps = ("Get-CimInstance Win32_Process -Filter \"Name like 'python%'\" | "
          "Where-Object { $_.CommandLine -like '*odi_mcp.py*' } | "
          "Select-Object ProcessId,ParentProcessId,@{n='Start';e={$_.CreationDate.ToString('dd.MM HH:mm')}} | "
          "ConvertTo-Json -Compress")
    try:
        out = run_quiet(["powershell", "-NoProfile", "-Command", ps], timeout=20).stdout.strip()
        rows = json.loads(out) if out else []
        rows = rows if isinstance(rows, list) else [rows]
    except Exception:
        return []
    ids = {r["ProcessId"] for r in rows}
    # Windows'ta python baslatici + asil surec ikili gorunur: yalnizca ust surecini sayiyoruz
    return [r for r in rows if r["ParentProcessId"] not in ids]


def kill_tree(pid):
    run_quiet(["taskkill", "/PID", str(pid), "/T", "/F"], timeout=20)


def face_icon(size=64, color=C_ACCENT):
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([2, 6, size - 2, size - 6], radius=12, fill="#1b1e24", outline=color, width=3)
    e = size // 7
    for cx in (size * 0.33, size * 0.67):
        d.ellipse([cx - e, size * 0.42 - e, cx + e, size * 0.42 + e], fill="#00e5ff")
    d.arc([size * 0.35, size * 0.5, size * 0.65, size * 0.72], 20, 160, fill="#00e5ff", width=3)
    return img


# ---------- uygulama ----------
class OdiApp:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("Odi")
        self.root.geometry("860x600")
        self.root.minsize(760, 520)
        self.root.configure(bg=C_BG)
        self.root.protocol("WM_DELETE_WINDOW", self.hide)
        self._icon_img = face_icon(64)
        try:
            from PIL import ImageTk
            self._tk_icon = ImageTk.PhotoImage(self._icon_img)
            self.root.iconphoto(True, self._tk_icon)
        except Exception:
            pass
        self.host = None
        self.robot = {}
        self.claude = {"path": find_claude(), "email": "?", "plan": "?", "logged": None}
        self.usage_text = "Kullanim: 'Yenile'ye bas"
        self.sessions = []
        self.topics = []
        self.started_at = time.strftime("%H:%M:%S")
        self.checked_events = set()
        self.busy = False
        self._style()
        self._build()
        threading.Thread(target=self._heartbeat, daemon=True).start()
        threading.Thread(target=self._poll_robot, daemon=True).start()
        threading.Thread(target=self.refresh_claude, daemon=True).start()
        threading.Thread(target=self.refresh_sessions, daemon=True).start()
        threading.Thread(target=self.refresh_topics, daemon=True).start()
        self._tray()
        self._tick()

    # ----- gorunum -----
    def _style(self):
        s = ttk.Style(self.root)
        s.theme_use("clam")
        s.configure(".", background=C_BG, foreground=C_TEXT, fieldbackground=C_CARD, font=("Segoe UI", 10))
        s.configure("TNotebook", background=C_BG, borderwidth=0)
        s.configure("TNotebook.Tab", background=C_CARD, foreground=C_MUTED, padding=(16, 6))
        s.map("TNotebook.Tab", background=[("selected", C_ACCENT)], foreground=[("selected", "#111")])
        s.configure("Card.TFrame", background=C_CARD)
        s.configure("Card.TLabel", background=C_CARD, foreground=C_TEXT)
        s.configure("Muted.TLabel", background=C_CARD, foreground=C_MUTED, font=("Segoe UI", 9))
        s.configure("H.TLabel", background=C_CARD, foreground=C_ACCENT, font=("Segoe UI Semibold", 11))
        s.configure("Big.TLabel", background=C_CARD, foreground=C_TEXT, font=("Segoe UI Semibold", 20))
        s.configure("TButton", background="#2b303a", foreground=C_TEXT, padding=(10, 4))
        s.map("TButton", background=[("active", "#3a404c")])
        s.configure("Accent.TButton", background=C_ACCENT, foreground="#111")
        s.configure("Treeview", background=C_CARD, fieldbackground=C_CARD, foreground=C_TEXT, rowheight=26)
        s.configure("Treeview.Heading", background="#2b303a", foreground=C_TEXT)
        s.configure("TCombobox", fieldbackground=C_CARD, background="#2b303a", foreground=C_TEXT)
        s.map("TCombobox", fieldbackground=[("readonly", C_CARD)], foreground=[("readonly", C_TEXT)])
        s.configure("TEntry", fieldbackground=C_BG, foreground=C_TEXT, insertcolor=C_TEXT)

    def card(self, parent, title):
        f = ttk.Frame(parent, style="Card.TFrame", padding=12)
        ttk.Label(f, text=title, style="H.TLabel").pack(anchor="w")
        return f

    def _build(self):
        nb = ttk.Notebook(self.root)
        nb.pack(fill="both", expand=True, padx=10, pady=10)
        self.tab_status = ttk.Frame(nb, padding=6)
        self.tab_streak = ttk.Frame(nb, padding=6)
        self.tab_skills = ttk.Frame(nb, padding=6)
        self.tab_events = ttk.Frame(nb, padding=6)
        self.tab_settings = ttk.Frame(nb, padding=6)
        for t, name in ((self.tab_status, "Durum"), (self.tab_streak, "Seriler"), (self.tab_skills, "Skill'ler"),
                        (self.tab_events, "Olaylar"), (self.tab_settings, "Ayarlar")):
            nb.add(t, text=name)
        self._build_status()
        self._build_streak()
        self._build_skills()
        self._build_events()
        self._build_settings()

    # ----- Durum -----
    def _build_status(self):
        t = self.tab_status
        t.columnconfigure(0, weight=1, uniform="col")
        t.columnconfigure(1, weight=1, uniform="col")

        c = self.card(t, "Odi robotu")
        c.grid(row=0, column=0, sticky="nsew", padx=4, pady=4)
        self.l_robot = ttk.Label(c, text="Araniyor...", style="Big.TLabel")
        self.l_robot.pack(anchor="w", pady=(6, 0))
        self.l_robot2 = ttk.Label(c, text="", style="Card.TLabel", justify="left")
        self.l_robot2.pack(anchor="w")

        c = self.card(t, "Goz ve kulak (bu bilgisayar)")
        c.grid(row=0, column=1, sticky="nsew", padx=4, pady=4)
        self.l_cam = ttk.Label(c, text="", style="Big.TLabel")
        self.l_cam.pack(anchor="w", pady=(6, 0))
        self.l_cam2 = ttk.Label(c, text="", style="Muted.TLabel", justify="left", wraplength=360)
        self.l_cam2.pack(anchor="w")
        self.b_cam = ttk.Button(c, text="Goz ve kulagi ac", style="Accent.TButton", command=self.toggle_companion)
        self.b_cam.pack(anchor="w", pady=(8, 0))

        c = self.card(t, "Claude")
        c.grid(row=1, column=0, sticky="nsew", padx=4, pady=4)
        self.l_claude = ttk.Label(c, text="", style="Card.TLabel", justify="left", wraplength=380)
        self.l_claude.pack(anchor="w", pady=(6, 0))
        self.l_usage = ttk.Label(c, text="", style="Muted.TLabel", justify="left", wraplength=360)
        self.l_usage.pack(anchor="w", pady=(6, 0))
        row = ttk.Frame(c, style="Card.TFrame")
        row.pack(anchor="w", pady=(8, 0))
        ttk.Button(row, text="Kullanimi yenile", command=lambda: threading.Thread(
            target=self.refresh_usage, daemon=True).start()).pack(side="left")
        ttk.Button(row, text="Kalan limit (claude.ai)", command=lambda: webbrowser.open(
            "https://claude.ai/settings/usage")).pack(side="left", padx=6)

        c = self.card(t, "Odi'ye bagli Claude oturumlari")
        c.grid(row=1, column=1, sticky="nsew", padx=4, pady=4)
        ttk.Label(c, text="Her Claude oturumu (uygulama penceresi ya da terminal) Odi araçlarını kendi "
                          "bağlantısıyla açar. Eski oturumlar kapatılmadıkça bağlantıları açık kalır.",
                  style="Muted.TLabel", justify="left", wraplength=380).pack(anchor="w", pady=(4, 4))
        self.tv_sess = ttk.Treeview(c, columns=("pid", "start"), show="headings", height=4)
        self.tv_sess.heading("pid", text="Surec")
        self.tv_sess.heading("start", text="Baslangic")
        self.tv_sess.column("pid", width=90)
        self.tv_sess.column("start", width=120)
        self.tv_sess.pack(fill="x")
        row = ttk.Frame(c, style="Card.TFrame")
        row.pack(anchor="w", pady=(6, 0))
        ttk.Button(row, text="Yenile", command=lambda: threading.Thread(
            target=self.refresh_sessions, daemon=True).start()).pack(side="left")
        ttk.Button(row, text="Secileni kapat", command=self.kill_session).pack(side="left", padx=6)
        t.rowconfigure(1, weight=1)

    # ----- Seriler -----
    def _build_streak(self):
        t = self.tab_streak
        c = self.card(t, "Plan Defteri serileri")
        c.pack(fill="both", expand=True, padx=4, pady=4)
        self.l_streak = ttk.Label(c, text="", style="Muted.TLabel", wraplength=780, justify="left")
        self.l_streak.pack(anchor="w", pady=(4, 6))
        self.tv_topics = ttk.Treeview(c, columns=("name", "cur", "best", "total", "today"), show="headings", height=10)
        for col, txt, w in (("name", "Konu", 260), ("cur", "Seri (gun)", 90), ("best", "En uzun", 90),
                            ("total", "Toplam gun", 90), ("today", "Bugun", 160)):
            self.tv_topics.heading(col, text=txt)
            self.tv_topics.column(col, width=w, anchor="w" if col == "name" else "center")
        self.tv_topics.pack(fill="both", expand=True)
        row = ttk.Frame(c, style="Card.TFrame")
        row.pack(fill="x", pady=(8, 0))
        ttk.Button(row, text="Yenile", command=lambda: threading.Thread(
            target=self.refresh_topics, daemon=True).start()).pack(side="left")
        ttk.Button(row, text="Secileni bugun isaretle", style="Accent.TButton",
                   command=self.checkin_selected).pack(side="left", padx=6)
        ttk.Button(row, text="Odi'nin ekraninda goster", command=self.show_topics_on_odi).pack(side="left")
        row2 = ttk.Frame(c, style="Card.TFrame")
        row2.pack(fill="x", pady=(10, 0))
        ttk.Label(row2, text="Pomodoro bitince bu konuyu isaretle:", style="Card.TLabel").pack(side="left")
        self.cb_auto = ttk.Combobox(row2, state="readonly", width=34)
        self.cb_auto.pack(side="left", padx=6)
        self.cb_auto.bind("<<ComboboxSelected>>", self._auto_topic_changed)

    # ----- Skill'ler -----
    def _build_skills(self):
        t = self.tab_skills
        c = self.card(t, "Claude'un Odi icin kullandigi skill'ler")
        c.pack(fill="both", expand=True, padx=4, pady=4)
        ttk.Label(c, text="Skill'ler Claude uygulamasinda calisir: Claude'a dogal dille yaz, uygun skill'i kendisi "
                          "secer. Robota sesle 'Odi, ...' diye soylenen kisa komutlar ise skill'siz, robotun "
                          "kendisinde calisir.", style="Muted.TLabel", wraplength=780, justify="left").pack(anchor="w")
        body = ttk.Frame(c, style="Card.TFrame")
        body.pack(fill="both", expand=True, pady=(8, 0))
        self.lb_skills = tk.Listbox(body, width=26, bg=C_BG, fg=C_TEXT, selectbackground=C_ACCENT,
                                    selectforeground="#111", borderwidth=0, highlightthickness=0,
                                    font=("Segoe UI", 10))
        self.lb_skills.pack(side="left", fill="y")
        self.tx_skill = tk.Text(body, wrap="word", bg=C_BG, fg=C_TEXT, borderwidth=0, padx=10, pady=8,
                                font=("Segoe UI", 10))
        self.tx_skill.pack(side="left", fill="both", expand=True, padx=(8, 0))
        self.skills = self._load_skills()
        for s in self.skills:
            self.lb_skills.insert("end", s["title"])
        self.lb_skills.bind("<<ListboxSelect>>", self._show_skill)
        if self.skills:
            self.lb_skills.selection_set(0)
            self._show_skill()

    def _load_skills(self):
        out = []
        for path in sorted(glob.glob(os.path.join(ROOT, "skills", "*", "SKILL.md"))):
            with open(path, encoding="utf-8") as f:
                txt = f.read()
            m = re.match(r"---\s*\nname:\s*(.+?)\s*\ndescription:\s*(.+?)\n---", txt, re.S)
            if not m:
                continue
            name, desc = m.group(1).strip(), m.group(2).strip()
            code = re.search(r"\((S\d\d)\)", txt)
            examples = [e for e in re.findall(r'"([^"]{6,60})"', desc) if " " in e]
            heads = [re.sub(r"^\d+[.)]\s*", "", h) for h in re.findall(r"^##\s+(.+)$", txt, re.M)]
            # "Ne yapar": aciklamanin ornek cumlelerden onceki kismi
            what = re.split(r"(?<=[a-z\)])\.\s+", desc, maxsplit=1)[0].strip().rstrip(".") + "."
            out.append({"name": name, "title": name + (f"  ({code.group(1)})" if code else ""),
                        "desc": what or desc, "examples": examples, "steps": heads})
        return out

    def _show_skill(self, _e=None):
        sel = self.lb_skills.curselection()
        if not sel:
            return
        s = self.skills[sel[0]]
        tx = self.tx_skill
        tx.configure(state="normal")
        tx.delete("1.0", "end")
        tx.tag_configure("h", foreground=C_ACCENT, font=("Segoe UI Semibold", 12))
        tx.tag_configure("m", foreground=C_MUTED)
        tx.insert("end", s["name"] + "\n", "h")
        tx.insert("end", "\nNe yapar\n", "m")
        tx.insert("end", s["desc"] + "\n")
        if s["examples"]:
            tx.insert("end", "\nClaude'a soyle (ornek)\n", "m")
            for ex in s["examples"][:8]:
                tx.insert("end", f"  - {ex}\n")
        if s["steps"]:
            tx.insert("end", "\nAdimlari\n", "m")
            for i, h in enumerate(s["steps"], 1):
                tx.insert("end", f"  {i}. {h}\n")
        tx.configure(state="disabled")

    # ----- Olaylar -----
    def _build_events(self):
        t = self.tab_events
        c = self.card(t, "Ne zaman ne yapti")
        c.pack(fill="both", expand=True, padx=4, pady=4)
        ttk.Label(c, text="Solda robotun bugunku defteri, sagda bu bilgisayardaki goz ve kulagin son kayitlari. "
                          "5 sn'de bir yenilenir.", style="Muted.TLabel").pack(anchor="w")
        body = ttk.Frame(c, style="Card.TFrame")
        body.pack(fill="both", expand=True, pady=(6, 0))
        self.tx_hist = tk.Text(body, wrap="none", bg=C_BG, fg=C_TEXT, borderwidth=0, font=("Consolas", 9), width=48)
        self.tx_hist.pack(side="left", fill="both", expand=True)
        self.tx_logs = tk.Text(body, wrap="word", bg=C_BG, fg=C_TEXT, borderwidth=0, font=("Consolas", 9))
        self.tx_logs.pack(side="left", fill="both", expand=True, padx=(8, 0))

    # ----- Ayarlar -----
    def _build_settings(self):
        t = self.tab_settings
        canvas = ttk.Frame(t)
        canvas.pack(fill="both", expand=True)
        c = self.card(canvas, "Plan Defteri baglantisi")
        c.pack(fill="x", padx=4, pady=4)
        ttk.Label(c, text="Plan Defteri > AI erisimi sayfasinda 'topics:read' ve 'topics:write' yetkili bir anahtar "
                          "olustur ve buraya yapistir. Anahtar Windows Kimlik Bilgisi Yoneticisi'nde saklanir; "
                          "dosyaya yazilmaz.", style="Muted.TLabel", wraplength=780, justify="left").pack(anchor="w")
        row = ttk.Frame(c, style="Card.TFrame")
        row.pack(fill="x", pady=(6, 0))
        self.e_key = ttk.Entry(row, show="*", width=50)
        self.e_key.pack(side="left")
        ttk.Button(row, text="Kaydet", style="Accent.TButton", command=self.save_key).pack(side="left", padx=6)
        ttk.Button(row, text="Sil", command=self.delete_key).pack(side="left")
        ttk.Button(row, text="Plan Defteri'ni ac", command=lambda: webbrowser.open(PD_URL)).pack(side="left", padx=6)
        self.l_key = ttk.Label(c, text="", style="Muted.TLabel")
        self.l_key.pack(anchor="w", pady=(4, 0))

        c = self.card(canvas, "Robot ve goz/kulak ayarlari")
        c.pack(fill="both", expand=True, padx=4, pady=4)
        grid = ttk.Frame(c, style="Card.TFrame")
        grid.pack(fill="x", pady=(6, 0))
        self.entries = {}
        cfg = odi.load_config()
        ttk.Label(grid, text="Robot adresi (bos: agda ara)", style="Card.TLabel").grid(row=0, column=0, sticky="w")
        e = ttk.Entry(grid, width=18)
        e.insert(0, cfg.get("host", ""))
        e.grid(row=0, column=1, sticky="w", padx=6, pady=2)
        self.entries[("", "host")] = e
        r = 1
        for section in ("goz", "kulak"):
            cur = odi.settings(section)
            for k, v in odi.DEFAULTS[section].items():
                ttk.Label(grid, text=f"{section}.{k}", style="Card.TLabel").grid(row=r, column=0, sticky="w")
                e = ttk.Entry(grid, width=18)
                e.insert(0, str(cur[k]))
                e.grid(row=r, column=1, sticky="w", padx=6, pady=2)
                ttk.Label(grid, text=f"varsayilan: {v}", style="Muted.TLabel").grid(row=r, column=2, sticky="w")
                self.entries[(section, k)] = e
                r += 1
        ttk.Button(c, text="Kaydet (goz/kulak yeniden baslar)", style="Accent.TButton",
                   command=self.save_settings).pack(anchor="w", pady=(8, 0))
        self._update_key_label()

    # ----- arka plan isleri -----
    def _heartbeat(self):
        os.makedirs(odi.HOME, exist_ok=True)
        while True:
            with open(odi.HEARTBEAT, "w") as f:
                f.write(str(time.time()))
            time.sleep(5)

    def _poll_robot(self):
        while True:
            try:
                if not self.host:
                    self.host = odi.find_robot()
                if self.host:
                    self.robot = requests.get(f"http://{self.host}:7000/status", timeout=3).json()
                    self.robot["_ok"] = True
                    self._auto_checkin()
            except Exception:
                self.robot = {"_ok": False}
            time.sleep(3)

    def refresh_claude(self):
        p = self.claude["path"]
        if not p:
            self.claude.update(logged=False)
            return
        try:
            j = json.loads(run_quiet([p, "auth", "status"], timeout=30).stdout or "{}")
            self.claude.update(logged=j.get("loggedIn"), email=j.get("email") or "?",
                               plan=(j.get("subscriptionType") or j.get("authMethod") or "?"))
        except Exception:
            self.claude.update(logged=None)

    def refresh_usage(self):
        p = self.claude["path"]
        if not p:
            return
        self.usage_text = "Kullanim aliniyor..."
        out = run_quiet([p, "-p", "/usage", "--output-format", "text"], timeout=90).stdout or ""
        day = re.search(r"Last 24h\D*([\d,.]+)\s*requests\D*([\d,.]+)\s*sessions", out)
        week = re.search(r"Last 7d\D*([\d,.]+)\s*requests\D*([\d,.]+)\s*sessions", out)
        parts = []
        if day:
            parts.append(f"Son 24 saat: {day.group(1)} istek, {day.group(2)} oturum")
        if week:
            parts.append(f"Son 7 gun: {week.group(1)} istek, {week.group(2)} oturum")
        self.usage_text = (" | ".join(parts) or "Kullanim alinamadi.") + \
            "\nKalan limit yuzdesi yalnizca claude.ai > Ayarlar > Kullanim'da gorunur."

    def refresh_sessions(self):
        self.sessions = mcp_sessions()

    def kill_session(self):
        sel = self.tv_sess.selection()
        if not sel:
            return
        pid = int(self.tv_sess.item(sel[0])["values"][0])
        if messagebox.askyesno("Odi", f"{pid} numarali baglantiyi kapatayim mi?\n\nO Claude oturumu acik ise "
                                      "Odi araclari o oturumda yeniden baslatilana kadar calismaz."):
            kill_tree(pid)
            threading.Thread(target=self.refresh_sessions, daemon=True).start()

    def toggle_companion(self):
        if self.busy:
            return
        st = companion_state()
        on = st["goz"] or st["kulak"]
        self.busy = True
        self.b_cam.configure(text="Bekle...")

        def work():
            env = {**os.environ, "ODI_HEARTBEAT": odi.HEARTBEAT}
            try:
                subprocess.run([system_python(), RUN_PY, "durdur" if on else "baslat"], capture_output=True,
                               text=True, timeout=1800, env=env, creationflags=NO_WINDOW)
            finally:
                self.busy = False
        threading.Thread(target=work, daemon=True).start()

    # ----- Plan Defteri -----
    def api_key(self):
        try:
            return keyring.get_password(*KEYRING)
        except Exception:
            return None

    def pd(self, method, path, **kw):
        key = self.api_key()
        if not key:
            raise RuntimeError("Plan Defteri anahtari yok (Ayarlar sekmesi).")
        r = requests.request(method, PD_API + path, headers={"Authorization": f"Bearer {key}"}, timeout=10, **kw)
        if r.status_code == 401:
            raise RuntimeError("Anahtar gecersiz ya da suresi dolmus (401).")
        if r.status_code == 403:
            raise RuntimeError("Anahtarin 'topics' yetkisi yok (403).")
        r.raise_for_status()
        return r.json()

    def refresh_topics(self):
        try:
            self.topics = self.pd("GET", "/topics").get("items", [])
            self.streak_msg = f"{len(self.topics)} konu. Son guncelleme {time.strftime('%H:%M')}."
        except Exception as e:
            self.streak_msg = str(e)
        self.root.after(0, self._render_topics)

    def _render_topics(self):
        self.tv_topics.delete(*self.tv_topics.get_children())
        for tp in self.topics:
            today = "Yapildi" if tp["doneToday"] else ("Seri tehlikede!" if tp["atRisk"] else "-")
            self.tv_topics.insert("", "end", iid=str(tp["id"]), values=(
                tp["name"], tp["currentStreak"], tp["longestStreak"], tp["totalDays"], today))
        self.l_streak.configure(text=getattr(self, "streak_msg", ""))
        names = ["(kapali)"] + [tp["name"] for tp in self.topics]
        self.cb_auto.configure(values=names)
        chosen = odi.load_config().get("seri_konu")
        self.cb_auto.set(chosen if chosen in names else "(kapali)")

    def _auto_topic_changed(self, _e=None):
        v = self.cb_auto.get()
        odi.save_config(seri_konu=None if v == "(kapali)" else v)

    def checkin(self, topic, announce=True):
        tp = self.pd("PUT", f"/topics/{topic['id']}/check-ins/{date.today().isoformat()}", json={})
        cur = tp.get("topic", {}).get("currentStreak")
        if announce and self.host and cur:
            name = topic["name"]
            requests.get(f"http://{self.host}:7000/event/happy",
                         params={"text": f"{name} serisi {cur} gun!", "sec": 5}, timeout=5)
        return cur

    def checkin_selected(self):
        sel = self.tv_topics.selection()
        if not sel:
            messagebox.showinfo("Odi", "Once listeden bir konu sec.")
            return
        topic = next(t for t in self.topics if str(t["id"]) == sel[0])

        def work():
            try:
                self.checkin(topic)
            except Exception as e:
                self.streak_msg = f"Isaretlenemedi: {e}"
            self.refresh_topics()
        threading.Thread(target=work, daemon=True).start()

    def _auto_checkin(self):
        """Robotun defterinde bu uygulama acikken biten pomodoro varsa secili konuyu isaretle."""
        name = odi.load_config().get("seri_konu")
        if not name or not self.api_key():
            return
        try:
            hist = requests.get(f"http://{self.host}:7000/history", timeout=5).json()
        except Exception:
            return
        for ev in hist.get("events", []):
            if ev.get("kind") != "pomodoro_done" or ev.get("t", "") < self.started_at:
                continue
            key = (hist.get("day"), ev.get("t"))
            if key in self.checked_events:
                continue
            self.checked_events.add(key)
            topic = next((t for t in self.topics if t["name"] == name), None)
            if topic:
                try:
                    self.checkin(topic)
                    self.refresh_topics()
                except Exception as e:
                    self.streak_msg = f"Otomatik isaretleme olmadi: {e}"

    def show_topics_on_odi(self):
        if not self.host or not self.topics:
            return
        items = "\n".join(("+" if t["doneToday"] else "-") + f"{t['name']} {t['currentStreak']} gun"
                          for t in sorted(self.topics, key=lambda t: -t["currentStreak"]))
        threading.Thread(target=lambda: requests.get(f"http://{self.host}:7000/tasks", params={
            "items": items, "title": "Serilerim"}, timeout=10), daemon=True).start()

    def save_key(self):
        k = self.e_key.get().strip()
        if not k:
            return
        keyring.set_password(*KEYRING, k)
        self.e_key.delete(0, "end")
        self._update_key_label()
        threading.Thread(target=self.refresh_topics, daemon=True).start()

    def delete_key(self):
        try:
            keyring.delete_password(*KEYRING)
        except Exception:
            pass
        self._update_key_label()

    def _update_key_label(self):
        self.l_key.configure(text="Anahtar kayitli." if self.api_key() else "Anahtar yok.")

    def save_settings(self):
        new = {"goz": {}, "kulak": {}}
        host = None
        for (section, k), e in self.entries.items():
            v = e.get().strip()
            if not section:
                host = v
                continue
            d = odi.DEFAULTS[section][k]
            try:
                new[section][k] = (v.lower() in ("1", "true", "evet")) if isinstance(d, bool) else type(d)(v)
            except ValueError:
                messagebox.showerror("Odi", f"{section}.{k} icin gecersiz deger: {v}")
                return
        odi.save_config(goz=new["goz"], kulak=new["kulak"], host=host or None)
        self.host = host or None
        if any(companion_state().values()):
            def restart():
                env = {**os.environ, "ODI_HEARTBEAT": odi.HEARTBEAT}
                for cmd in ("durdur", "baslat"):
                    subprocess.run([system_python(), RUN_PY, cmd], capture_output=True, timeout=1800, env=env,
                                   creationflags=NO_WINDOW)
            threading.Thread(target=restart, daemon=True).start()
        messagebox.showinfo("Odi", "Kaydedildi.")

    # ----- ekrani yenile -----
    def _tick(self):
        r = self.robot
        if r.get("_ok"):
            p = r.get("pomodoro", {})
            phase = {"idle": "Bekliyor", "work": "Calisma", "short_break": "Kisa mola",
                     "long_break": "Uzun mola"}.get(p.get("phase"), p.get("phase"))
            run = "" if p.get("phase") == "idle" else (" (calisiyor)" if p.get("running") else " (durdu)")
            self.l_robot.configure(text=f"{phase}{run}  {p.get('remaining_text', '')}")
            s = r.get("sensors", {})
            task = r.get("task") or {}
            fmt = lambda v, n=1: "-" if v is None else f"{v:.{n}f}"
            self.l_robot2.configure(text=(
                f"Adres: {self.host}    Bugün: {p.get('done', 0)} pomodoro\n"
                f"Sıcaklık {fmt(s.get('temp'))} °C, nem %{fmt(s.get('hum'), 0)}, eCO2 {s.get('eco2')} ppm, "
                f"ışık {s.get('light')}\n"
                f"Yüz: {r.get('mood')}   Masada: {'evet' if r.get('present') else 'hayır'}   "
                f"Uyku: {'evet' if r.get('asleep') else 'hayır'}"
                + (f"\nGörev: {task.get('name')} {task.get('target')}" if task else "")))
        else:
            self.l_robot.configure(text="Odi'ye ulasilamiyor")
            self.l_robot2.configure(text="Odi acik mi, ayni Wi-Fi'da mi? Adres Ayarlar'dan verilebilir.")

        st = companion_state()
        on = st["goz"] or st["kulak"]
        self.l_cam.configure(text="AÇIK" if on else "Kapalı", foreground=C_BAD if on else C_MUTED)
        self.l_cam2.configure(text=(f"Kamera (göz): {'açık' if st['goz'] else 'kapalı'}    Mikrofon (kulak): "
                                    f"{'açık' if st['kulak'] else 'kapalı'}\n"
                                    "Yalnızca bu düğmeyle açılır. Uygulama kapanınca ya da bilgisayar "
                                    "uykudan dönünce kendiliğinden kapanır."))
        if not self.busy:
            self.b_cam.configure(text="Goz ve kulagi kapat" if on else "Goz ve kulagi ac")

        c = self.claude
        login = {True: "giriş yapıldı", False: "giriş yok (terminalde 'claude' çalıştır)", None: "bilinmiyor"}[c["logged"]]
        prog = c["path"] or "bulunamadı"
        if len(prog) > 48:
            prog = "..." + prog[-45:]
        self.l_claude.configure(text=(
            f"Hesap: {c['email']}  ({c['plan']})\n"
            f"Durum: {login}\n"
            f"Odi'nin sesli soruları: bu hesap, {EAR_MODEL}\n"
            f"Skill'ler: Claude uygulamasında hangi hesap ve model seçiliyse o\n"
            f"Program: {prog}"))
        self.l_usage.configure(text=self.usage_text)

        cur = {str(s["ProcessId"]) for s in self.sessions}
        shown = set(self.tv_sess.get_children())
        if cur != shown:
            self.tv_sess.delete(*self.tv_sess.get_children())
            for s in self.sessions:
                self.tv_sess.insert("", "end", iid=str(s["ProcessId"]), values=(s["ProcessId"], s["Start"]))

        if int(time.time()) % 5 == 0:
            self._refresh_events()
        self.root.after(1000, self._tick)

    def _refresh_events(self):
        def work():
            lines = []
            if self.host:
                try:
                    h = requests.get(f"http://{self.host}:7000/history", timeout=4).json()
                    for e in h.get("events", [])[-60:]:
                        extra = {k: v for k, v in e.items() if k not in ("t", "kind")}
                        lines.append(f"{e['t']}  {e['kind']:<14} {json.dumps(extra, ensure_ascii=False) if extra else ''}")
                except Exception:
                    lines = ["(robotun defteri okunamadi)"]
            logs = []
            for name in ("goz", "kulak"):
                try:
                    with open(os.path.join(LOGS, f"{name}.log"), encoding="utf-8", errors="replace") as f:
                        keep = [l.rstrip() for l in f if l.strip() and not l.startswith(("W0000", "I0000", "INFO:", "WARNING:"))]
                    logs.append(f"== {name} ==")
                    logs += keep[-15:]
                except FileNotFoundError:
                    logs.append(f"== {name}: kayit yok ==")
            self.root.after(0, lambda: self._set_text(self.tx_hist, "\n".join(reversed(lines)) or "(bugun olay yok)"))
            self.root.after(0, lambda: self._set_text(self.tx_logs, "\n".join(logs)))
        threading.Thread(target=work, daemon=True).start()

    @staticmethod
    def _set_text(w, text):
        w.configure(state="normal")
        w.delete("1.0", "end")
        w.insert("end", text)
        w.configure(state="disabled")

    # ----- tepsi -----
    def _tray(self):
        menu = pystray.Menu(
            pystray.MenuItem("Goster", lambda: self.root.after(0, self.show), default=True),
            pystray.MenuItem("Goz/kulak ac-kapat", lambda: self.root.after(0, self.toggle_companion)),
            pystray.MenuItem("Cikis", lambda: self.root.after(0, self.quit)))
        self.tray = pystray.Icon("odi", self._icon_img, "Odi", menu)
        self.tray.run_detached()

    def hide(self):
        self.root.withdraw()
        try:
            self.tray.notify("Odi tepside calismaya devam ediyor. Kapatmak icin ikona sag tikla > Cikis.", "Odi")
        except Exception:
            pass

    def show(self):
        self.root.deiconify()
        self.root.lift()
        self.root.focus_force()

    def quit(self):
        if any(companion_state().values()):
            subprocess.run([system_python(), RUN_PY, "durdur"], capture_output=True, timeout=60,
                           creationflags=NO_WINDOW)
        try:
            os.remove(odi.HEARTBEAT)
        except OSError:
            pass
        self.tray.stop()
        self.root.destroy()

    def run(self):
        self.root.mainloop()


def main():
    # tek kopya: ikinci kez acilirsa calisani one getirmek yerine kibarca cik
    lock = socket.socket()
    try:
        lock.bind(("127.0.0.1", 47011))
    except OSError:
        ctypes.windll.user32.MessageBoxW(0, "Odi zaten acik (saatin yanindaki ikon).", "Odi", 0x40)
        return
    if not FROZEN:
        odi.save_config(plugin_root=ROOT)  # paketlenmis Odi.exe eklentiyi buradan bulur
    OdiApp().run()


if __name__ == "__main__":
    main()
