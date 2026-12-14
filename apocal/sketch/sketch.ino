// Apocal - pomodoro masaustu robotu (MCU tarafi)
// Ekran: ILI9341 SPI + XPT2046 dokunmatik, DHT22, CCS811 (I2C), TEMT6000 (analog)
//
// Baglanti:
//   TFT CS=D10 DC=D9 RST=D8 MOSI=D11 SCK=D13 LED=D5 (MISO bagli degil)
//   Dokunmatik T_CS=D4 T_IRQ=D2 T_DIN=D11 T_DO=D12 T_CLK=D13
//   DHT22 DATA=D3, TEMT6000 OUT=A0, CCS811 SDA/SCL (WAK=GND, adres 0x5A)
//
// Ekranlar:
//   HOME  : bosta, tam ekran maskot yuzu + BASLA
//   TIMER : calisma/mola, solda kucuk yuz, sagda sayac, altta dugmeler
//   EVENT : birkac saniyelik tam ekran duygu ani (sevinc, kizginlik...)
//
// Python'dan cagrilabilenler (Bridge):
//   pomodoro("start"|"pause"|"toggle"|"skip"|"reset")
//   pomodoro_config(calisma_dk, kisa_mola_dk, uzun_mola_dk)
//   say("mesaj")                 -> 6 sn mesaj
//   face("happy"|"angry"|..., sn) -> yuz ifadesini sn boyunca degistir
//   event("happy"|..., "yazi", sn) -> tam ekran duygu ani
//   set_light_threshold(n)       -> "perdeyi ac" esigi
//   wifi_info / wifi_list / wifi_result -> Wi-Fi ayar ekrani (wifi_ui.h)
//   ui("wifi"|"home")            -> ekrani uzaktan ac/kapat
// Python'a gidenler: state, sensors, alert, phase_done, gave_up, mood, touch,
//   wifi_scan, wifi_connect

#include <new>
#include <SPI.h>
#include <Wire.h>
#include <Adafruit_GFX.h>
#include <Adafruit_ILI9341.h>
#include <XPT2046_Touchscreen.h>
#include <DHT.h>
#include <Adafruit_CCS811.h>
#include <Arduino_RouterBridge.h>
#include "face.h"
#include "fasttft.h"

#define TFT_CS    10
#define TFT_DC    9
#define TFT_RST   8
#define TFT_LED   5
#define TOUCH_CS  4
#define TOUCH_IRQ 2
#define DHT_PIN   3
#define LIGHT_PIN A0

// 1 iken acilista 4 hedefli kalibrasyon yapilir, ham degerler Python'a yollanir
#define CALIBRATE 0

// ---------- renkler ----------
#define C_BG      ILI9341_BLACK
#define C_WORK    0xFA28   // domates kirmizisi
#define C_BREAK   0x2E89   // yesil
#define C_IDLE    0xFD20   // turuncu
#define C_PAUSED  0x8410   // gri
#define C_BTN     0x2945   // koyu gri
#define C_TEXT    ILI9341_WHITE

struct Btn { int x, y, w, h; };  // otomatik prototiplerden once tanimli olmali
enum UiMode { UI_NONE, UI_HOME, UI_TIMER, UI_EVENT, UI_WIFI, UI_KEYB, UI_STATS, UI_TASKS, UI_REPORT, UI_MSG };

FastTFT tft(TFT_CS, TFT_DC, TFT_RST);  // pikselleri blok halinde yollar (fasttft.h)
Face face(&tft);
// Yuz once bu ekran disi tuvallere cizilir, sonra tek seferde ekrana basilir (titreme yok).
GFXcanvas16 *canvasBig = nullptr;    // tam ekran yuz (HOME / EVENT): 280x164
GFXcanvas16 *canvasSmall = nullptr;  // sayac ekranindaki kucuk yuz: 140x82
GFXcanvas16 *canvas = nullptr;       // su an kullanilan (yoksa dogrudan ekrana cizilir)
int canvasX = 0, canvasY = 0;        // tuvalin ekrandaki sol ust kosesi
#define TFT_SPI_HZ 24000000          // ekran SPI hizi (goruntu bozulursa 10000000 yap)
// IRQ'yu kutuphaneye vermiyoruz: bu modulde bosta z ~4100 geliyor ve kutuphane
// bunu dokunma saniyor. Dokunmayi T_IRQ pini (LOW) + z esigi ile kendimiz algiliyoruz.
XPT2046_Touchscreen ts(TOUCH_CS);
const int TOUCH_Z_MIN = 5000;  // bosta ~4100, basinca ~7000
DHT dht(DHT_PIN, DHT22);
Adafruit_CCS811 ccs;

// Ekran x = AX*rawX + BX*rawY + CX, y = AY*rawX + BY*rawY + CY
// 2026-11-21 kalibrasyonu (4 nokta, en fazla ~4 px hata). X ekseni ters.
float AX = -0.0888220, BX = 0.0035884, CX = 340.44;
float AY = -0.0010070, BY = 0.0683214, CY = -20.78;

// ---------- pomodoro durumu ----------
enum Phase { IDLE, WORK, SHORT_BREAK, LONG_BREAK };
Phase phase = IDLE;
bool running = false;
unsigned long workMs = 25UL * 60000, shortMs = 5UL * 60000, longMs = 15UL * 60000;
unsigned long phaseMs = 25UL * 60000;  // bu fazin toplam suresi
unsigned long remainingMs = 25UL * 60000;
unsigned long lastTick = 0;
unsigned long pausedSince = 0;  // calisma duraklatildiysa ne zamandan beri
int doneWork = 0;               // tamamlanan calisma seansi

// ---------- sensor / uyari durumu ----------
bool ccsOk = false;
float lastT = NAN, lastH = NAN;
uint16_t lastCo2 = 0, lastTvoc = 0;
int lastLight = 0;
int lightLow = 15;            // bu degerin altinda "karanlik"
unsigned long darkSince = 0;  // ne zamandir karanlik
const int CO2_HIGH = 1000;
enum Alert { A_NONE, A_LIGHT, A_CO2 };
Alert alert = A_NONE;
unsigned long lastRead = 0;

