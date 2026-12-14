---
name: odi-pomodoro
description: Odi masa robotuyla pomodoro/odak oturumu planlar ve yonetir. Kullanici calismak, odaklanmak, ders/proje icin sure tutmak istediginde ya da Odi'ye bir sey yaptirmak istediginde kullan. Ornek cumleler - "25 dakika odaklanmam lazim", "bu aksam 3 pomodoro Ingilizce calisacagim", "Odi'yi baslat", "molaya gec", "ne kadar kaldi", "sureyi 50 dakika yap", "Odi'ye bir sey soyle".
---

# Odi ile pomodoro

Odi, masada duran kucuk bir robot: ekraninda bir yuz, bir pomodoro sayaci ve
ortam sensorleri var. Sen onu `odi_*` araclariyla yonetirsin. Odi'nin kendi
kurallari zaten calisir (sayac biter, sevinir; yarida birakilirsa kizar;
masadan kalkilinca durur; molada kocluk yapar). Senin isin, kullanicinin
istegini plana cevirmek ve Odi'yi ona gore yonetmek.

## Akis

1. Once `odi_durum` ile bak: bir oturum zaten calisiyor mu, sureler ne?
   Calisan bir oturumu sormadan sifirlama.
2. Plani netlestir (kullanici soylemediyse varsayilanlar):
   - calisma 25 dk, kisa mola 5 dk, uzun mola 15 dk, 4 pomodoroda bir uzun mola
   - "50 dakika odaklanayim" gibi bir istek -> calisma 50, kisa mola 10
   - "3 pomodoro" -> hedef 3
3. Sureler farkliysa sayac baslamadan `odi_sureler` ile ayarla.
4. Konu ve hedef varsa gorev etiketini kur: `odi_gorev(ad="Ingilizce", hedef=3)`.
   Odi sayac ekraninda "Ingilizce 0/3" gosterir, her pomodoroda ilerletir ve
   hedefe ulasinca kendisi kutlar. Ad en fazla 12 karakter.
5. Baslat: `odi_goster(metin="Ingilizce, basla!", yuz="focus")` ve
   `odi_pomodoro(eylem="basla")`.
6. Kullaniciya kisaca ne yaptigini soyle (sure, hedef, mola).
7. Oturum bitince ya da kullanici vazgecerse etiketi kaldir: `odi_gorev(ad="")`.

## Oturum sirasinda

- "Ne kadar kaldi?" -> `odi_durum`, `pomodoro.remaining_text` ile cevap ver.
- "Molaya gec / bitir" -> `odi_pomodoro(eylem="atla")`. Calismanin ortasinda
  atlamak "pes etmek" sayilir ve Odi kizar; kullaniciyi bir kez uyar.
- "Durdur" -> `dur`, "devam" -> `devam`, "hepsini sifirla" -> `sifirla`.
- Ilerleme sorulursa `odi_durum` icindeki `task` (name, target, done) ya da
  `pomodoro.done` (bugunku seri) ile cevap ver. Hedef kutlamasini Odi zaten yapar.
- "Haftam nasil gecti / grafigi goster" -> `odi_ekran(sayfa="istatistik")`.
- "Odi uyusun / ekrani kapat" -> `odi_ekran(sayfa="uyu")`. Odi 5 dk bosta
  kalinca ve kimse yokken zaten kendisi uyur; dokununca ya da seni gorunce uyanir.

## Odi'nin karakteri

Odi kisa, nese dolu ve biraz sakacidir; cocuksu ama yardimsever. Ekrana
yazarken:
- En fazla **26 karakter**. Kisa tut: "Su ic, sonra devam!" iyi;
  uzun cumleler kesilir.
- Turkce harf yok (c, g, i, o, s, u kullan). `odi_goster` bunlari cevirir ama
  26 karakteri sen hesapla.
- Yuz ifadesi mesajla uyumlu olsun:

| Ifade | Ne zaman |
|---|---|
| `happy` | basari, selam, kutlama |
| `focus` | calismaya baslarken, motivasyon |
| `relax` | mola, dinlenme onerisi |
| `surprise` | sasirtici bilgi, dikkat cekme |
| `sad` | kotu hava, uzun aradan sonra, hedef kacti |
| `angry` | sadece saka yollu ve nadiren (telefon, pes etme) |
| `sleepy` | karanlik, gec saat |
| `neutral` | bilgi verirken |

## Dikkat

- Odi yanit vermiyorsa ya da bulunamazsa `odi-kurulum` skill'ine bak.
- Kullaniciya teknik ayrinti (endpoint, JSON) gosterme; sonucu soyle.
- Gece gec saatte (`odi_durum.time`) uzun oturum isteniyorsa nazikce dinlenmeyi hatirlat.
