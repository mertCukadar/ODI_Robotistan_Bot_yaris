// Bilgi sayfalari: gorevler (Claude'un Plan Defteri'nden gonderdigi liste) ve gun sonu raporu.
// Ikisi de Python'dan veri gelince acilir; sola kaydirma ya da GERI kapatir, 90 sn sonra kendisi kapanir.
// sketch.ino icinde life.h'den SONRA include edilir.
#pragma once

int wrapText(const String &text, int perLine, String *out, int maxLines);  // asagida

// ---------- gorevler ----------
// tasks("Bugun|+Ingilizce 3 pomodoro|-Kasa baskisi|-Sunum provasi")
//   ilk alan baslik, sonra her gorev: '+' bitti, '-' acik. En fazla 7 gorev gosterilir.
String taskTitle = "Gorevler";
String taskItems[7];
bool taskDoneF[7];
int taskCount = 0, taskTotal = 0;
bool tasksDirty = true;
const Btn BTN_P_BACK = {236, 198, 78, 38};

void tasksCmd(String packed) {
  taskTitle = field(packed, '|', 0);
  if (!taskTitle.length()) taskTitle = "Gorevler";
  taskCount = 0; taskTotal = 0;
  for (int i = 1; i < 40; i++) {
    String it = field(packed, '|', i);
    if (!it.length()) break;
    taskTotal++;
    if (taskCount < 7) {
      taskDoneF[taskCount] = it[0] == '+';
      taskItems[taskCount] = (it[0] == '+' || it[0] == '-') ? it.substring(1) : it;
      taskCount++;
    }
  }
  tasksDirty = true;
}

void pageOpen(Settings s) {
  markActivity();
  settings = s;
  settingsSeen = millis();
  if (s == S_TASKS) tasksDirty = true;
}

void pageClose() { if (settings == S_TASKS || settings == S_REPORT) settings = S_NONE; }

void drawPageHeader(const String &title, uint16_t c) {
  tft.fillScreen(C_BG);
  tft.fillRect(0, 0, 320, 30, c);
  tft.setTextColor(ILI9341_BLACK, c);
  tft.setTextSize(2);
  tft.setCursor(8, 8);
  tft.print(padRight(title, 25));
}

void drawTasksPage() {
  int open = 0;
  for (int i = 0; i < taskCount; i++) if (!taskDoneF[i]) open++;
  drawPageHeader(taskTitle, C_IDLE);
  if (taskTotal == 0) {
    tft.setTextColor(C_TEXT, C_BG);
    printCentered("Liste bos", 160, 90, 2);
    tft.setTextColor(C_PAUSED, C_BG);
    printCentered("Claude'a 'gorevlerimi goster' de", 160, 120, 1);
  }
  for (int i = 0; i < taskCount; i++) {
    int y = 40 + i * 22;
    uint16_t c = taskDoneF[i] ? C_PAUSED : C_TEXT;
    if (taskDoneF[i]) tft.fillRoundRect(10, y + 1, 14, 14, 3, C_BREAK);
    else tft.drawRoundRect(10, y + 1, 14, 14, 3, C_IDLE);
    tft.setTextColor(c, C_BG);
    tft.setTextSize(2);
    tft.setCursor(32, y);
    tft.print(padRight(taskItems[i], 23));
    if (taskDoneF[i]) tft.drawFastHLine(32, y + 7, min((int)taskItems[i].length(), 23) * 12, C_PAUSED);
  }
  tft.setTextColor(C_PAUSED, C_BG);
  tft.setTextSize(2);
  tft.setCursor(8, 210);
  String foot = String(open) + " acik";
  if (taskTotal > taskCount) foot += " (+" + String(taskTotal - taskCount) + ")";
  tft.print(foot);
  drawButton(BTN_P_BACK, "GERI", C_BTN);
}

// ---------- gun sonu raporu ----------
// report("Pazartesi 24 Kasim;4;100;3;1;0;2;812;Harika bir gun!")
//   tarih ; pomodoro ; odak dk ; masadan kalkma ; telefon ; yarim birakilan ; seri ; en yuksek eCO2 ; yorum
String repDate, repNote;
int repPomo = 0, repMin = 0, repAway = 0, repPhone = 0, repGaveUp = 0, repStreak = 0, repCo2 = 0;
bool reportDirty = true;
int reportAnim = 0;
unsigned long reportAnimAt = 0;

void reportCmd(String packed) {
  repDate = field(packed, ';', 0);
  repPomo = field(packed, ';', 1).toInt();
  repMin = field(packed, ';', 2).toInt();
  repAway = field(packed, ';', 3).toInt();
  repPhone = field(packed, ';', 4).toInt();
  repGaveUp = field(packed, ';', 5).toInt();
  repStreak = field(packed, ';', 6).toInt();
  repCo2 = field(packed, ';', 7).toInt();
  repNote = field(packed, ';', 8);
  reportDirty = true;
}

void drawTile(int x, int y, int w, const String &val, const String &label, uint16_t c) {
  tft.drawRoundRect(x, y, w, 52, 6, C_BTN);
  tft.setTextColor(c, C_BG);
  printCentered(val, x + w / 2, y + 8, 3);
  tft.setTextColor(C_PAUSED, C_BG);
  printCentered(label, x + w / 2, y + 38, 1);
}

