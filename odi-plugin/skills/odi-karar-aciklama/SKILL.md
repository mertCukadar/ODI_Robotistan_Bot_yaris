---
name: odi-karar-aciklama
description: Claude'un Odi ile ilgili bir istekte hangi skill'leri hangi sirayla sectigini, hangilerini neden disarida biraktigini ve hangi Odi araclarini cagirdigini kullaniciya anlasilir bicimde aciklar. "Neden bu skill'i sectin", "hangi skill'leri kullandin", "bu karari nasil verdin", "beceri secimini goster", "skill monitor", "demo modunu ac" gibi isteklerde kullan. Bir onerinin veriye dayanip dayanmadigi sorulursa odi-oneri-dogrulama kullanilir.
---

# Karar aciklama

Katalog: **S14 Decision Explanation**

Amac: secim kararini **gozlenebilir gerekceyle** aciklamak: hangi istek, hangi
skill'ler, hangi sira, hangi veri, neler elendi. Gizli ic akil yurutmeyi
dokmek degil, denetlenebilir bir karar kaydi vermek.

## Karar kaydi

Odi skill'lerinden biri calistiginda kafanda su kaydi tut (kullaniciya ancak
istenince goster):

```
Istek: "Bu aksam verimli calismak istiyorum"
Secilen: S01 odi-ortam -> S03 odi-pomodoro -> S11 (ekranda hedef)
Elenen: S08 odi-verim-oruntusu (gecmis istenmedi), S10 (hedef yeterince acik)
Araclar: odi_durum, odi_sureler, odi_gorev, odi_pomodoro
Veri durumu: eco2 gecerli, gecmis kullanilmadi
```

Katalog kodlari ve Odi karsiliklari:

| Kod | Skill | Odi'de |
|---|---|---|
| S01 | Ortam analizi | odi-ortam |
| S02 | Odak analizi | odi-odak-analizi |
| S03 | Seans planlama | odi-pomodoro |
| S04 | Mola yonetimi | odi-mola |
| S05 | Hafiza | `odi_gecmis` (odi-gun-sonu, odi-verim-oruntusu icinde) |
| S06 | Kisisel oneri | analiz skill'lerinin tek onerisi |
| S08 | Verim oruntusu | odi-verim-oruntusu |
| S10 | Netlestirme | odi-netlestirme |
| S11 | Bildirim | `odi_goster` / `odi_yuz` (sadece ekran) |
| S12 | Raporlama | odi-gun-sonu |
| S13 | Oneri dogrulama | odi-oneri-dogrulama |
| S14 | Karar aciklama | bu skill |

S07 ve S09 icin Odi'de arac yok; secilmeleri gerekirse bunu soyle.

## Adimlar

1. Aciklanacak karar bu sohbette var mi bak. Varsa onu kullan; **analizleri
   yeniden calistirma**.
2. Yoksa (yeni sohbet, onceki karar bilinmiyor): "Bu sohbette aciklayacagim
   bir secim yok" de. Uydurma bir gecmis karar anlatma.
3. Her secilen skill icin tek gerekce: istekteki hangi ifade ya da hangi veri.
4. Her elenen aday icin tek gerekce: neden gereksizdi ya da veri yoktu.
5. Sirayi oklarla goster (`->` ardisik, `+` paralel).

## Cikti bicimi

```
Istegin: "Bugun neden verimsizdim?"
Sectigim sira: S05 -> S02 -> S08 -> S13
| Skill | Neden |
|---|---|
| S05 gecmis | Bugunu ve son 7 gunu okumak icin |
| S02 odak analizi | "Verimsiz" bugunku kesintilere bakmayi gerektiriyor |
| S08 oruntu | Bugunu diger gunlerle kiyaslamak icin |
| S13 dogrulama | Oneri vermeden once veri yeterli mi diye |
Disarida biraktiklarim:
- S01 anlik ortam: soru bugunun tamamiyla ilgili, gecmis ortam uyarilari S08'de var
- S03 plan: yeni seans istemedin
Sonuc: 3 gun kayit var; oruntu icin erken dedim.
```

## Demo modu

Kullanici "demo modu", "skill secimini her seferinde goster" derse, bu
sohbet boyunca her Odi cevabinin basina tek satir ekle:

```
[Secim: S01 + S02 -> S06 -> S13 | elenen: S03, S12]
```

Kullanici kapatmasini isteyince birak. Bu tercih sohbetle sinirlidir,
kalici degildir.

## Sinirlar

- Teknik ayrintiyi (JSON, endpoint) gosterme; arac adi yeterli.
- Gerekceyi sonradan guzellestirme; gercekte hangi sira izlendiyse onu yaz.
- Odi'nin kendi kurallariyla (telefon, masadan kalkma, havalandirma uyarisi)
  verilen tepkiler Claude'un secimi degildir; sorulursa "bunu Odi kendi
  kuraliyla yapti" de.
