// Odi Wi-Fi ayar ekranlari: ag listesi + dokunmatik klavye.
// sketch.ino icinde cizim yardimcilarindan SONRA include edilir (tft, Bridge,
// showEvent, printCentered, drawButton, inBtn, C_* renkleri orada tanimli).
//
// Akis: HOME'daki Wi-Fi dugmesi -> wifiOpen() -> Python'a "wifi_scan"
//       Python -> wifi_info(aktif_ag, ip) + wifi_list("ssid\tsinyal\tbayrak\n...")
//       Aga dokun -> (gerekirse klavye) -> Python'a "wifi_connect"(ssid, sifre)
//       Python -> wifi_result(ok, mesaj)
#pragma once

enum Settings { S_NONE, S_WIFI, S_KEYB, S_STATS, S_TASKS, S_REPORT };
Settings settings = S_NONE;

struct Net { String ssid; int signal; bool secure, active, saved; };
const int MAX_NETS = 4;
Net nets[MAX_NETS];
int netCount = 0;
bool netScanning = false;
String curSsid, curIp;
bool wifiDirty = true;
unsigned long settingsSeen = 0;  // 2 dk dokunulmazsa ayarlardan cik

String kbSsid, kbText;
int kbLayer = 0;  // 0 kucuk, 1 buyuk, 2 sembol
bool kbDirty = true, kbTextDirty = true;

const Btn BTN_WIFI    = {272, 190, 42, 42};   // HOME
const Btn BTN_W_BACK  = {8, 196, 148, 40};    // WIFI
const Btn BTN_W_SCAN  = {164, 196, 148, 40};

// ekranda ASCII disi harfleri ? yap (SSID'nin kendisi degismez)
String asciiOnly(const String &s, unsigned int maxLen) {
  String o;
  for (unsigned int i = 0; i < s.length() && o.length() < maxLen; i++) {
    char c = s[i];
    o += (c >= 32 && c < 127) ? c : '?';
  }
  return o;
}

void wifiScan() {
  netScanning = true;
  netCount = 0;
  wifiDirty = true;
  notifyGap(); Bridge.notify("wifi_scan");
}

void wifiOpen() {
  settings = S_WIFI;
  settingsSeen = millis();
  wifiScan();
}

void wifiClose() {
  settings = S_NONE;
  kbText = "";
}

// ---------- Python'dan gelenler ----------
void wifiInfoCmd(String ssid, String ip) {
  curSsid = ssid;
  curIp = ip;
  wifiDirty = true;
}

void wifiListCmd(String packed) {
  netCount = 0;
  int start = 0;
  while (start < (int)packed.length() && netCount < MAX_NETS) {
    int end = packed.indexOf('\n', start);
    if (end < 0) end = packed.length();
    String line = packed.substring(start, end);
    start = end + 1;
    int t1 = line.indexOf('\t'), t2 = line.indexOf('\t', t1 + 1);
    if (t1 < 1 || t2 < 0) continue;
    Net &n = nets[netCount++];
    n.ssid = line.substring(0, t1);
    n.signal = line.substring(t1 + 1, t2).toInt();
    String f = line.substring(t2 + 1);
    n.secure = f.indexOf('s') >= 0;
    n.active = f.indexOf('a') >= 0;
    n.saved = f.indexOf('k') >= 0;
  }
  netScanning = false;
  wifiDirty = true;
}

void wifiResultCmd(bool ok, String msg) {
  if (ok) {
    showEvent(E_HAPPY, msg, 6000);
    wifiClose();
  } else {
    showEvent(E_SAD, msg, 4000);
    settings = S_WIFI;
    wifiScan();
  }
}

void wifiConnect(const String &ssid, const String &password) {
  notifyGap(); Bridge.notify("wifi_connect", ssid, password);
  kbText = "";  // sifreyi bellekte tutma
  showEvent(E_FOCUS, "Baglaniyor...", 45000);
  settings = S_WIFI;
}