// ---------- mesaj, duygu ani, ifade ----------
String toastText;
unsigned long toastUntil = 0;
String eventText;
Expr eventExpr = E_HAPPY;
unsigned long eventUntil = 0;
bool eventDirty = false;
Expr overrideExpr = E_NEUTRAL;
unsigned long overrideUntil = 0;

// ---------- uyku, saat, gorev, parlaklik ----------
const unsigned long SLEEP_AFTER = 5UL * 60000;  // ana ekranda bu kadar dokunulmazsa uyur
bool asleep = false;
unsigned long lastActivity = 0;
int clockH = -1, clockM = -1;                    // Python her 30 sn'de gonderir
String taskName;                                 // sayac ekranindaki gorev etiketi
int taskTarget = 0, taskBase = 0;
bool taskDirty = true, taskDoneShown = false;
int blTarget = 255, blCur = 0;                   // ekran isigi: hedef ve su anki (yavasca yaklasir)

// ---------- Python'a bildirimler ----------
// Art arda gonderilen bildirimlerin ikincisi bazen kayboluyordu (olculdu: ~%25).
// Her bildirimden once en az 30 ms ara birak.
unsigned long lastNotifyAt = 0;
void notifyGap() {
  unsigned long d = millis() - lastNotifyAt;
  if (d < 30) delay(30 - d);
  lastNotifyAt = millis();
}

// ---------- ekran durumu ----------
UiMode ui = UI_NONE;
Expr shownExpr = E_COUNT;
bool faceDirty = true;         // yuz animasyonsuz bastan cizilsin (yerlesim degisti)
bool forceRedraw = true;       // ekran yeni temizlendi: degismese de ciz
Expr drawnExpr = E_COUNT;      // su an cizili ifade
int curOpen = 100, curLook = 0, targetLook = 0;
int transPhase = 0;            // ifade gecisi adimi (0 yok)
int blinkStep = -1;            // goz kirpma adimi (-1 yok)
const int BLINK_SEQ[4] = {55, 12, 55, 100};
unsigned long lastAnim = 0;
bool dirtyHeader = true, dirtyButtons = true, dirtyStatus = true;
long lastShownSec = -1;
int lastBarW = -1;
bool stateChanged = true;
unsigned long nextBlink = 3000, nextLook = 5000;

// ---------- dugmeler ----------
const Btn BTN_START = {8, 188, 140, 46};    // HOME
const Btn BTN_MAIN  = {8, 152, 100, 44};    // TIMER
const Btn BTN_SKIP  = {110, 152, 100, 44};
const Btn BTN_RESET = {212, 152, 100, 44};

void startPhase(Phase p, bool run);

const char *phaseName(Phase p) {
  switch (p) {
    case WORK: return "work";
    case SHORT_BREAK: return "short_break";
    case LONG_BREAK: return "long_break";
    default: return "idle";
  }
}

uint16_t phaseColor() {
  if (phase != IDLE && !running) return C_PAUSED;
  switch (phase) {
    case WORK: return C_WORK;
    case SHORT_BREAK:
    case LONG_BREAK: return C_BREAK;
    default: return C_IDLE;
  }
}

void markAllDirty() {
  dirtyHeader = dirtyButtons = dirtyStatus = true;
  lastShownSec = -1;
  lastBarW = -1;
  stateChanged = true;
}

int exprFromName(String n) {
  n.toLowerCase();
  for (int i = 0; i < E_COUNT; i++) if (n == EXPR_NAMES[i]) return i;
  return -1;
}

#include "sound.h"

// ---------- duygular ----------
void showEvent(Expr e, const String &text, unsigned long ms) {
  playSound(exprSound(e));  // her duygu aninin kisa bir sesi var
  eventExpr = e;
  eventText = text;
  eventUntil = millis() + ms;
  eventDirty = true;  // yuz degisimi animasyonla olur
  dirtyStatus = true;
}

void setOverride(Expr e, unsigned long ms) {
  overrideExpr = e;
  overrideUntil = millis() + ms;
}

// ---------- uyku / uyanis ----------
void wakeUp(bool greet) {
  lastActivity = millis();
  if (!asleep) return;
  asleep = false;
  if (greet) showEvent(E_SURPRISE, "Uyandim!", 1500);
  notifyGap(); Bridge.notify("sleep", false);
}

void markActivity() { wakeUp(true); }  // dokunma, komut, kamera: uyandirir

void goSleep() {
  if (asleep || running) return;  // bosta ya da sayac duraklatilmisken uyuyabilir
  asleep = true;
  showEvent(E_SLEEPY, "Haaaa... uykum geldi", 2500);
  notifyGap(); Bridge.notify("sleep", true);
}

bool isNight() { return clockH >= 23 || (clockH >= 0 && clockH < 6); }

int taskDone() { return max(0, doneWork - taskBase); }

// O anki duruma gore yuz ifadesi
Expr currentExpr() {
  unsigned long now = millis();
  if (now < eventUntil) return eventExpr;
  if (now < overrideUntil) return overrideExpr;
  if (asleep) return E_SLEEPY;
  if (alert == A_CO2) return E_SAD;
  if (phase == WORK) {
    if (running) return E_FOCUS;
    return (pausedSince && now - pausedSince > 60000) ? E_ANGRY : E_NEUTRAL;
  }
  if (phase == SHORT_BREAK || phase == LONG_BREAK) return running ? E_RELAX : E_NEUTRAL;
  if (alert == A_LIGHT) return E_SLEEPY;
  return E_NEUTRAL;
}

bool gaveUp() {  // calismanin ortasinda vazgecmek
  return phase == WORK && phaseMs - remainingMs > 30000;
}

// ---------- komutlar ----------
void cmdToggle() {
  if (phase == IDLE) {
    startPhase(WORK, true);
    setOverride(E_HAPPY, 1200);
    playSound(SND_START);
    return;
  }
  running = !running;
  playSound(running ? SND_START : SND_PAUSE);
  pausedSince = (!running && phase == WORK) ? millis() : 0;
  lastTick = millis();
  markAllDirty();
}

