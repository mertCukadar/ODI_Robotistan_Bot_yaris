---
name: odi-odak-analizi
description: Odi'nin gunluk defterinden tek bir gunun ya da oturumun calisma duzenini (kesintiler, masadan kalkmalar, telefon, yarida birakilan pomodorolar, en uzun kesintisiz seri) cikarir. Rapor degil, "nasil calistim" sorusunun analizi. "Son oturumda kac kez bolundum", "bugun ne kadar kesintisiz calistim", "cok mu kalkiyorum masadan", "telefona ne kadar takildim", "odaklanamiyorum" gibi isteklerde kullan. Gun ozeti icin odi-gun-sonu, gunler arasi karsilastirma icin odi-verim-oruntusu kullanilir.
---

# Odak analizi

Katalog: **S02 Focus Analysis**

Amac: calisma suresi, kesinti ve masada olma sinyallerinden **gozlemsel** bir
calisma duzeni ozeti cikarmak. Bu bir dikkat ya da duygu teshisi degildir;
Odi sadece kamerada gorunup gorunmedigini ve sayacin ne oldugunu bilir.

## Girdiler

| Arac | Alan | Ne icin |
|---|---|---|
| `odi_gecmis(gun)` | `summary.pomodoro`, `odak_dakika` | toplam calisma |
| | `summary.yarida_birakilan` | vazgecilen calismalar |
| | `summary.masadan_kalkma`, `masadan_uzak_dakika` | kalkmalar |
| | `summary.telefon_yakalandi` | telefon |
| | `events`: `pomodoro_done`, `gave_up`, `away`, `back`, `phone` | olaylarin saati ve sirasi |
| `odi_durum()` | `pomodoro.phase`, `running`, `done`, `present` | su an suren oturum |

Varsayilan gun `today`. "Son oturum" denirse bugunun son calisma blogunu al
(arasinda 30 dk'dan uzun bosluk olmayan olaylar bir oturum sayilir).

## Adimlar

1. `odi_gecmis` ile gunu al. Su an oturum suruyorsa `odi_durum` ile ekle.
2. Olaylari saat sirasina diz; `boot`, `wifi`, `wave`, `voice` olaylarini at.
3. Yalnizca **calisirken** olan kesintileri say:
   - `away` ve `working=true` -> masadan kalkma (donus: sonraki `back.away_sec`)
   - `phone` ve `working=true` -> telefon
   - `gave_up` -> yarida birakma (`after_sec` ile kacinci dakikada)
4. Sunlari hesapla:
   - kesintisiz seri: arka arkaya kesintisiz biten `pomodoro_done` sayisi (en uzunu)
   - pomodoro basina kesinti: calisma kesintisi / (pomodoro + yarida birakilan)
   - kesintilerin yogunlastigi saat dilimi (varsa)
5. Veri kontrolu (asagida) yap, sonra yaz.

## Cikti bicimi

```
Bugunku calisma duzenin (21:05-23:20)
| Gosterge | Deger |
|---|---|
| Tamamlanan pomodoro | 4 (100 dk) |
| Yarida birakilan | 1 (12. dakikada) |
| Calisirken masadan kalkma | 2 (toplam 6 dk) |
| Calisirken telefon | 3 |
| En uzun kesintisiz seri | 2 pomodoro |
Gozlem: kesintilerin cogu 22:30'dan sonra.
```

- Tek cumlelik bir gozlem yaz, yargilama. "Dikkatin dagildi" deme;
  "22:30'dan sonra 3 kesinti oldu" de.
- Kullanici oneri istediyse en fazla bir oneri ver ve once
  `odi-oneri-dogrulama` kontrolunden gecir.
- Istenirse Odi'de goster: `odi_goster("2 pomodoro kesintisiz!", yuz="happy")`.

## Basari ve uygunluk kontrolu

- Hic `pomodoro_done` ve `gave_up` yoksa: "Bu gun icin calisma kaydi yok."
  de, tablo uretme.
- Toplam 1 pomodoro ya da daha azsa: sayilari ver ama "tek oturumdan duzen
  cikarmak icin veri az" de.
- `away` olaylari yoksa iki ihtimali soyle: kalkilmamis olabilir ya da goz
  (kamera) programi kapali olabilir. Emin degilsen `odi_durum.present`
  alaninin `null` olup olmadigina bak.
- Telefon tespiti kucuk bir modelle yapilir, yanlis pozitif olabilir;
  sayi yuksekse bunu bir kez belirt.

## Sinirlar

- Dikkat, motivasyon, yorgunluk ya da duygu teshisi koyma.
- Kesinti ile ortam (hava, isik) arasinda neden-sonuc kurma; ortam sorulursa
  `odi-ortam`, gunler arasi iliski sorulursa `odi-verim-oruntusu`.
- Odi'nin kendi tepkilerini (telefona kizma, masadan kalkinca durma)
  tekrar etme; sen sadece sonucu yorumla.
- Kullaniciya ham olay listesi ya da JSON gosterme.
