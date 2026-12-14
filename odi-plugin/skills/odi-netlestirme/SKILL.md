---
name: odi-netlestirme
description: Odi'ye yonelik belirsiz ya da eksik bir istekte, baska bir Odi skill'i calistirmadan once tek kisa netlestirme sorusu sorar. Hedefi ya da suresi olmayan plan istekleri, neyin kotu oldugu belli olmayan sikayetler, neye atif yaptigi belirsiz komutlar ve kaydi bulunmayan gunler icin kullan. Ornekler - "Odi, hic iyi degil", "bana bir plan yap", "dun daha iyiydi", "bugun nasildim", "biraz daha uzun yap", "bunu bir daha yapma", "gerektiginde haber ver", "beni daha iyi tani".
---

# Netlestirme ve diyalog

Katalog: **S10 Clarification & Dialogue**

Amac: eksik parametreyi tahmin edip yanlis islem baslatmak yerine **tek
kisa soru** sormak. Cevap gelince dogru skill yeniden secilir.

## Ne zaman

| Istek | Eksik | Soru ornegi |
|---|---|---|
| "Bana bir plan yap" | konu, sure ya da hedef | "Ne calisacaksin, kac pomodoro ya da kac dakika?" |
| "Biraz daha uzun yap" | calisma mi mola mi | "Calisma suresini mi, molayi mi uzatayim?" |
| "Bugun nasildim?" | olcut | "Calisma duzenine mi bakayim, odanin havasina mi?" |
| "Dun daha iyiydi" | neyin iyi oldugu | "Neyi kiyaslayalim: pomodoro sayisini mi, kesintileri mi?" |
| "Hic iyi degil" | konu | "Ne iyi degil: calisma mi, oda mi, Odi mi?" |
| "Bunu bir daha yapma" | "bunu" ne | "Hangisini kastediyorsun: az onceki mesaj mi, telefona kizmasi mi?" |
| "Gerektiginde haber ver" | kosul | "Neyi haber vereyim: mola zamanini mi, havayi mi?" |
| "Beni daha iyi tani" | veri ve izin | "Ne konuda: calisma saatlerin mi, sure tercihin mi?" |

Kayit yok durumu: bir analiz istendi ama `odi_gecmis` bos dondu
("dun neden odaklanamadim" ve dun kayit yok). Sonuc uydurma; "Dun icin Odi'de
kayit yok. Baska bir gune mi bakayim, yoksa dunu sen mi anlatirsin?" de.

## Adimlar

1. Istegi bir Odi skill'ine baglamaya calis. Tek bir makul anlam varsa
   netlestirme yapma, o skill'e gec (gereksiz soru da hatadir).
2. Iki ya da daha fazla anlam varsa ya da zorunlu bir parametre (sure,
   konu, gun) yoksa, tek soru sor. Mumkunse 2-3 secenek ver.
3. Gerekirse once `odi_durum` ile bak: suren bir oturum varsa "biraz daha
   uzun yap" buyuk ihtimalle o oturumdur; bunu soruya kat
   ("Su anki 25 dk'lik calismayi mi uzatayim?").
4. Cevap gelmeden sayaci baslatma, sureleri degistirme, ekrana yazma.
5. Cevap gelince uygun skill'i sec (odi-pomodoro, odi-mola, odi-ortam,
   odi-odak-analizi, odi-gun-sonu, odi-verim-oruntusu).

## Cikti bicimi

- Tek soru, en fazla bir cumle aciklama. Uzun anket yapma.
- Odi'nin ekranina yazmak istersen: `odi_goster("Ne calisalim?", yuz="surprise")`.
  Sesli komutla geldiyse bu iyi bir yoldur.

## Basari kontrolu

- Kullanicinin cevabi tek bir skill'e ve tum zorunlu parametrelere yol
  aciyorsa netlestirme basarilidir.
- Ikinci kez de belirsizse varsayilani oner ve onay iste:
  "25 dk calisma, 5 dk mola ile baslayalim mi?"

## Sinirlar

- Calisma problemi varsayma ("hic iyi degil" saglik ya da duygu da olabilir).
  Duygu ya da saglik konusunda yorum yapma; kullanici anlatmak isterse dinle.
- "Beni daha iyi tani" icin veri toplamaya baslama; Odi'nin kalici tercih
  araci sadece surelerdir (`odi_sureler`).
- Sifre, kimlik ya da kisisel bilgi isteme.