void cmdSkip() {
  if (phase == WORK) {
    if (gaveUp()) {
      showEvent(E_ANGRY, "Pes mi ediyorsun?!", 4000);
      playSound(SND_ANGRY, true);
      notifyGap(); Bridge.notify("gave_up", (int)((phaseMs - remainingMs) / 1000));
    }
    startPhase(IDLE, false);  // yarim kalan calisma sayilmaz
  } else {
    startPhase(WORK, false);
  }
}

void cmdReset() {
  if (gaveUp()) {
    showEvent(E_ANGRY, "Hepsini mi siliyorsun?!", 4000);
    playSound(SND_ANGRY, true);
    notifyGap(); Bridge.notify("gave_up", (int)((phaseMs - remainingMs) / 1000));
  }
  doneWork = 0;
  taskBase = 0;
  taskDoneShown = false;
  taskDirty = true;
  startPhase(IDLE, false);
}

void pomodoroCmd(String cmd) {
  markActivity();
  cmd.toLowerCase();
  if (cmd == "start") { if (!running) cmdToggle(); }
  else if (cmd == "pause") { if (running) cmdToggle(); }
  else if (cmd == "toggle") cmdToggle();
  else if (cmd == "skip") cmdSkip();
  else if (cmd == "reset") cmdReset();
}

void pomodoroConfig(int w, int s, int l) {
  if (w > 0) workMs = (unsigned long)w * 60000;
  if (s > 0) shortMs = (unsigned long)s * 60000;
  if (l > 0) longMs = (unsigned long)l * 60000;
  // sadece hic baslamamis fazi yeni sureye cek (duraklatilmis calisma sifirlanmasin)
  if (!running && (phase == IDLE || remainingMs == phaseMs)) startPhase(phase, false);
}

void sayCmd(String msg) {
  toastText = msg;
  toastUntil = millis() + 6000;
  dirtyStatus = true;
}

void sayRemote(String msg) { markActivity(); sayCmd(msg); }

void faceCmd(String name, int sec) {
  wakeUp(false);
  int e = exprFromName(name);
  if (e >= 0) setOverride((Expr)e, (unsigned long)max(1, sec) * 1000);
}

void eventCmd(String name, String text, int sec) {
  wakeUp(false);
  int e = exprFromName(name);
  if (e >= 0) showEvent((Expr)e, text, (unsigned long)max(1, sec) * 1000);
}

// gorev etiketi: task("Ingilizce", 3) -> sayac ekraninda "Ingilizce 0/3"; bos ad kaldirir
void taskCmd(String name, int target) {
  markActivity();
  name = name.substring(0, 12);
  if (name != taskName || !name.length()) taskBase = doneWork;  // ayni gorevde hedef degisirse ilerleme kalsin
  taskName = name;
  taskTarget = name.length() ? max(0, target) : 0;
  taskDoneShown = taskTarget > 0 && taskDone() >= taskTarget;
  taskDirty = true;
}

void clockCmd(int h, int m) {
  if (h != clockH || m != clockM) dirtyStatus = true;
  clockH = h;
  clockM = m;
}

void setLightThreshold(int n) { lightLow = n; }

// ---------- dokunmatik ----------
void toScreen(const TS_Point &p, int &x, int &y) {
  x = constrain((int)(AX * p.x + BX * p.y + CX), 0, 319);
  y = constrain((int)(AY * p.x + BY * p.y + CY), 0, 239);
}

bool readTouch(TS_Point &p) {
  if (digitalRead(TOUCH_IRQ) != LOW) return false;
  p = ts.getPoint();
  return p.z >= TOUCH_Z_MIN;
}

bool isTouched() {
  TS_Point p;
  return readTouch(p);
}

void drawCross(int x, int y, uint16_t c) {
  tft.drawFastHLine(x - 12, y, 25, c);
  tft.drawFastVLine(x, y - 12, 25, c);
  tft.drawCircle(x, y, 6, c);
}

void calibrate() {
  const int pts[4][2] = {{30, 30}, {290, 30}, {290, 210}, {30, 210}};
  tft.fillScreen(C_BG);
  tft.setTextColor(C_TEXT);
  tft.setTextSize(2);
  tft.setCursor(40, 110);
  tft.print("Hedeflere dokunun");
  for (int i = 0; i < 4; i++) {
    drawCross(pts[i][0], pts[i][1], ILI9341_RED);
    while (!isTouched()) delay(10);
    delay(80);  // ilk temas kayik olur, atla
    long sx = 0, sy = 0; int n = 0;
    TS_Point p;
    while (n < 20 && readTouch(p)) {
      sx += p.x; sy += p.y; n++;
      delay(10);
    }
    unsigned long freeSince = millis();  // 150 ms birakilmis olsun
    while (millis() - freeSince < 150) {
      if (isTouched()) freeSince = millis();
      delay(10);
    }
    if (n == 0) { i--; continue; }
    drawCross(pts[i][0], pts[i][1], ILI9341_GREEN);
    notifyGap(); Bridge.notify("cal", i, pts[i][0], pts[i][1], (int)(sx / n), (int)(sy / n));
    delay(400);
  }
  tft.fillScreen(C_BG);
}

// ---------- cizim yardimcilari ----------
bool inBtn(const Btn &b, int x, int y) {
  return x >= b.x && x < b.x + b.w && y >= b.y && y < b.y + b.h;
}

void printCentered(const String &s, int cx, int y, int size) {
  int w = s.length() * 6 * size;
  tft.setTextSize(size);
  tft.setCursor(cx - w / 2, y);
  tft.print(s);
}

void drawButton(const Btn &b, const String &label, uint16_t color) {
  tft.fillRoundRect(b.x, b.y, b.w, b.h, 8, color);
  tft.setTextColor(C_TEXT);
  printCentered(label, b.x + b.w / 2, b.y + b.h / 2 - 7, 2);
}

