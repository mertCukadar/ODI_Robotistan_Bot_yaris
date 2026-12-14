// Hizli ILI9341: Adafruit kutuphanesi bu kartta (Zephyr) her pikseli ayri bir SPI cagrisiyla,
// gelen cevabi da okuyarak gonderiyor (olculen: 280x164 yuz karesi 239 ms). Bu sinif:
//   - pikselleri 16 bitlik cerceveler halinde, cevap okumadan, tek cagriyla yollar (spi_write)
//   - tuvalden yalnizca degisen satirlari basar (pushRows: satir ozeti karsilastirmasi)
//   - fillRect / cizgi / arka planli yaziyi da ayni hizli yoldan gecirir
// 16 bitlik yol basarisiz olursa otomatik olarak 8 bitlik blok yoluna doner.
#pragma once
#include <SPI.h>

// ZephyrSPI'nin korumali alanlarina (aygit + 16 bit ayari) erisim
struct SpiAccess : public arduino::ZephyrSPI {
  static const struct device *dev(arduino::ZephyrSPI &s) { return static_cast<SpiAccess &>(s).spi_dev; }
  static const struct spi_config *cfg16(arduino::ZephyrSPI &s) { return &static_cast<SpiAccess &>(s).config16; }
};

class FastTFT : public Adafruit_ILI9341 {
 public:
  using Adafruit_ILI9341::Adafruit_ILI9341;

  static const int CHUNK = 4096;        // 8 bit yedek yol tamponu (bayt)
  static const int FILL_PX = 1024;      // dolgu tamponu (piksel)
  bool fast16 = true;                   // 16 bit yol calisiyor mu

  // Ekran SPI islemi icindeyken (startWrite + setAddrWindow sonrasi) piksel yaz
  void write16(const uint16_t *p, uint32_t n) {
    if (!n) return;
    if (fast16) {
      struct spi_buf b = {.buf = (void *)p, .len = n * 2};
      struct spi_buf_set s = {.buffers = &b, .count = 1};
      if (spi_write(SpiAccess::dev(SPI), SpiAccess::cfg16(SPI), &s) == 0) return;
      fast16 = false;  // desteklenmiyor: bundan sonra 8 bit blok yolu
    }
    uint32_t k = 0;
    while (k < n) {
      int m = 0;
      while (k < n && m < CHUNK) { buf[m++] = p[k] >> 8; buf[m++] = p[k] & 0xFF; k++; }
      SPI.transfer(buf, m);
    }
  }

  // ekrana bellekteki RGB565 dikdortgeni bas (stride: kaynak satir genisligi, piksel)
  void blit(int16_t x, int16_t y, int16_t w, int16_t h, const uint16_t *src, int stride) {
    if (w <= 0 || h <= 0) return;
    startWrite();
    setAddrWindow(x, y, w, h);
    if (stride == w) write16(src, (uint32_t)w * h);
    else for (int r = 0; r < h; r++) write16(src + (long)r * stride, w);
    endWrite();
  }

  // Tuvalin [y0, y0+h) satirlarindan yalnizca son basistan beri degisenleri bas.
  // key: tuval + ekrandaki yeri; degisirse (yeni ekran) hepsi yeniden basilir.
  void pushRows(GFXcanvas16 *c, int16_t sx, int16_t sy, int y0, int h) {
    int W = c->width(), H = c->height();
    uint32_t key = (uint32_t)(uintptr_t)c ^ ((uint32_t)sx << 16) ^ (uint32_t)sy;
    if (key != hashKey || H > MAX_ROWS) { hashKey = key; for (int i = 0; i < MAX_ROWS; i++) rowHash[i] = 0xFFFFFFFF; }
    const uint16_t *b = c->getBuffer();
    int runStart = -1;
    for (int r = y0; r <= y0 + h; r++) {
      bool changed = false;
      if (r < y0 + h && r < H) {
        const uint16_t *p = b + (long)r * W;
        uint32_t hsh = 2166136261u;
        for (int i = 0; i < W; i++) hsh = (hsh ^ p[i]) * 16777619u;
        if (r >= MAX_ROWS || hsh != rowHash[r]) { changed = true; if (r < MAX_ROWS) rowHash[r] = hsh; }
      }
      if (changed && runStart < 0) runStart = r;
      if (!changed && runStart >= 0) {
        blit(sx, sy + runStart, W, r - runStart, b + (long)runStart * W, W);
        runStart = -1;
      }
    }
  }
  void forgetRows() { hashKey = 0; }

