// Apocal maskot yuzu: iki goz + agiz, ifadeye gore cizilir.
// Tum olculer s (yuzde olcek) ile carpilir: s=100 tam ekran, s=50 kucuk.
#pragma once
#include <Adafruit_GFX.h>

enum Expr { E_NEUTRAL, E_HAPPY, E_ANGRY, E_SLEEPY, E_FOCUS, E_RELAX, E_SURPRISE, E_SAD, E_COUNT };

static const char *EXPR_NAMES[E_COUNT] = {
  "neutral", "happy", "angry", "sleepy", "focus", "relax", "surprise", "sad"};

#define F_BG     0x0000
#define F_EYE    0x07FF  // camgobegi
#define F_ANGRY  0xF8A2  // kirmizi
#define F_SAD    0x5D7F  // acik mavi
#define F_SPARK  0xFFE0  // sari
#define F_MOUTH  0xFFFF

// Cizim dogrudan ekrana ya da ekran disi bir tuvale (GFXcanvas16) yapilabilir.
// Tuvale cizip tek seferde ekrana basmak titremeyi tamamen onler.
//   open: goz acikligi 0-100 (kirpma animasyonu), look: gozlerin yatay kaymasi (-12..12)
class Face {
 public:
  Face(Adafruit_GFX *target) : gp(target) {}

  int cx = 160, cy = 96, s = 100;
  int wink = 0;       // 0: iki goz birlikte; -1/1: kapaklar sadece sol/sag gozde (goz kirpma sakasi)
  int animPhase = 0;  // 0-3: isiltilarin yanip sonmesi, uykudaki zZ'nin suzulmesi

  void setTarget(Adafruit_GFX *target) { gp = target; }
  void place(int x, int y, int scale) { cx = x; cy = y; s = scale; }

  // Yuz kutusu ve goz kutusu (hedef koordinatlarinda)
  int boxX() const { return cx - sc(140); }
  int boxY() const { return cy - sc(78); }
  int boxW() const { return sc(280); }
  int boxH() const { return sc(164); }
  int eyeX() const { return cx - sc(112); }
  int eyeY() const { return cy - sc(62); }
  int eyeW() const { return sc(224); }
  int eyeH() const { return sc(76); }

  // Butun yuz kutusunu silip yeniden ciz
  void draw(Expr e, int open, int look) {
    gp->fillRect(boxX(), boxY(), boxW(), boxH(), F_BG);
    drawEyes(e, open, look, false);
    drawMouth(e);
    drawExtras(e);
  }

  // Sadece gozler (kirpma / etrafa bakma)
  void redrawEyes(Expr e, int open, int look) {
    drawEyes(e, open, look, true);
    drawExtras(e);  // ter damlasi / zZ goz kutusuna tasiyor, silinmesin
  }

  static bool canBlink(Expr e) { return e != E_HAPPY && e != E_RELAX && e != E_SLEEPY; }

 private:
  Adafruit_GFX *gp;
  int sc(int v) const { return v * s / 100; }

  uint16_t eyeColor(Expr e) const {
    if (e == E_ANGRY) return F_ANGRY;
    if (e == E_SAD) return F_SAD;
    return F_EYE;
  }

  void drawEyes(Expr e, int open, int look, bool clear) {
    Adafruit_GFX &g = *gp;
    int ey = cy - sc(22);
    if (clear) g.fillRect(eyeX(), eyeY(), eyeW(), eyeH(), F_BG);
    uint16_t c = eyeColor(e);
    int w = sc(46), h = sc(58), r = sc(14);
    for (int side = -1; side <= 1; side += 2) {
      int ex = cx + side * sc(62) + sc(look);
      drawEye(e, side, ex, ey, w, h, r, c);
      if (open < 100 && canBlink(e) && (wink == 0 || wink == side)) {  // goz kapagi: ortada bir bant birak, ust/altini sil
        int band = max(sc(6), h * open / 100);
        int top = ey - h / 2 - sc(4), bottom = ey + h / 2 + sc(4);
        g.fillRect(ex - w / 2 - sc(6), top, w + sc(12), (ey - band / 2) - top, F_BG);
        g.fillRect(ex - w / 2 - sc(6), ey + band / 2, w + sc(12), bottom - (ey + band / 2), F_BG);
      }
    }
  }

  void drawEye(Expr e, int side, int ex, int ey, int w, int h, int r, uint16_t c) {
    Adafruit_GFX &g = *gp;
    {
      switch (e) {
        case E_HAPPY:
        case E_RELAX: {  // ^ ^ seklinde kapali mutlu goz
          int R = sc(e == E_HAPPY ? 25 : 22);
          g.fillCircle(ex, ey + sc(8), R, c);
          g.fillCircle(ex, ey + sc(8) + sc(11), R, F_BG);
          break;
        }
        case E_SLEEPY:   // asagida ince cizgi
          g.fillRoundRect(ex - w / 2, ey + sc(12), w, sc(8), sc(4), c);
          break;
        case E_SURPRISE: // kocaman yuvarlak
          g.fillCircle(ex, ey, sc(30), c);
          break;
        case E_FOCUS:    // sakin, kararli: duz (egik degil) yari kapali goz kapagi + parilti
          g.fillRoundRect(ex - w / 2, ey - h / 2, w, h, r, c);
          g.fillRect(ex - w / 2 - 1, ey - h / 2 - 1, w + 2, sc(22), F_BG);
          g.fillCircle(ex - sc(10), ey + sc(4), max(1, sc(5)), F_MOUTH);  // beyaz parilti
          break;
        case E_ANGRY: {  // ic ust kose kesik: kaslar catik
          g.fillRoundRect(ex - w / 2, ey - h / 2, w, h, r, c);
          int inner = side < 0 ? ex + w / 2 + 2 : ex - w / 2 - 2;
          int outer = side < 0 ? ex - w / 2 - 2 : ex + w / 2 + 2;
          g.fillTriangle(outer, ey - h / 2 - 2, inner, ey - h / 2 - 2, inner, ey - h / 2 + sc(28), F_BG);
          break;
        }
        case E_SAD: {    // dis ust kose kesik: dusuk goz
          g.fillRoundRect(ex - w / 2, ey - h / 2 + sc(6), w, h - sc(6), r, c);
          int inner = side < 0 ? ex + w / 2 + 2 : ex - w / 2 - 2;
          int outer = side < 0 ? ex - w / 2 - 2 : ex + w / 2 + 2;
          g.fillTriangle(inner, ey - h / 2, outer, ey - h / 2, outer, ey - h / 2 + sc(26), F_BG);
          break;
        }
        default:         // normal yuvarlatilmis dikdortgen
          g.fillRoundRect(ex - w / 2, ey - h / 2, w, h, r, c);
      }
    }
  }