String sensorLine() {
  String line = isnan(lastT) ? String("--.-C") : String(lastT, 1) + "C";
  line += isnan(lastH) ? String("  %--") : "  %" + String((int)lastH);
  line += "  " + String(lastCo2) + "ppm";
  return line;
}

// Uyari / mesaj metni ve rengi (yoksa bos)
bool noticeLine(String &line, uint16_t &bg, uint16_t &fg) {
  fg = C_TEXT;
  if (millis() < toastUntil) { bg = ILI9341_CYAN; fg = ILI9341_BLACK; line = toastText; }
  else if (alert == A_CO2) { bg = ILI9341_RED; line = "CO2 yuksek: havalandir!"; }
  else if (alert == A_LIGHT) { bg = ILI9341_YELLOW; fg = ILI9341_BLACK; line = "Isik az: perdeyi ac!"; }
  else return false;
  if (line.length() > 26) line = line.substring(0, 26);
  return true;
}

#include "wifi_ui.h"
#include "life.h"
#include "pages.h"

// ---------- titremesiz yazi yardimcilari ----------
// Yazi arka plan rengiyle basilir (eski yazinin uzerine yazar), once silmeye gerek kalmaz.
String padRight(String s, unsigned int n) {
  if (s.length() > n) s = s.substring(0, n);
  while (s.length() < n) s += ' ';
  return s;
}

String padCenter(String s, unsigned int n) {
  if (s.length() > n) s = s.substring(0, n);
  String left;
  for (unsigned int i = 0; i < (n - s.length()) / 2; i++) left += ' ';
  return padRight(left + s, n);
}

// ---------- yuz: tuval + animasyon ----------
void pushCanvas(int sx, int sy, int w, int h) {
  if (!canvas) return;
  // yalnizca degisen satirlar basilir (goz kirpmada birkac satir); sx/w kullanilmaz, satir tam basilir
  (void)sx; (void)w;
  tft.pushRows(canvas, canvasX, canvasY, sy, h);
}

void placeFace(UiMode m) {
  bool small = (m == UI_TIMER);
  int sx = small ? 75 : 160, sy = small ? 84 : 96, s = small ? 50 : 100;  // ekranda yuz merkezi
  canvas = small ? canvasSmall : canvasBig;
  tft.forgetRows();  // ekran temizlendi: ilk karede butun satirlar basilsin
  if (canvas) {  // tuval yuz kutusu kadar; yuzu tuvalin icine yerlestir
    face.setTarget(canvas);
    face.place(s * 140 / 100, s * 78 / 100, s);
    canvasX = sx - face.cx;
    canvasY = sy - face.cy;
  } else {       // bellek yetmezse eskisi gibi dogrudan ekrana
    face.setTarget(&tft);
    face.place(sx, sy, s);
  }
}

unsigned long lastFullMs = 0, lastPushMs = 0;  // son tam yuz karesi: toplam ve ekrana aktarma (tani)

void faceFull(Expr e) {
  unsigned long t0 = millis();
  face.draw(e, curOpen, curLook);
  unsigned long t1 = millis();
  if (canvas) pushCanvas(0, 0, canvas->width(), canvas->height());
  lastPushMs = millis() - t1;
  lastFullMs = millis() - t0;
}

void faceEyes(Expr e) {
  face.redrawEyes(e, curOpen, curLook);
  if (canvas) pushCanvas(face.eyeX(), face.eyeY(), face.eyeW(), face.eyeH());
}

// Ifade gecisi: gozler yavasca kapanir (65-30-10), yeni yuz kapali cizilir, yavasca acilir (45-80-100)
const int TRANS_SEQ[7] = {65, 30, 10, -1, 45, 80, 100};
const int FRAME_MS = 28;      // animasyon karesi (hizli blit ile ~35 kare/sn)
bool openAfterUi = false;     // ekran degisti: yeni yuz gozler kapali cizilip acilsin

// Her FRAME_MS'de en fazla bir kare: ifade gecisi > goz kirpma > bakis kaydirma
void animateFace(Expr want) {
  unsigned long now = millis();
  if (faceDirty) {
    faceDirty = false; blinkStep = -1; face.wink = 0;
    drawnExpr = want;
    if (openAfterUi) { openAfterUi = false; curOpen = 10; transPhase = 5; }  // sonraki kareler acar
    else { curOpen = 100; transPhase = 0; }
    faceFull(want);
    lastAnim = now;
    return;
  }
  if (now - lastAnim < FRAME_MS) return;
  lastAnim = now;
  if (transPhase == 0 && want != drawnExpr) transPhase = 1;
  if (transPhase) {
    blinkStep = -1; face.wink = 0;
    int v = TRANS_SEQ[transPhase - 1];
    if (v < 0) { drawnExpr = want; face.animPhase = 0; curOpen = 10; faceFull(drawnExpr); }
    else { curOpen = v; faceEyes(drawnExpr); }
    transPhase = transPhase >= 7 ? 0 : transPhase + 1;
    return;
  }
  // ara sira tek goz kirpma sakasi (ana ekranda, normal yuzde)
  static unsigned long nextWink = 30000;
  static const int WINK_SEQ[5] = {50, 10, 10, 50, 100};
  if (blinkStep < 0 && now >= nextWink && ui == UI_HOME && drawnExpr == E_NEUTRAL && curLook == 0) {
    face.wink = random(0, 2) ? 1 : -1;
    blinkStep = 0;
    nextWink = now + random(25000, 60000);
  }
  if (blinkStep < 0 && now >= nextBlink && Face::canBlink(drawnExpr)) blinkStep = 0;
  if (blinkStep >= 0) {
    int len = face.wink ? 5 : 4;
    curOpen = face.wink ? WINK_SEQ[blinkStep] : BLINK_SEQ[blinkStep];
    blinkStep++;
    faceEyes(drawnExpr);
    if (blinkStep >= len) { blinkStep = -1; face.wink = 0; nextBlink = now + random(2500, 6000); }
    return;
  }
  // kutlamada isiltilar yanip soner, uykuda zZ suzulur
  static unsigned long lastExtra = 0;
  bool party = drawnExpr == E_HAPPY && now < eventUntil;
  bool dozing = drawnExpr == E_SLEEPY && asleep;
  if ((party && now - lastExtra > 160) || (dozing && now - lastExtra > 650)) {
    lastExtra = now;
    face.animPhase = (face.animPhase + 1) & 3;
    faceFull(drawnExpr);
    return;
  }
  if (curLook != targetLook) {
    curLook += constrain(targetLook - curLook, -4, 4);
    faceEyes(drawnExpr);
  }
}