// ---------- Wi-Fi listesi ekrani ----------
void drawSignal(int x, int y, int sig, uint16_t c) {
  for (int i = 0; i < 4; i++) {
    int h = 4 + i * 4;
    if (sig > i * 25) tft.fillRect(x + i * 6, y + 16 - h, 4, h, c);
    else tft.drawRect(x + i * 6, y + 16 - h, 4, h, c);
  }
}

void drawLock(int x, int y, uint16_t c) {
  tft.drawCircle(x + 5, y + 6, 4, c);
  tft.fillRect(x, y + 6, 11, 9, c);
}

void drawWifiScreen() {
  tft.fillScreen(C_BG);
  tft.fillRect(0, 0, 320, 30, C_IDLE);
  tft.setTextColor(ILI9341_BLACK);
  tft.setTextSize(2);
  tft.setCursor(8, 8);
  tft.print("Wi-Fi");
  tft.setTextSize(1);
  tft.setCursor(90, 6);
  tft.print(curSsid.length() ? asciiOnly(curSsid, 36) : String("bagli degil"));
  tft.setCursor(90, 18);
  tft.print(curIp.length() ? "IP " + curIp : String(""));

  tft.setTextColor(C_TEXT);
  if (netScanning) {
    printCentered("Taraniyor...", 160, 110, 2);
  } else if (netCount == 0) {
    printCentered("Ag bulunamadi", 160, 110, 2);
  }
  for (int i = 0; i < netCount; i++) {
    int y = 38 + i * 38;
    Net &n = nets[i];
    tft.fillRoundRect(8, y, 304, 34, 6, n.active ? C_BREAK : C_BTN);
    tft.setTextColor(C_TEXT);
    tft.setTextSize(2);
    tft.setCursor(16, y + 10);
    tft.print(asciiOnly(n.ssid, 16));
    if (n.secure) drawLock(244, y + 9, n.saved ? ILI9341_GREEN : C_TEXT);
    drawSignal(266, y + 8, n.signal, C_TEXT);
  }
  drawButton(BTN_W_BACK, "GERI", C_BTN);
  drawButton(BTN_W_SCAN, "YENILE", C_BTN);
}

// ---------- klavye ----------
const char *KB_ROWS[3][4] = {
  {"1234567890", "qwertyuiop", "asdfghjkl", "zxcvbnm"},
  {"1234567890", "QWERTYUIOP", "ASDFGHJKL", "ZXCVBNM"},
  {"!@#$%^&*()", "-_=+[]{};:", "'\",.<>/?\\", "|`~"},
};
const int KB_Y = 64, KB_H = 30, KB_W = 32;
// alt satir: GERI | !#1 | Aa | bosluk | Sil | OK
const Btn KB_BACK  = {0, 190, 56, 46};
const Btn KB_SYM   = {58, 190, 56, 46};
const Btn KB_SHIFT = {116, 190, 56, 46};
const Btn KB_SPACE = {174, 190, 54, 46};
const Btn KB_DEL   = {230, 190, 42, 46};
const Btn KB_OK    = {274, 190, 46, 46};

int rowOffset(int len) { return (320 - len * KB_W) / 2; }

void drawKbText() {
  tft.fillRect(6, 30, 308, 28, C_BG);
  tft.drawRect(6, 30, 308, 28, C_PAUSED);
  tft.setTextColor(C_TEXT);
  tft.setTextSize(2);
  tft.setCursor(12, 37);
  String shown = kbText.length() > 23 ? kbText.substring(kbText.length() - 23) : kbText;
  tft.print(shown + "_");
}

