---
name: odi-seriler
description: Kullanicinin Plan Defteri'ndeki gunluk aliskanlik serilerini (Seriler - ornek Ingilizce 5 gun) Odi'nin ekraninda gosterir ve bugun yapilan seriyi isaretler. "Odi, seriler", "serilerim", "serilerimi goster", "Ingilizce serisini yaptim", "bugunku Ingilizce serisine tik at", "seriyi geri al", "hangi serim tehlikede" gibi isteklerde kullan. Tek seferlik yapilacak isler (gorevler) icin odi-gorevler kullanilir.
---

# Seriler

Plan Defteri'nde iki ayri liste var: **gorevler** (bir kez yapilip biten isler,
odi-gorevler) ve **seriler** (her gun tekrar eden aliskanliklar, bu skill). Seride
her gun bir kez "yaptim" isareti konur; arka arkaya gunler seriyi uzatir.

## 1. Serileri goster ("Odi, seriler")

1. `list_topics` ile serileri al. Her seride: `name`, `currentStreak` (gun),
   `doneToday`, `atRisk` (bugun yapilmazsa seri kirilacak).
2. Odi'nin listesi sayfasina yolla:
   ```
   odi_gorevler(gorevler=["+Ingilizce 5 gun", "Kitap 2 gun !"], baslik="Serilerim")
   ```
   - Bugun yapilanlarin basina `+` koy (ekranda ustu cizili gorunur).
   - `atRisk` olanlarin sonuna ` !` ekle; bunlari listenin ustune al.
   - Seri sayisina gore sirala (en uzun ustte), en fazla 7 satir.
3. Kisa ozet: "3 seri: Ingilizce 5 gun tamam, Kitap bugun bekliyor."

Not: Odi'de liste sayfasi tektir. Seriler gosterilince "Odi, gorevlerim" ayni
sayfayi acar; kullanici gorevleri isterse odi-gorevler ile tekrar yollanir.

## 2. Seriyi isaretle ("Ingilizce serisini yaptim")

1. `list_topics` ile serileri al, kullanicinin sozunu seri adiyla eslestir
   (ses tanima bozabilir: "ingilize" -> "Ingilizce").
   - **Tek eslesme:** `check_in_topic(topic=<ad>)`. Kullanici ne yaptigini
     soylediyse ("20 kelime calistim") kisa `note` ekle.
   - **Zaten bugun isaretli:** tekrar isaretleme; "Bugun zaten tamam" de.
   - **Birden fazla ya da hic eslesme yok:** isaretleme, adaylari sor.
   - "Dun yaptim" denirse `date="yesterday"`; ileri tarih yok.
   - "Geri al", "yapmadim" denirse `uncheck_topic`.
   - Seri olusturma ya da silme yok; kullanici isterse Plan Defteri'nden yapsin.
2. Listeyi tazele (adim 1.2) ki Odi'de ustu cizili gorunsun.
3. Kutla: "Ingilizce 6. gun! Seri buyuyor." Yeni rekorsa (`currentStreak` =
   `longestStreak`) bunu soyle.

## Sinirlar

- Seri sayilarini uydurma; yalnizca `list_topics` sonucunu kullan.
- Kirilan seri icin sucluluk dili kullanma: "Yeniden baslayalim" yeter.
- Ekranda Turkce harf yok, satir basina ~23 karakter.