// ---------- HOME ekrani ----------
void drawHomeTop() {  // ustte uyari / mesaj seridi; uyari yoksa sagda saat (sadece degisince)
  String line; uint16_t bg = C_BG, fg = C_TEXT;
  bool notice = noticeLine(line, bg, fg);
  if (!notice) {
    bg = C_BG;
    line = "";
    if (clockH >= 0) {
      char b[6];
      snprintf(b, sizeof(b), "%02d:%02d", clockH, clockM);
      line = b;
    }
  }
  static String last;
  static uint16_t lastBg = 1;
  if (!forceRedraw && line == last && bg == lastBg) return;
  bool bgChanged = forceRedraw || bg != lastBg;
  last = line; lastBg = bg;
  if (notice) {
    tft.fillRect(0, 0, 320, 18, bg);
    tft.setTextColor(fg);
    printCentered(line, 160, 1, 2);
  } else {
    if (bgChanged) tft.fillRect(0, 0, 320, 18, C_BG);
    tft.setTextSize(2);
    tft.setTextColor(C_PAUSED, C_BG);
    tft.setCursor(254, 1);
    tft.print(padRight(line, 5));
  }
}

void drawHomeBottom() {  // sicaklik/nem/eCO2 (sadece degisince, silmeden)
  String l1 = (isnan(lastT) ? String("--.-C") : String(lastT, 1) + "C") +
              (isnan(lastH) ? String(" %--") : " %" + String((int)lastH));
  String l2 = "eCO2 " + String(lastCo2);
  uint16_t c2 = lastCo2 >= CO2_HIGH ? ILI9341_RED : C_PAUSED;
  static String p1, p2;
  static uint16_t pc = 1;
  if (!forceRedraw && l1 == p1 && l2 == p2 && c2 == pc) return;
  p1 = l1; p2 = l2; pc = c2;
  tft.setTextSize(2);
  tft.setTextColor(C_TEXT, C_BG);
  tft.setCursor(158, 192);
  tft.print(padRight(l1, 9));  // 9 karakter: sagdaki Wi-Fi dugmesine tasmaz
  tft.setTextColor(c2, C_BG);
  tft.setCursor(158, 216);
  tft.print(padRight(l2, 9));
}

// ---------- TIMER ekrani ----------
void drawHeader() {
  uint16_t c = phaseColor();
  const char *label = "HAZIR";
  if (phase == WORK) label = running ? "CALISMA" : "CALISMA (durdu)";
  else if (phase == SHORT_BREAK) label = running ? "KISA MOLA" : "MOLA (durdu)";
  else if (phase == LONG_BREAK) label = running ? "UZUN MOLA" : "MOLA (durdu)";
  static const char *lastLabel = nullptr;
  static uint16_t lastC = 1;
  static int lastDone = -1;
  if (!forceRedraw && label == lastLabel && c == lastC && doneWork == lastDone) return;
  bool colorChanged = forceRedraw || c != lastC;
  lastLabel = label; lastC = c; lastDone = doneWork;
  if (colorChanged) tft.fillRect(0, 0, 320, 30, c);
  tft.setTextColor(ILI9341_BLACK, c);
  tft.setTextSize(2);
  tft.setCursor(10, 8);
  tft.print(padRight(label, 15));
  for (int i = 0; i < 4; i++) {  // 4'luk seri
    int x = 248 + i * 18, y = 15;
    if (i < doneWork % 4) tft.fillCircle(x, y, 6, ILI9341_BLACK);
    else tft.drawCircle(x, y, 6, ILI9341_BLACK);
  }
}

void drawTimer() {
  long sec = (remainingMs + 999) / 1000;
  if (sec == lastShownSec) return;
  lastShownSec = sec;
  char buf[8];
  snprintf(buf, sizeof(buf), "%02ld:%02ld", min(sec / 60, 99L), sec % 60);
  tft.setTextColor(phaseColor(), C_BG);
  tft.setTextSize(5);
  tft.setCursor(158, 62);  // 5 karakter * 30 px = 150 px
  tft.print(buf);

  // ilerleme cubugu: sadece eklenen kismi ciz; renk degisirse ya da geri giderse bastan
  int w = phaseMs ? (int)((uint64_t)296 * (phaseMs - remainingMs) / phaseMs) : 0;
  static uint16_t barColor = 1;
  uint16_t c = phaseColor();
  if (lastBarW < 0 || w < lastBarW || c != barColor) {
    if (lastBarW < 0) tft.drawRect(10, 134, 300, 10, C_PAUSED);
    tft.fillRect(12, 136, w, 6, c);
    tft.fillRect(12 + w, 136, 296 - w, 6, C_BG);
    barColor = c;
    lastBarW = w;
  } else if (w > lastBarW) {
    tft.fillRect(12 + lastBarW, 136, w - lastBarW, 6, c);
    lastBarW = w;
  }
}

void drawButtons() {
  static int lastRunning = -1;
  if (!forceRedraw && (int)running == lastRunning) return;  // sadece DUR/DEVAM degisir
  if (forceRedraw) {
    drawButton(BTN_SKIP, "ATLA", C_BTN);
    drawButton(BTN_RESET, "SIFIRLA", C_BTN);
  }
  lastRunning = running;
  drawButton(BTN_MAIN, running ? "DUR" : "DEVAM", running ? C_PAUSED : C_WORK);
}

