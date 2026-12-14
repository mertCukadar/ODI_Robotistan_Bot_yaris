---
name: odi-verim-oruntusu
description: Odi'nin birden cok gunluk kaydini karsilastirip tekrar eden olasi oruntuleri arar - hangi saatlerde daha cok pomodoro bitiyor, hava uyarisi olan gunlerde yarida birakma artiyor mu, telefon hangi gunlerde fazla. "Gecen haftanin oruntulerini cikar", "en verimli saatim hangisi", "hava kotu olunca daha mi az calisiyorum", "neden bazi gunler verimsizim", "son 3 gunu karsilastir" gibi isteklerde kullan. Tek gunun ozeti icin odi-gun-sonu kullanilir.
---

# Verimlilik oruntusu analizi

Katalog: **S08 Productivity Pattern Analysis** (gecmisi getirme adimi S05
Memory Management'i karsilar)

Amac: gunler arasinda **tekrar eden iliskileri** bulmak. Cikti olasi oruntudur;
neden-sonuc kaniti degildir.

## Girdiler

| Arac | Alan | Ne icin |
|---|---|---|
| `odi_durum()` | `time` | bugunun tarihi |
| `odi_gecmis(gun="YYYY-AA-GG")` | `summary.pomodoro`, `odak_dakika`, `yarida_birakilan` | gunluk cikti |
| | `summary.telefon_yakalandi`, `masadan_kalkma` | kesinti |
| | `summary.hava_uyarisi`, `karanlik_uyarisi`, `en_yuksek_eco2` | ortam |
| | `events`: `pomodoro_done.t`, `gave_up.t`, `alert.t` | saat dagilimi |

Odi'de kullanicinin oturum puani (verim puani) **yoktur**. "Verim" yerine
olculebilenleri kullan: biten pomodoro, odak dakikasi, yarida birakma orani.
Bunu kullaniciya bir kez soyle.

## Adimlar

1. Donemi belirle (varsayilan: son 7 gun). Her gun icin ayri
   `odi_gecmis` cagir. Tarihi `odi_durum.time`'dan hesapla.
2. `pomodoro + yarida_birakilan = 0` olan gunleri "kayit yok" say, disarida birak.
3. Gun basina tablo cikar: pomodoro, odak dk, yarida birakma orani,
   telefon, hava uyarisi.
4. Karsilastirmalar (yalniz yeterli veri varsa):
   - **Saat:** `pomodoro_done` olaylarini 2 saatlik dilimlere say. En cok
     biten dilim "en verimli saat" adayidir.
   - **Ortam:** hava uyarisi olan ve olmayan gunlerde ortalama yarida birakma
     oranini karsilastir. Isik icin `karanlik_uyarisi` ile ayni.
   - **Kesinti:** telefon sayisi yuksek gunlerle odak dakikasini yan yana koy.
5. Her bulguyu veri miktariyla birlikte yaz ve `odi-oneri-dogrulama`
   kontrolunden gecirmeden oneriye cevirme.

## Veri yeterliligi

| Kayitli gun | Ne soyleyebilirsin |
|---|---|
| 0 | "Bu donemde Odi ile calisma kaydi yok." Baska bir sey uretme. |
| 1 | Oruntu yok. "Tek gunden oruntu cikmaz, birkac gun daha calisalim." O gunun ozeti icin odi-gun-sonu. |
| 2-3 | Sadece sayilari yan yana ver; "henuz cok az gun, iliski demek icin erken" de. |
| 4-6 | "Olasi" oruntu; her cumleye gun sayisini ekle. |
| 7+ | Oruntu soylenebilir, yine "iliski", "eslik ediyor" dili. |

Bir karsilastirmanin iki tarafinda da en az 2 gun yoksa (ornek: hava
uyarisi olan tek gun) o karsilastirmayi yapma, "karsilastirma icin yeterli
gun yok" de.

## Cikti bicimi

```
Son 7 gun (5 gun kayit var)
| Gun | Pomodoro | Odak dk | Yarida | Telefon | Hava uyarisi |
|---|---|---|---|---|---|
| 17 Kas | 4 | 100 | 0 | 1 | 0 |
| ... |
Olasi oruntuler:
- En cok pomodoro 21-23 arasinda bitmis (5 gunun 4'unde).
- Hava uyarisi olan 2 gunde yarida birakma daha fazla; gun sayisi az,
  neden oldugunu soyleyemem.
Eksik: Odi'de oturum puani ve gurultu olcumu yok.
```

## Sinirlar

- "X yuzunden verimsizdin" deme. "X olan gunlerde Y daha cok goruldu" de.
- Tek gun ya da tek seanstan genel kural cikarma.
- Gurultu, lux ya da gercek CO2 olcumu yok; bunlari varmis gibi yorumlama.
  `eco2` CCS811 tahminidir.
- Psikolojik, saglik ya da kisilik yorumu yapma.
- Ham olay listesini gosterme; ozet tablo yeterli.
