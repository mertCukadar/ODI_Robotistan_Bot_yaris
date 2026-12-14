#!/usr/bin/env python3
"""Odi Wi-Fi yardimcisi (kartin kendisinde, root olarak calisir).

Odi'nin Python kodu Docker icinde calistigi icin Wi-Fi'yi degistiremez.
Bu kucuk servis NetworkManager'i (nmcli) onun yerine kullanir.

Sadece kartin icinden (localhost ve Docker aglari) gelen istekleri kabul eder.
Sifreler hicbir yere yazilmaz.

  GET  /wifi/scan     -> {"active": "...", "ip": "...", "networks": [...]}
  GET  /wifi/info     -> {"active": "...", "ip": "..."}  (taramasiz)
  POST /wifi/connect  {"ssid": "...", "password": "..."} -> {"ok": bool, "message": "...", "ip": "..."}
"""
import ipaddress
import json
import subprocess
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = 7001


def docker_networks():
    """Izinli istemciler: localhost + kartin kendi Docker koprulerinin alt aglari (docker0, br-*)."""
    nets = [ipaddress.ip_network("127.0.0.0/8")]
    try:
        out = subprocess.run(["ip", "-o", "-4", "addr", "show"], capture_output=True, text=True).stdout
        for line in out.splitlines():
            parts = line.split()
            if len(parts) > 3 and (parts[1].startswith("docker") or parts[1].startswith("br-")):
                nets.append(ipaddress.ip_network(parts[3], strict=False))
    except Exception:
        pass
    return nets


def nmcli(*args, timeout=40, stdin=None):
    try:
        r = subprocess.run(["nmcli", *args], capture_output=True, text=True, timeout=timeout, input=stdin)
        return r.returncode, r.stdout.strip(), r.stderr.strip()
    except subprocess.TimeoutExpired:
        return 124, "", "timeout"


def split_terse(line):
    """nmcli -t ciktisi ':' ile ayrilir, alan icindeki ':' '\\:' olur."""
    out, cur, esc = [], "", False
    for ch in line:
        if esc:
            cur += ch
            esc = False
        elif ch == "\\":
            esc = True
        elif ch == ":":
            out.append(cur)
            cur = ""
        else:
            cur += ch
    out.append(cur)
    return out


def active_wifi():
    _, out, _ = nmcli("-t", "-f", "NAME,TYPE,DEVICE", "con", "show", "--active")
    for line in out.splitlines():
        f = split_terse(line)
        if len(f) >= 3 and f[1] == "802-11-wireless":
            return f[0]
    return ""


def wifi_ip():
    _, out, _ = nmcli("-t", "-f", "IP4.ADDRESS", "dev", "show", "wlan0")
    for line in out.splitlines():
        if ":" in line:
            return line.split(":", 1)[1].split("/")[0]
    return ""


def saved_wifi():
    _, out, _ = nmcli("-t", "-f", "NAME,TYPE", "con", "show")
    return {split_terse(l)[0] for l in out.splitlines() if l.endswith(":802-11-wireless")}


def scan():
    nmcli("dev", "wifi", "rescan", timeout=15)
    time.sleep(2)
    _, out, _ = nmcli("-t", "-f", "IN-USE,SSID,SIGNAL,SECURITY", "dev", "wifi", "list")
    saved = saved_wifi()
    best = {}
    for line in out.splitlines():
        f = split_terse(line)
        if len(f) < 4 or not f[1]:
            continue
        ssid, sig = f[1], int(f[2] or 0)
        net = {"ssid": ssid, "signal": sig, "secure": bool(f[3] and f[3] != "--"),
               "active": f[0] == "*", "saved": ssid in saved}
        if ssid not in best or sig > best[ssid]["signal"]:
            best[ssid] = net
    nets = sorted(best.values(), key=lambda n: (not n["active"], -n["signal"]))
    return {"active": active_wifi(), "ip": wifi_ip(), "networks": nets}


def connect(ssid, password):
    previous = active_wifi()
    saved = ssid in saved_wifi()
    if saved and not password:
        code, out, err = nmcli("con", "up", "id", ssid)
    else:
        if saved:  # sifre degistiyse eski profili sil
            nmcli("con", "delete", "id", ssid)
        # sifre komut satirinda gorunmesin: --ask ile stdin'den ver; nmcli en fazla 30 sn beklesin
        if password:
            code, out, err = nmcli("--ask", "--wait", "30", "dev", "wifi", "connect", ssid,
                                   timeout=45, stdin=password + "\n")
        else:
            code, out, err = nmcli("--wait", "30", "dev", "wifi", "connect", ssid, timeout=45)
    if code == 0:
        time.sleep(2)
        return {"ok": True, "message": "Baglandi", "ip": wifi_ip(), "ssid": ssid}

    # basarisiz: yarim kalan profili sil, eski aga geri don
    if not saved:
        nmcli("con", "delete", "id", ssid)
    if previous and previous != ssid:
        nmcli("con", "up", "id", previous)
    msg = "Sifre yanlis olabilir" if "secrets" in err.lower() or "password" in err.lower() else "Baglanamadi"
    return {"ok": False, "message": msg, "ip": wifi_ip(), "ssid": previous}


class Handler(BaseHTTPRequestHandler):
    def _allowed(self):
        ip = ipaddress.ip_address(self.client_address[0])
        return any(ip in n for n in docker_networks())  # her istekte (Docker aglari degisebilir)

    def _send(self, code, data):
        body = json.dumps(data).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if not self._allowed():
            return self._send(403, {"error": "forbidden"})
        if self.path == "/wifi/scan":
            return self._send(200, scan())
        if self.path == "/wifi/info":  # taramadan, hizli
            return self._send(200, {"active": active_wifi(), "ip": wifi_ip()})
        self._send(404, {"error": "not found"})

    def do_POST(self):
        if not self._allowed():
            return self._send(403, {"error": "forbidden"})
        if self.path != "/wifi/connect":
            return self._send(404, {"error": "not found"})
        n = int(self.headers.get("Content-Length", 0))
        data = json.loads(self.rfile.read(n) or b"{}")
        ssid = str(data.get("ssid", ""))[:64]
        if not ssid:
            return self._send(400, {"ok": False, "message": "SSID yok"})
        self._send(200, connect(ssid, str(data.get("password", ""))[:128]))

    def log_message(self, fmt, *args):  # istek govdesi (sifre) loglanmasin
        print(f"{self.client_address[0]} {self.command} {self.path}", flush=True)


if __name__ == "__main__":
    print(f"odi-net {PORT} portunda", flush=True)
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