void drawStatus() {  // alt serit: renk degismezse silmeden ustune yaz
  String line; uint16_t bg, fg;
  if (!noticeLine(line, bg, fg)) { line = sensorLine(); bg = C_BG; fg = C_TEXT; }
  static String lastLine;
  static uint16_t lastBg = 1;
  if (!forceRedraw && line == lastLine && bg == lastBg) return;
  if (forceRedraw || bg != lastBg) tft.fillRect(0, 204, 320, 36, bg);
  lastLine = line; lastBg = bg;
  tft.setTextColor(fg, bg);
  printCentered(padCenter(line, 26), 160, 214, 2);
}

// ---------- ekran yonetimi ----------
extern unsigned long msgUntil;  // pages.h
UiMode wantedUi() {
  if (millis() < msgUntil) return UI_MSG;
  if (millis() < eventUntil) return UI_EVENT;
  if (settings == S_WIFI) return UI_WIFI;
  if (settings == S_KEYB) return UI_KEYB;
  if (settings == S_STATS) return UI_STATS;
  if (settings == S_TASKS) return UI_TASKS;
  if (settings == S_REPORT) return UI_REPORT;
  return phase == IDLE ? UI_HOME : UI_TIMER;
}

int wrapText(const String &text, int perLine, String *out, int maxLines);  // pages.h

void drawEventCaption() {  // silmeden, arka plan renkli yazi; uzunsa kelime bolmeden 2 satir
  tft.setTextColor(eventExpr == E_ANGRY ? ILI9341_RED : ILI9341_YELLOW, C_BG);
  String l[2];
  int n = wrapText(eventText, 26, l, 2);
  printCentered(padCenter(n ? l[0] : String(""), 26), 160, 196, 2);   // ayni iki satir yeri:
  printCentered(padCenter(n > 1 ? l[1] : String(""), 26), 160, 216, 2);  // eski yazi tam silinir
  eventDirty = false;
}

bool bigFace(UiMode m) { return m == UI_HOME || m == UI_EVENT; }

void enterUi(UiMode m) {
  UiMode prev = ui;
  ui = m;
  if (m == UI_WIFI) { wifiDirty = true; return; }
  if (m == UI_KEYB) { kbDirty = true; return; }
  if (m == UI_STATS) { statsDirty = true; return; }
  if (m == UI_TASKS) { tasksDirty = true; return; }
  if (m == UI_REPORT) { reportDirty = true; return; }
  if (m == UI_MSG) { msgDirty = true; return; }
  if (canvas && bigFace(prev) && bigFace(m)) {
    // HOME <-> EVENT: yuz ayni yerde kalir, sadece cevresini temizle; yuz animasyonla degisir
    tft.fillRect(0, 0, 320, canvasY, C_BG);
    tft.fillRect(0, canvasY, canvasX, 240 - canvasY, C_BG);
    tft.fillRect(canvasX + canvas->width(), canvasY, 320 - canvasX - canvas->width(), 240 - canvasY, C_BG);
    tft.fillRect(canvasX, canvasY + canvas->height(), canvas->width(), 240 - canvasY - canvas->height(), C_BG);
  } else {
    tft.fillScreen(C_BG);
    placeFace(m);
    faceDirty = true;
  }
  markAllDirty();
  forceRedraw = true;
  if (m == UI_HOME) { drawButton(BTN_START, "BASLA", C_WORK); drawWifiButton(); }
  if (m == UI_EVENT) drawEventCaption();
}

bool faceUi(UiMode m) { return m == UI_HOME || m == UI_TIMER || m == UI_EVENT; }

void render() {
  UiMode m = wantedUi();
  if (m != ui) {
    // yuzlu iki ekran arasinda (ornek: ana ekran <-> sayac) once gozler kapanir, yeni ekranda acilir
    static int closeStep = 0;
    static const int CLOSE_SEQ[3] = {60, 25, 5};
    bool sameSpot = bigFace(ui) && bigFace(m);
    if (canvas && faceUi(ui) && faceUi(m) && !sameSpot && drawnExpr != E_COUNT && closeStep < 3) {
      if (millis() - lastAnim >= FRAME_MS) {
        lastAnim = millis();
        curOpen = CLOSE_SEQ[closeStep++];
        faceEyes(drawnExpr);
      }
      return;
    }
    if (closeStep >= 3) openAfterUi = true;
    closeStep = 0;
    enterUi(m);
  }

  if (ui == UI_WIFI) {
    if (wifiDirty) { drawWifiScreen(); wifiDirty = false; }
    return;
  }
  if (ui == UI_KEYB) {
    if (kbDirty) { drawKeyboard(); kbDirty = kbTextDirty = false; }
    if (kbTextDirty) { drawKbText(); kbTextDirty = false; }
    return;
  }
  if (ui == UI_STATS) {
    if (statsDirty) { drawStatsFrame(); statsDirty = false; statsAnim = 0; }
    stepStatsBars();
    return;
  }
  if (ui == UI_TASKS) {
    if (tasksDirty) { drawTasksPage(); tasksDirty = false; }
    return;
  }
  if (ui == UI_MSG) {
    if (msgDirty) { drawMessagePage(); msgDirty = false; }
    return;
  }
  if (ui == UI_REPORT) {
    if (reportDirty) { drawReportFrame(); reportDirty = false; }
    stepReport();
    return;
  }
  if (ui == UI_EVENT && eventDirty) drawEventCaption();

  unsigned long now = millis();
  Expr e = currentExpr();
  if (e != shownExpr) {
    shownExpr = e;
    notifyGap(); Bridge.notify("mood", String(EXPR_NAMES[e]));
  }

  // etrafa bakinma: sadece ana ekranda ve normal yuzde; yoksa ortaya don
  if (now >= nextLook) {
    targetLook = (ui == UI_HOME && e == E_NEUTRAL) ? (int)random(-1, 2) * 12 : 0;
    nextLook = now + random(2500, 7000);
  }
  if (e != E_NEUTRAL || ui != UI_HOME) targetLook = 0;

  animateFace(e);

  if (ui == UI_HOME) {
    if (dirtyStatus) { drawHomeTop(); drawHomeBottom(); dirtyStatus = false; }
  } else if (ui == UI_TIMER) {
    if (dirtyHeader) { drawHeader(); dirtyHeader = false; }
    if (taskDirty || forceRedraw) { drawTask(); taskDirty = false; }
    drawTimer();
    if (dirtyStatus) { drawStatus(); dirtyStatus = false; }
    if (dirtyButtons) { drawButtons(); dirtyButtons = false; }
  }
  forceRedraw = false;
}