  // Alt yarisi gorunen halka (gulumseme) ya da ust yarisi (surat asma)
  void arc(int x, int y, int R, int t, bool smile, uint16_t c) {
    Adafruit_GFX &g = *gp;
    g.fillCircle(x, y, R, c);
    g.fillCircle(x, y, R - t, F_BG);
    if (smile) g.fillRect(x - R - 1, y - R - 1, 2 * R + 3, R + 1, F_BG);
    else       g.fillRect(x - R - 1, y + 1, 2 * R + 3, R + 1, F_BG);
  }

  void drawMouth(Expr e) {
    Adafruit_GFX &g = *gp;
    int my = cy + sc(40);
    uint16_t c = F_MOUTH;
    switch (e) {
      case E_HAPPY:  // acik kocaman gulus (yarim daire)
        g.fillCircle(cx, my - sc(10), sc(30), c);
        g.fillRect(cx - sc(31), my - sc(10) - sc(31), sc(62), sc(31), F_BG);
        g.fillCircle(cx, my + sc(10), sc(11), F_ANGRY);  // dil
        break;
      case E_RELAX:
        arc(cx, my - sc(10), sc(18), max(2, sc(5)), true, c);
        break;
      case E_ANGRY:
        arc(cx, my + sc(16), sc(22), max(2, sc(6)), false, c);
        break;
      case E_SAD:
        arc(cx, my + sc(14), sc(16), max(2, sc(5)), false, c);
        break;
      case E_SURPRISE:
        g.fillCircle(cx, my + sc(2), sc(14), c);
        g.fillCircle(cx, my + sc(2), sc(8), F_BG);
        break;
      case E_FOCUS:    // hafif, kararli gulumseme
        arc(cx, my - sc(14), sc(14), max(2, sc(5)), true, c);
        break;
      case E_SLEEPY:
        g.fillRoundRect(cx - sc(16), my, sc(32), max(2, sc(6)), sc(3), c);
        break;
      default:
        arc(cx, my - sc(12), sc(20), max(2, sc(6)), true, c);
    }
  }

  void spark(int x, int y, int r) {
    Adafruit_GFX &g = *gp;
    g.drawFastHLine(x - r, y, 2 * r + 1, F_SPARK);
    g.drawFastVLine(x, y - r, 2 * r + 1, F_SPARK);
    g.drawLine(x - r / 2, y - r / 2, x + r / 2, y + r / 2, F_SPARK);
    g.drawLine(x - r / 2, y + r / 2, x + r / 2, y - r / 2, F_SPARK);
  }

  void drawExtras(Expr e) {
    Adafruit_GFX &g = *gp;
    if (e == E_HAPPY) {  // isiltilar sirayla buyuyup kuculur (animPhase)
      static const int big[4] = {10, 7, 4, 7}, small[4] = {4, 7, 9, 7};
      int b = big[animPhase & 3], m = small[animPhase & 3];
      spark(cx - sc(122), cy - sc(52), sc(b));
      spark(cx + sc(122), cy - sc(52), sc(m));
      spark(cx - sc(112), cy + sc(36), sc(m));
      spark(cx + sc(112), cy + sc(36), sc(b));
    } else if (e == E_SLEEPY) {  // z, Z yukari suzulur (animPhase)
      int up = sc((animPhase & 3) * 3);
      g.setTextColor(F_EYE);
      g.setTextSize(max(1, sc(2)));
      g.setCursor(cx + sc(92), cy - sc(50) - up); g.print("z");
      g.setTextSize(max(1, sc(3)));
      g.setCursor(cx + sc(108), cy - sc(64) - up); g.print("Z");
    } else if (e == E_ANGRY) {  // ofke isareti
      int x = cx + sc(118), y = cy - sc(58), r = sc(9);
      g.drawLine(x - r, y - r / 3, x - r / 3, y - r / 3, F_ANGRY);
      g.drawLine(x - r / 3, y - r / 3, x - r / 3, y - r, F_ANGRY);
      g.drawLine(x + r, y + r / 3, x + r / 3, y + r / 3, F_ANGRY);
      g.drawLine(x + r / 3, y + r / 3, x + r / 3, y + r, F_ANGRY);
    } else if (e == E_SAD) {    // ter damlasi
      int x = cx + sc(104), y = cy - sc(30);
      g.fillCircle(x, y + sc(8), sc(7), F_SAD);
      g.fillTriangle(x - sc(6), y + sc(5), x + sc(6), y + sc(5), x, y - sc(8), F_SAD);
    }
  }
};