void drawReportFrame() {
  drawPageHeader("Gun sonu", C_BREAK);
  tft.setTextColor(ILI9341_BLACK, C_BREAK);
  tft.setTextSize(1);
  tft.setCursor(320 - 8 - repDate.length() * 6, 12);
  tft.print(repDate);
  reportAnim = 0;
}

// kutucuklar sirayla belirir (her 90 ms'de bir), en son yorum yazilir
void stepReport() {
  if (reportAnim > 7 || millis() - reportAnimAt < 90) return;
  reportAnimAt = millis();
  switch (reportAnim) {
    case 0: drawTile(8, 38, 96, String(repPomo), "pomodoro", C_WORK); break;
    case 1: drawTile(112, 38, 96, String(repMin), "odak dakika", C_BREAK); break;
    case 2: drawTile(216, 38, 96, String(repStreak), "gun seri", C_IDLE); break;
    case 3: drawTile(8, 96, 96, String(repAway), "masadan kalkma", C_TEXT); break;
    case 4: drawTile(112, 96, 96, String(repPhone), "telefon", repPhone > 2 ? ILI9341_RED : C_TEXT); break;
    case 5: drawTile(216, 96, 96, String(repGaveUp), "yarim kalan", repGaveUp ? ILI9341_RED : C_TEXT); break;
    case 6:
      tft.setTextColor(repCo2 >= CO2_HIGH ? ILI9341_RED : C_PAUSED, C_BG);
      tft.setTextSize(1);
      tft.setCursor(8, 156);
      tft.print("En yuksek eCO2: " + String(repCo2) + " ppm");
      break;
    case 7: {
      String l[3];
      int n = wrapText(repNote, 18, l, 3);  // kelime bolmeden 3 satir (GERI dugmesinin solu)
      tft.setTextColor(ILI9341_YELLOW, C_BG);
      tft.setTextSize(2);
      for (int i = 0; i < n; i++) { tft.setCursor(8, 172 + i * 20); tft.print(padRight(l[i], 18)); }
      drawButton(BTN_P_BACK, "GERI", C_BTN);
      break;
    }
  }
  reportAnim++;
}

void pageTap(int x, int y) {
  if (inBtn(BTN_P_BACK, x, y)) pageClose();
}

// ---------- kelime sarma ----------
// Metni kelimeleri bolmeden en fazla perLine karakterlik satirlara ayirir; sigmayan son satir "..." ile biter.
int wrapText(const String &text, int perLine, String *out, int maxLines) {
  int n = 0;
  String line, word;
  String t = text + " ";
  for (unsigned int i = 0; i < t.length(); i++) {
    char c = t[i];
    if (c != ' ' && c != '\n') { word += c; continue; }
    while ((int)word.length() > perLine) {  // tek basina sigmayan uzun kelime: bol
      if (line.length()) { if (n < maxLines) out[n] = line; n++; line = ""; }
      if (n < maxLines) out[n] = word.substring(0, perLine);
      n++;
      word = word.substring(perLine);
    }
    if (word.length()) {
      if (line.length() && (int)(line.length() + 1 + word.length()) > perLine) {
        if (n < maxLines) out[n] = line;
        n++;
        line = word;
      } else {
        line += (line.length() ? " " : "") + word;
      }
      word = "";
    }
    if (c == '\n' && line.length()) { if (n < maxLines) out[n] = line; n++; line = ""; }
  }
  if (line.length()) { if (n < maxLines) out[n] = line; n++; }
  if (n > maxLines) {  // tasti: son satiri "..." ile bitir
    String &l = out[maxLines - 1];
    if ((int)l.length() > perLine - 3) l = l.substring(0, perLine - 3);
    l += "...";
    n = maxLines;
  }
  return n;
}

// ---------- tam ekran mesaj (uzun cevaplar) ----------
// message("happy", "Uzun bir cevap ...", 12): basliktaki renk yuz ifadesine gore; dokununca kapanir.
String msgText;
int msgExpr = E_HAPPY;
unsigned long msgUntil = 0;
bool msgDirty = true;

void messageCmd(String face, String text, int sec) {
  wakeUp(false);
  int e = exprFromName(face);
  msgExpr = e >= 0 ? e : E_HAPPY;
  msgText = text;
  msgUntil = millis() + (unsigned long)constrain(sec, 3, 120) * 1000;
  msgDirty = true;
  playSound(exprSound(msgExpr));
}

uint16_t exprColor(int e) {
  switch (e) {
    case E_ANGRY: return ILI9341_RED;
    case E_SAD: return 0x5AFF;
    case E_RELAX: case E_SLEEPY: return C_BREAK;
    case E_FOCUS: return C_WORK;
    default: return C_IDLE;
  }
}

void drawMessagePage() {
  drawPageHeader("Odi diyor ki", exprColor(msgExpr));
  // kisa metin buyuk yazilir; sigmazsa 2 boyuta duser (26 karakter x 9 satir)
  String lines[9];
  int size = 3, per = 17, maxL = 5;
  int n = wrapText(msgText, per, lines, 9);
  if (n > maxL) { size = 2; per = 26; maxL = 9; n = wrapText(msgText, per, lines, maxL); }
  int lh = size * 8 + (size == 3 ? 10 : 4);
  int top = 34 + max(0, (204 - n * lh) / 2);
  tft.setTextColor(C_TEXT, C_BG);
  for (int i = 0; i < n; i++) printCentered(lines[i], 160, top + i * lh, size);
}
