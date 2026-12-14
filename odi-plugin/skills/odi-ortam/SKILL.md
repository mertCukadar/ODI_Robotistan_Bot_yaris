---
name: odi-ortam
description: Odi robotunun sensorlerinden calisma ortamini yorumlar - hava kalitesi (eCO2/TVOC), sicaklik, nem ve isik. Kullanici ortamin, havanin, odanin durumunu sordugunda ya da "oksijen", "hava nasil", "pencere acayim mi", "oda cok mu sicak", "isik yeterli mi" dediginde kullan.
---

# Ortam yorumu

`odi_durum` ile sensorleri oku, sayilari kullanicinin anlayacagi bir yoruma ve
tek bir somut oneriye cevir. Sonra yorumu Odi'nin ekraninda da goster.

## Sensorler ve esikler

`sensors` alani:

| Alan | Birim | Iyi | Dikkat | Kotu |
|---|---|---|---|---|
| `eco2` | ppm (tahmini CO2) | < 800 | 800-1200 | > 1200: havalandir |
| `tvoc` | ppb (ucucu gazlar) | < 220 | 220-660 | > 660 |
| `temp` | C | 20-24 | 18-20 ya da 24-27 | < 18 ya da > 27 |
| `hum` | % | 40-60 | 30-40 ya da 60-70 | < 30 ya da > 70 |
| `light` | 0-1023 (ham) | > 60 | 15-60 | < 15: karanlik |

Bilmen gerekenler:
- CCS811 gercek CO2 olcmez, ucucu gazlardan **tahmin** eder. "Oksijen olcuyor"
  deme; "hava kalitesi" de.
- Sensor her acilista ~20 dk isinir. `eco2` tam 400 ise henuz isinmamistir;
  bunu soyle, yorum yapma.
- `light` ham deger; oda lambasi acikken 30-200 arasi normal. Karsilastirma
  icin kullan, mutlak lux degil.
- Deger `null` ise o sensor okunamiyor: bunu belirt.

## Cevap bicimi

1. Tek cumlelik genel durum: "Hava biraz agirlasmis, sicaklik iyi."
2. Gerekirse tek oneri: "5 dk pencereyi ac." / "Lambayi yak, goz yorulmasin."
3. Odi'de goster (26 karakter, Turkce harfsiz):
   - iyi: `odi_goster("Hava harika: 620 ppm", yuz="happy")`
   - dikkat: `odi_goster("Hava agirlasti: 950", yuz="neutral")`
   - kotu: `odi_goster("Havalandir! 1400 ppm", yuz="sad")`
   - karanlik: `odi_goster("Isigi ac, karanlik!", yuz="sleepy")`

Gecmise dair soru ("bugun hava kac kez kotulesti?") gelirse `odi_gecmis`
kullan (`hava_uyarisi`, `en_yuksek_eco2`).