  void writeFillRect(int16_t x, int16_t y, int16_t w, int16_t h, uint16_t color) override {
    if (w < 0) { x += w + 1; w = -w; }
    if (h < 0) { y += h + 1; h = -h; }
    if (x < 0) { w += x; x = 0; }
    if (y < 0) { h += y; y = 0; }
    if (x + w > _width) w = _width - x;
    if (y + h > _height) h = _height - y;
    if (w <= 0 || h <= 0) return;
    setAddrWindow(x, y, w, h);
    if (!fillValid || color != fillColor) {
      for (int i = 0; i < FILL_PX; i++) fillBuf[i] = color;
      fillColor = color; fillValid = true;
    }
    uint32_t n = (uint32_t)w * h;
    while (n) { uint32_t m = min(n, (uint32_t)FILL_PX); write16(fillBuf, m); n -= m; }
  }
  void fillRect(int16_t x, int16_t y, int16_t w, int16_t h, uint16_t color) override {
    startWrite(); writeFillRect(x, y, w, h, color); endWrite();
  }
  void writeFastHLine(int16_t x, int16_t y, int16_t w, uint16_t color) override { writeFillRect(x, y, w, 1, color); }
  void writeFastVLine(int16_t x, int16_t y, int16_t h, uint16_t color) override { writeFillRect(x, y, 1, h, color); }
  void drawFastHLine(int16_t x, int16_t y, int16_t w, uint16_t color) override { fillRect(x, y, w, 1, color); }
  void drawFastVLine(int16_t x, int16_t y, int16_t h, uint16_t color) override { fillRect(x, y, 1, h, color); }

  // Arka plan renkli yazi (setTextColor(fg, bg)): karakteri kucuk bir tuvale cizip tek blokta bas.
  // Saydam yazi ya da ekrandan tasan karakter icin kutuphanenin kendi yolu kullanilir.
  size_t write(uint8_t c) override {
    if (gfxFont || textcolor == textbgcolor) return Adafruit_ILI9341::write(c);
    if (c == '\n') { cursor_x = 0; cursor_y += textsize_y * 8; return 1; }
    if (c == '\r') return 1;
    int w = 6 * textsize_x, h = 8 * textsize_y;
    if (wrap && cursor_x + w > _width) { cursor_x = 0; cursor_y += h; }
    if (!glyph || w > glyph->width() || h > glyph->height() || cursor_x < 0 || cursor_y < 0 ||
        cursor_x + w > _width || cursor_y + h > _height)
      return Adafruit_ILI9341::write(c);
    glyph->cp437(_cp437);
    glyph->drawChar(0, 0, c, textcolor, textbgcolor, textsize_x, textsize_y);
    blit(cursor_x, cursor_y, w, h, glyph->getBuffer(), glyph->width());
    cursor_x += w;
    return 1;
  }

  void initFast() {
    glyph = new (std::nothrow) GFXcanvas16(36, 48);  // en buyuk yazi boyu 6
    if (glyph && !glyph->getBuffer()) { delete glyph; glyph = nullptr; }
  }

 private:
  static const int MAX_ROWS = 170;
  uint8_t buf[CHUNK];
  uint16_t fillBuf[FILL_PX];
  uint16_t fillColor = 0;
  bool fillValid = false;
  uint32_t rowHash[MAX_ROWS];
  uint32_t hashKey = 0;
  GFXcanvas16 *glyph = nullptr;
};