// ---------- pomodoro mantigi ----------
void startPhase(Phase p, bool run) {
  phase = p;
  switch (p) {
    case WORK: phaseMs = workMs; break;
    case SHORT_BREAK: phaseMs = shortMs; break;
    case LONG_BREAK: phaseMs = longMs; break;
    default: phaseMs = workMs; break;
  }
  remainingMs = phaseMs;
  running = run && p != IDLE;
  pausedSince = 0;
  lastTick = millis();
  markAllDirty();
}

void finishPhase() {
  notifyGap(); Bridge.notify("phase_done", String(phaseName(phase)), doneWork + (phase == WORK ? 1 : 0));
  if (phase == WORK) {
    doneWork++;
    taskDirty = true;
    bool longB = doneWork % 4 == 0;
    startPhase(longB ? LONG_BREAK : SHORT_BREAK, true);  // mola kendiliginden baslar
    if (taskTarget > 0 && taskDone() >= taskTarget && !taskDoneShown) {  // gorev hedefi tamam
      taskDoneShown = true;
      showEvent(E_HAPPY, "Hedef tamam! " + String(taskTarget) + "/" + String(taskTarget), 7000);
      playSound(SND_GOAL, true);
      notifyGap(); Bridge.notify("task_done", taskName, taskTarget);
    } else {
      showEvent(E_HAPPY, longB ? "Muhtesem! Uzun mola!" : "Harika! " + String(doneWork) + ". pomodoro!", 5000);
      playSound(longB ? SND_LONG : SND_DONE, true);
    }
  } else {
    startPhase(WORK, false);  // calismaya kullanici baslatir
    showEvent(E_FOCUS, "Mola bitti, hadi!", 3000);
    playSound(SND_BREAKEND, true);
  }
}

void tickTimer() {
  unsigned long now = millis();
  if (running) {
    unsigned long dt = now - lastTick;
    remainingMs = dt >= remainingMs ? 0 : remainingMs - dt;
    if (remainingMs == 0) finishPhase();
  }
  lastTick = now;
}

// ---------- dokunma ----------
bool wasTouched = false;
unsigned long lastTouchSeen = 0;

void onTap(int x, int y) {
  notifyGap(); Bridge.notify("touch", x, y);
  if (asleep) { markActivity(); return; }  // uyurken ilk dokunus sadece uyandirir
  lastActivity = millis();
  playSound(SND_TAP);  // dokunma tiki (dugme kendi sesini calarsa onun ustune gecer)
  if (ui == UI_STATS) { settingsSeen = millis(); statsTap(x, y); return; }
  if (ui == UI_TASKS || ui == UI_REPORT) { settingsSeen = millis(); pageTap(x, y); return; }
  if (ui == UI_MSG) { msgUntil = 0; return; }  // dokununca mesaj kapanir
  if (ui == UI_EVENT) {  // dokununca duygu ani kapanir (baglanirken haric)
    if (eventText != "Baglaniyor...") eventUntil = 0;
    return;
  }
  if (ui == UI_WIFI) { settingsSeen = millis(); wifiTap(x, y); return; }
  if (ui == UI_KEYB) { settingsSeen = millis(); kbTap(x, y); return; }
  if (ui == UI_HOME) {
    if (inBtn(BTN_WIFI, x, y)) wifiOpen();
    else if (inBtn(BTN_START, x, y)) cmdToggle();
    else if (x >= 150 && y >= 186) statsOpen();  // sensor yazisina dokun: istatistik
    else if (y < 180) { setOverride(E_HAPPY, 1500); sayCmd("Hihi, gidiklaniyor!"); }
    return;
  }
  if (inBtn(BTN_MAIN, x, y)) cmdToggle();
  else if (inBtn(BTN_SKIP, x, y)) cmdSkip();
  else if (inBtn(BTN_RESET, x, y)) cmdReset();
  else if (x < 150 && y > 30 && y < 132) setOverride(E_SURPRISE, 1200);
}

int pressX = -1, pressY = -1, dragX = -1, dragY = -1;  // kaydirma (swipe) icin

void onSwipe(int dir) {  // -1 sola, 1 saga
  if (ui == UI_HOME && dir < 0) statsOpen();
  else if (ui == UI_STATS && dir > 0) statsClose();
  else if ((ui == UI_TASKS || ui == UI_REPORT) && dir > 0) pageClose();
}

void handleTouch() {
  TS_Point p;
  bool t = readTouch(p);
  unsigned long now = millis();
  if (t) {
    lastTouchSeen = now;
    if (wasTouched) toScreen(p, dragX, dragY);  // basili tutarken son konum
  }
  if (t && !wasTouched) {
    wasTouched = true;
    delay(30);  // ilk temas kayik olur, bir daha oku
    if (readTouch(p)) {
      int x, y;
      toScreen(p, x, y);
      pressX = dragX = x;
      pressY = dragY = y;
      if (asleep) { markActivity(); pressX = -1; }  // uyurken ilk temas sadece uyandirir
    }
  } else if (!t && wasTouched && now - lastTouchSeen > 120) {
    // parmak kalkinca karar ver: kaydirma mi, dokunma mi (kaydirma dokunma sayilmasin)
    wasTouched = false;
    int dx = dragX - pressX, dy = dragY - pressY;
    if (pressX >= 0) {
      if (abs(dx) > 80 && abs(dy) < 60) onSwipe(dx < 0 ? -1 : 1);
      else onTap(pressX, pressY);
    }
    pressX = -1;
  }
}

