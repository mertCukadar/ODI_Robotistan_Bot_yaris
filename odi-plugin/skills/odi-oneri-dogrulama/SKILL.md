---
name: odi-oneri-dogrulama
description: Odi verisine dayanan bir oneriyi kullaniciya sunmadan once kontrol eder - dayanak veri var mi, yeterli mi, taze mi, iddia veriyi asiyor mu, oneri Odi'nin araclariyla yapilabilir mi. Diger Odi skill'leri bir oneri urettiginde (ne yapmaliyim, ne degistirmeliyim, cozum oner) son adim olarak kullan. Kullanici "bu oneri dogru mu", "emin misin", "bunu hangi veriye dayanarak soyluyorsun", "kesin nedeni bu mu" dediginde de kullan.
---

# Oneri dogrulama

Katalog: **S13 Recommendation Validation**

Amac: bir oneri taslagini eldeki veriyle karsilastirip **onayla, duzelt ya da
belirsizlik uyarisi ekle**. Bu skill yeni analiz yapmaz; baska bir skill'in
(odi-ortam, odi-odak-analizi, odi-mola, odi-verim-oruntusu, odi-gun-sonu)
urettigi oneriyi denetler.

## Girdiler

- Oneri taslagi (tek cumle) ve dayandigi bulgular.
- Bulgunun kaynagi: `odi_durum.sensors`, `odi_gecmis.summary` ya da `events`.
- Gerekirse tazelik icin bir kez daha `odi_durum`.

## Kontrol listesi

Her maddeyi sirayla isaretle:

| # | Soru | Basarisizsa |
|---|---|---|
| 1 | Dayanak veri var mi? (`null` degil, kayit bos degil) | Oneriyi dusur, "veri yok" de |
| 2 | Veri gecerli mi? (`eco2` tam 400 = sensor isiniyor; `present` null = goz kapali) | "Olcum henuz guvenilir degil" ekle |
| 3 | Yeterli mi? (oruntu icin 4+ gun; tek gun/tek seans genelleme yapmaz) | "Veri az" uyarisi ekle ya da genellemeyi sil |
| 4 | Iddia veriyi asiyor mu? ("yuzunden", "neden", "kesin", "kanitliyor") | Iliski diline cevir: "eslik ediyor", "olabilir" |
| 5 | Olmayan bir sensore mi dayaniyor? (gurultu, lux, gercek CO2, oturum puani) | O kismi cikar, eksigi soyle |
| 6 | Teshis var mi? (dikkat, duygu, yorgunluk, saglik) | Gozlem diline cevir |
| 7 | Yapilabilir mi? Odi'nin araciyla ya da kullanicinin kendisiyle mi? | Arac yoksa "Odi bunu yapamaz" de |
| 8 | Odi zaten yapiyor mu? (su/esneme, telefona kizma, 1000 ppm uyarisi, masadan kalkinca durma) | Tekrari cikar |
| 9 | Ekranda gosterilecekse 26 karakter ve Turkce harfsiz mi? | Kisalt |

## Karar

| Sonuc | Ne zaman | Kullaniciya |
|---|---|---|
| **Onay** | 1-9 gecti | Oneriyi oldugu gibi ver |
| **Duzeltme** | 4, 5, 6, 8 ya da 9 tuttu | Duzeltilmis oneriyi ver |
| **Belirsizlik** | 2 ya da 3 tuttu | Oneriyi "veri az" notuyla ver |
| **Red** | 1 ya da 7 tuttu | Oneri verme; neyin eksik oldugunu soyle, gerekirse odi-netlestirme |

## Cikti bicimi

Kullaniciya kontrol listesini gosterme. Sadece sonucu ver; duzeltme ya da
belirsizlik varsa tek cumlelik not ekle:

```
Oneri: Calisirken pencereyi 5 dk aralik birak.
Dayanak: bugun hava 2 kez 1000 ppm'i gecti (en yuksek 1180).
Not: bu tek gunun olcumu; yarida birakmalarla iliskisini soyleyemem.
```

Kullanici "neden boyle dedin" ya da demo modunda gerekce isterse
`odi-karar-aciklama` ile karar listesini ac.

## Ornek

Taslak: "Dusuk isik yuzunden odaklanamadin, lamba al."
- 4 tuttu (yuzunden), 6 tuttu (odaklanamadin), 3 tuttu (tek gun).
- Duzeltilmis: "Bugun 2 kez karanlik uyarisi oldu; calisirken lambayi acmayi
  deneyebilirsin. Odagina etkisini bu veriden soyleyemem."

## Sinirlar

- Kendi basina yeni oneri uretme; sadece denetle.
- Dogrulamayi atlamak icin "Odi boyle olctu" diye sorumlulugu sensore atma;
  sensorun sinirini da soyle.