void drawKeyboard() {
  tft.fillScreen(C_BG);
  tft.fillRect(0, 0, 320, 26, C_IDLE);
  tft.setTextColor(ILI9341_BLACK);
  tft.setTextSize(2);
  tft.setCursor(6, 5);
  tft.print("Sifre: " + asciiOnly(kbSsid, 18));
  drawKbText();
  for (int r = 0; r < 4; r++) {
    const char *row = KB_ROWS[kbLayer][r];
    int len = strlen(row), x0 = rowOffset(len), y = KB_Y + r * (KB_H + 2);
    for (int i = 0; i < len; i++) {
      tft.fillRoundRect(x0 + i * KB_W + 1, y, KB_W - 2, KB_H, 4, C_BTN);
      tft.setTextColor(C_TEXT);
      tft.setTextSize(2);
      tft.setCursor(x0 + i * KB_W + 10, y + 8);
      tft.print(row[i]);
    }
  }
  drawButton(KB_BACK, "GERI", C_PAUSED);
  drawButton(KB_SYM, kbLayer == 2 ? "abc" : "!#1", C_BTN);
  drawButton(KB_SHIFT, kbLayer == 1 ? "aa" : "Aa", kbLayer == 1 ? C_IDLE : C_BTN);
  drawButton(KB_SPACE, "___", C_BTN);
  drawButton(KB_DEL, "<", C_BTN);
  drawButton(KB_OK, "OK", C_BREAK);
}

void kbOpen(const String &ssid) {
  kbSsid = ssid;
  kbText = "";
  kbLayer = 0;
  settings = S_KEYB;
  kbDirty = true;
}

void kbTap(int x, int y) {
  if (y >= KB_Y && y < KB_Y + 4 * (KB_H + 2)) {
    int r = (y - KB_Y) / (KB_H + 2);
    const char *row = KB_ROWS[kbLayer][r];
    int len = strlen(row), x0 = rowOffset(len);
    int i = (x - x0) / KB_W;
    if (x >= x0 && i < len && kbText.length() < 63) {
      kbText += row[i];
      if (kbLayer == 1) { kbLayer = 0; kbDirty = true; }  // tek harflik buyuk harf
      kbTextDirty = true;
    }
    return;
  }
  if (inBtn(KB_BACK, x, y)) { kbText = ""; settings = S_WIFI; wifiDirty = true; }
  else if (inBtn(KB_SYM, x, y)) { kbLayer = kbLayer == 2 ? 0 : 2; kbDirty = true; }
  else if (inBtn(KB_SHIFT, x, y)) { kbLayer = kbLayer == 1 ? 0 : 1; kbDirty = true; }
  else if (inBtn(KB_SPACE, x, y)) { if (kbText.length() < 63) { kbText += ' '; kbTextDirty = true; } }
  else if (inBtn(KB_DEL, x, y)) { if (kbText.length()) { kbText.remove(kbText.length() - 1); kbTextDirty = true; } }
  else if (inBtn(KB_OK, x, y)) { if (kbText.length() >= 8) wifiConnect(kbSsid, kbText); else showEvent(E_SAD, "Sifre en az 8 karakter", 2000); }
}

void wifiTap(int x, int y) {
  if (inBtn(BTN_W_BACK, x, y)) { wifiClose(); return; }
  if (inBtn(BTN_W_SCAN, x, y)) { wifiScan(); return; }
  for (int i = 0; i < netCount; i++) {
    int ry = 38 + i * 38;
    if (y >= ry && y < ry + 34) {
      Net &n = nets[i];
      if (n.active) showEvent(E_HAPPY, "Zaten bagliyim!", 2000);
      else if (n.saved || !n.secure) wifiConnect(n.ssid, "");
      else kbOpen(n.ssid);
      return;
    }
  }
}

void drawWifiButton() {
  const Btn &b = BTN_WIFI;
  tft.fillRoundRect(b.x, b.y, b.w, b.h, 8, C_BTN);
  int cx = b.x + b.w / 2, cy = b.y + b.h - 10;
  for (int r = 18; r >= 6; r -= 6) {  // uc yay: daireyi ciz, alt yarisini ve yanlari ort
    tft.drawCircle(cx, cy, r, C_TEXT);
    tft.drawCircle(cx, cy, r - 1, C_TEXT);
  }
  tft.fillRect(b.x, cy + 1, b.w, b.y + b.h - cy - 1, C_BTN);
  tft.fillTriangle(b.x, cy, b.x, b.y, cx - 3, cy, C_BTN);
  tft.fillTriangle(b.x + b.w - 1, cy, b.x + b.w - 1, b.y, cx + 3, cy, C_BTN);
  tft.fillRoundRect(b.x, b.y, b.w, 3, 2, C_BTN);
  tft.fillCircle(cx, cy, 3, C_TEXT);
}