// ---------- sensorler ----------
void readSensors() {
  float t = dht.readTemperature();
  float h = dht.readHumidity();
  bool dhtOk = !isnan(t) && !isnan(h);
  if (dhtOk) { lastT = t; lastH = h; }

  if (ccsOk && ccs.available()) {
    if (dhtOk) ccs.setEnvironmentalData(h, t);
    if (!ccs.readData()) {
      lastCo2 = ccs.geteCO2();
      lastTvoc = ccs.getTVOC();
    }
  }

  lastLight = analogRead(LIGHT_PIN);  // ekran isigini updateBacklight() yavasca ayarlar

  // karanlik 10 sn surerse uyar, esigin 10 ustune cikinca kaldir
  unsigned long now = millis();
  if (lastLight < lightLow) { if (!darkSince) darkSince = now; }
  else if (lastLight > lightLow + 10) darkSince = 0;
  bool dark = darkSince && now - darkSince > 10000;

  Alert a = A_NONE;
  // tampon: 1000'de acilir, 900'un altina inince kapanir (sinirda gidip gelmesin)
  int co2Limit = alert == A_CO2 ? CO2_HIGH - 100 : CO2_HIGH;
  if (ccsOk && lastCo2 >= co2Limit) a = A_CO2;
  else if (dark) a = A_LIGHT;
  if (a != alert) {
    if (a == A_CO2) playSound(SND_ALERT);  // hava kotulesti: pencereyi ac
    alert = a;
    notifyGap(); Bridge.notify("alert", String(a == A_CO2 ? "co2" : a == A_LIGHT ? "light" : "none"));
  }
  dirtyStatus = true;

  notifyGap(); Bridge.notify("sensors", dhtOk ? lastT : 0.0f, dhtOk ? lastH : 0.0f,
                (int)lastCo2, (int)lastTvoc, lastLight, ccsOk, dhtOk);
}

// ---------- kurulum / dongu ----------
void setup() {
  Bridge.begin();
  Bridge.provide_safe("pomodoro", pomodoroCmd);
  Bridge.provide_safe("pomodoro_config", pomodoroConfig);
  Bridge.provide_safe("say", sayRemote);
  Bridge.provide_safe("task", taskCmd);
  Bridge.provide_safe("clock", clockCmd);
  Bridge.provide_safe("stats", statsCmd);
  Bridge.provide_safe("face", faceCmd);
  Bridge.provide_safe("event", eventCmd);
  Bridge.provide_safe("set_light_threshold", setLightThreshold);
  Bridge.provide_safe("wifi_info", wifiInfoCmd);
  Bridge.provide_safe("wifi_list", wifiListCmd);
  Bridge.provide_safe("wifi_result", wifiResultCmd);
  Bridge.provide_safe("ui", uiCmd);
  Bridge.provide_safe("sound", soundCmd);
  Bridge.provide_safe("tasks", tasksCmd);
  Bridge.provide_safe("report", reportCmd);
  Bridge.provide_safe("message", messageCmd);

  pinMode(BUZZER_PIN, OUTPUT);
  pinMode(TFT_LED, OUTPUT);
  analogWrite(TFT_LED, 0);  // acilista ekran isigi yavasca yanar (updateBacklight)
  lastActivity = millis();

  SPI.begin();
  tft.begin(TFT_SPI_HZ);
  tft.initFast();

  // ekran disi tuvaller (~115 KB). Bellek yetmezse yuz dogrudan ekrana cizilir.
  canvasBig = new (std::nothrow) GFXcanvas16(280, 164);
  if (canvasBig && !canvasBig->getBuffer()) { delete canvasBig; canvasBig = nullptr; }
  canvasSmall = new (std::nothrow) GFXcanvas16(140, 82);
  if (canvasSmall && !canvasSmall->getBuffer()) { delete canvasSmall; canvasSmall = nullptr; }
  tft.setRotation(1);   // yatay 320x240
  tft.fillScreen(C_BG);

  ts.begin();
  ts.setRotation(1);
  pinMode(TOUCH_IRQ, INPUT_PULLUP);

  dht.begin();
  Wire.begin();
  ccsOk = ccs.begin(0x5A);
  randomSeed(analogRead(A1));

#if CALIBRATE
  delay(25000);  // Python tarafi yuklemeden sonra gec aciliyor
  calibrate();
#endif

  startPhase(IDLE, false);
  showEvent(E_HAPPY, "Merhaba! Ben Odi.", 3000);
  playSound(SND_BOOT, true);
}

unsigned long lastStateNotify = 0;
bool toastWasOn = false;

void loop() {
  handleTouch();
  tickTimer();
  soundTick();

  if (millis() - lastRead >= 2000) {
    lastRead = millis();
    readSensors();
  }

  if (settings != S_NONE && millis() - settingsSeen > 120000) wifiClose();  // 2 dk dokunulmadi

  // ana ekranda uzun sure kimse dokunmazsa uyu; sayac baslayinca uyanik
  if (!asleep && !running && settings == S_NONE && millis() >= eventUntil && millis() >= msgUntil &&
      millis() - lastActivity > SLEEP_AFTER) goSleep();
  if (asleep && running) wakeUp(false);
  updateBacklight();

  bool toastOn = millis() < toastUntil;
  if (toastOn != toastWasOn) { toastWasOn = toastOn; dirtyStatus = true; }

  render();

  static unsigned long lastGfxNotify = 0;  // tuvaller ayrildi mi (tani icin, dakikada bir)
  if (millis() - lastGfxNotify > 60000 || lastGfxNotify == 0) {
    lastGfxNotify = millis() | 1;
    notifyGap(); Bridge.notify("gfx", canvasBig != nullptr, canvasSmall != nullptr, (int)lastFullMs, (int)lastPushMs);
  }

  if (stateChanged || millis() - lastStateNotify > 3000) {
    stateChanged = false;
    lastStateNotify = millis();
    notifyGap(); Bridge.notify("state", String(phaseName(phase)), running,
                  (int)((remainingMs + 999) / 1000), doneWork, asleep, taskDone());
  }
  delay(10);
}
