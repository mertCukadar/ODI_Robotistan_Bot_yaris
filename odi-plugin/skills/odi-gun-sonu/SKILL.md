---
name: odi-gun-sonu
description: Odi robotunun gunluk defterinden gunun calisma ozetini cikarir ve isterse kullanicinin not uygulamasina kaydeder. "Gunu ozetle", "bugun ne kadar calistim", "kac pomodoro yaptim", "dun nasil gecti", "haftami degerlendir", "Odi'nin raporu" gibi isteklerde kullan.
---

# Gun sonu ozeti

## 1. Veriyi al

`odi_gecmis(gun="today")` (ya da `yesterday`, `YYYY-AA-GG`). Hafta icin her gun
icin ayri cagir.

`summary` alanlari:
- `pomodoro`, `odak_dakika`: tamamlanan calisma ve toplam odak suresi
- `yarida_birakilan`: 30 sn'den sonra vazgecilen calismalar
- `masadan_kalkma`, `masadan_uzak_dakika`: kamera seni goremedigi anlar
- `telefon_yakalandi`: calisirken (ya da molada) telefon goruldu
- `mola`: tamamlanan molalar
- `hava_uyarisi`, `karanlik_uyarisi`, `en_yuksek_eco2`
- `ilk_olay`, `son_olay`: gunun ilk ve son hareketi (saat)

`events` olay listesidir (`t` saat, `kind` tur). Saatleri gunun akisini
anlatmak icin kullan: "En verimli saat 21-23 arasi" gibi.

## 2. Ozeti yaz

Turkce, kisa ve samimi; Odi'nin agzindan degil, senin agzindan:

```
Bugun (22 Kasim)
- 4 pomodoro, 100 dk odak (21:10-23:40)
- 1 kez yarida biraktin, 2 kez telefona takildin
- Hava 1 kez agirlasti (en yuksek 1150 ppm)
Yarin icin: telefonu baska odaya birakmayi dene.
```

Kurallar:
- Sayilari abartma ya da yargilama; tek bir yapici oneri yeter.
- Hic olay yoksa: "Bugun Odi ile calisma kaydi yok." de.
- `boot` ve `wifi` olaylari teknik; ozete katma.

## 3. Odi'nin ekraninda goster

Bugun icin `odi_rapor()` cagir: Odi'nin ekraninda kutucuklarla gun sonu raporu acilir
(pomodoro, odak dk, seri, masadan kalkma, telefon, yarim kalan, en yuksek eCO2 ve kisa
bir yorum). Kullanici sola kaydirinca ya da GERI'ye basinca kapanir.

Gecmis bir gun soruldugunda rapor ekrani bugunu gosterir; o zaman yerine kisa mesaj ver:
- 3+ pomodoro: `odi_goster("Dun 4 pomodoro! Bravo", yuz="happy", saniye=6)`
- 0: `odi_goster("Yarin birlikte calisalim", yuz="relax")`

Kullanici robota sesle "Odi, gun sonu" ya da "Odi, rapor" derse ayni ekran Claude'a
gerek kalmadan acilir.

## 4. Kaydet (varsa)

Kullanicinin bagli bir not/gunluk araci varsa (ornegin Plan Defteri'nin
`write_daily_note` araci) ozeti oraya da yaz; baslik "Odi gun sonu" olsun.
Yoksa ya da emin degilsen sadece sohbette ver ve kaydetmek isteyip
istemedigini sor. Kisisel veri ya da sifre yazma.
