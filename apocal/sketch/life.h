// Odi'nin "yasam" ekranlari ve yardimcilari:
//   - istatistik ekrani (haftalik pomodoro grafigi, seri, bugun)
//   - gorev etiketi (sayac ekraninda "Ingilizce 2/3")
//   - yumusak ekran isigi (gece, uyku, ortam isigina gore)
//   - uzaktan ekran komutlari: ui("wifi"|"stats"|"home"|"sleep"|"wake")
// sketch.ino icinde wifi_ui.h'den SONRA include edilir.
#pragma once

// ---------- istatistik ekrani ----------
// Python'dan: stats("Pt,Sa,Ca,Pe,Cu,Ct,Pz;0,2,3,1,0,4,2;3;2;50;1;2")
//   gun etiketleri ; 7 gunluk pomodoro ; seri ; bugun pomodoro ; bugun dk ; telefon ; masadan kalkma
String statDays[7];
int statVals[7];
int statStreak = 0, statTodayPomo = 0, statTodayMin = 0, statPhone = 0, statAway = 0;
bool statsReady = false, statsDirty = true;
int statsAnim = 0;           // cubuklarin buyume animasyonu adimi (0-8)
unsigned long statsAnimAt = 0;
const Btn BTN_S_BACK = {236, 198, 78, 38};

String field(const String &s, char sep, int idx) {
  int start = 0;
  for (int i = 0; i < idx; i++) {
    start = s.indexOf(sep, start);
    if (start < 0) return "";
    start++;
  }
  int end = s.indexOf(sep, start);
  return s.substring(start, end < 0 ? s.length() : end);
}

void statsCmd(String packed) {
  String days = field(packed, ';', 0), vals = field(packed, ';', 1);
  for (int i = 0; i < 7; i++) {
    statDays[i] = field(days, ',', i);
    statVals[i] = field(vals, ',', i).toInt();
  }
  statStreak = field(packed, ';', 2).toInt();
  statTodayPomo = field(packed, ';', 3).toInt();
  statTodayMin = field(packed, ';', 4).toInt();
  statPhone = field(packed, ';', 5).toInt();
  statAway = field(packed, ';', 6).toInt();
  statsReady = true;
  statsDirty = true;
}

void statsOpen() {
  settings = S_STATS;
  settingsSeen = millis();
  statsReady = false;
  statsDirty = true;
  notifyGap(); Bridge.notify("stats_req");
}

void statsClose() { settings = S_NONE; }

const int CH_X = 20, CH_BASE = 166, CH_H = 104, CH_SLOT = 40, CH_BAR = 24;

int statMax() {
  int m = 4;
  for (int i = 0; i < 7; i++) m = max(m, statVals[i]);
  return m;
}

void drawStatsFrame() {
  tft.fillScreen(C_BG);
  tft.fillRect(0, 0, 320, 30, C_IDLE);
  tft.setTextColor(ILI9341_BLACK, C_IDLE);
  tft.setTextSize(2);
  tft.setCursor(8, 8);
  tft.print("Bu hafta");
  tft.setTextColor(C_TEXT);
  if (!statsReady) {
    printCentered("Yukleniyor...", 160, 100, 2);
  } else {
    tft.drawFastHLine(CH_X - 4, CH_BASE + 1, 7 * CH_SLOT + 8, C_PAUSED);
    for (int i = 0; i < 7; i++) {  // gun etiketleri
      tft.setTextColor(i == 6 ? C_IDLE : C_PAUSED);
      tft.setTextSize(1);
      tft.setCursor(CH_X + i * CH_SLOT + (CH_SLOT - 12) / 2, CH_BASE + 6);
      tft.print(statDays[i]);
    }
    tft.setTextSize(2);
    tft.setTextColor(C_TEXT, C_BG);
    tft.setCursor(8, 196);
    tft.print("Seri: " + String(statStreak) + " gun");
    tft.setCursor(8, 218);
    tft.print("Bugun: " + String(statTodayMin) + " dk (" + String(statTodayPomo) + ")");
    if (statStreak >= 3) {  // seri rozeti (baslik seridinde, cubuklarla cakismasin)
      tft.fillRoundRect(176, 4, 138, 22, 6, C_WORK);
      tft.setTextColor(ILI9341_BLACK);
      printCentered(String(statStreak) + " gun seri!", 245, 8, 2);
    }
  }
  drawButton(BTN_S_BACK, "GERI", C_BTN);
}

// cubuklar her 30 ms'de biraz daha buyur (animasyon), bitince sayilar yazilir
void stepStatsBars() {
  if (!statsReady || statsAnim > 8 || millis() - statsAnimAt < 30) return;
  statsAnimAt = millis();
  int m = statMax();
  for (int i = 0; i < 7; i++) {
    int h = (long)CH_H * statVals[i] * statsAnim / (8L * m);
    int x = CH_X + i * CH_SLOT + (CH_SLOT - CH_BAR) / 2;
    if (h > 0) tft.fillRect(x, CH_BASE - h, CH_BAR, h, i == 6 ? C_WORK : C_BREAK);
    if (statsAnim == 8) {
      tft.setTextColor(C_TEXT);
      tft.setTextSize(1);
      String v = String(statVals[i]);
      tft.setCursor(x + (CH_BAR - v.length() * 6) / 2, CH_BASE - h - 10);
      tft.print(v);
    }
  }
  statsAnim++;
}

void statsTap(int x, int y) {
  if (inBtn(BTN_S_BACK, x, y)) statsClose();
}

// ---------- gorev etiketi (sayac ekrani, sayacin ustu) ----------
void drawTask() {
  String t;
  if (taskName.length()) {
    t = taskName;
    if (taskTarget > 0) t += " " + String(min(taskDone(), taskTarget)) + "/" + String(taskTarget);
  }
  tft.setTextSize(2);
  tft.setTextColor(taskTarget > 0 && taskDone() >= taskTarget ? C_BREAK : C_IDLE, C_BG);
  tft.setCursor(158, 36);
  tft.print(padRight(t, 13));
}

// ---------- ekran isigi ----------
// hedef: ortam isigina gore; gece en fazla %35; uyurken %7. Her 20 ms'de biraz yaklas.
void updateBacklight() {
  static unsigned long at = 0;
  if (millis() - at < 20) return;
  at = millis();
  int t = map(constrain(lastLight, 0, 200), 0, 200, 70, 255);
  if (isNight()) t = min(t, 90);
  if (asleep) t = 18;
  blTarget = t;
  if (blCur != blTarget) {
    blCur += constrain(blTarget - blCur, -6, 6);
    analogWrite(TFT_LED, blCur);
  }
}

// ---------- uzaktan ekran komutlari ----------
void pageOpen(Settings s);  // pages.h
void uiCmd(String name) {
  if (name == "wifi") { markActivity(); wifiOpen(); }
  else if (name == "stats") { markActivity(); statsOpen(); }
  else if (name == "sleep") goSleep();
  else if (name == "wake") markActivity();
  else if (name == "tasks") pageOpen(S_TASKS);
  else if (name == "report") pageOpen(S_REPORT);
  else { wifiClose(); statsClose(); settings = S_NONE; }
}
