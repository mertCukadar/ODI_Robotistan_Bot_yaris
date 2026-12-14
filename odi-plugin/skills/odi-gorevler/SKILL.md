---
name: odi-gorevler
description: Kullanicinin gorev/yapilacaklar listesini (Plan Defteri, Todoist, takvim ya da sohbette verdigi liste) Odi robotunun ayri "gorevler" sayfasinda gosterir. "Gorevlerimi Odi'de goster", "bugun ne yapacaktim Odi'ye yansit", "yapilacaklar listemi robota at", "Odi'nin ekraninda gorevlerim olsun", "gorev listesini guncelle" gibi isteklerde kullan. Bir gorevi bitirdigini soyleyip isaretletmek icin de kullan - "sunumu yaptim", "odevi bitirdim tik at", "Ingilizce gorevini tamamladim", "sunumu geri al". Yeni gorev eklemek icin de kullan - "zeki optimizasyon odevi yapilacak", "gorev ekle fizik calis", "yarin rapor yazmam lazim", "plan defterine ekle". Tek bir pomodoro gorevi etiketi (ornek "Ingilizce 0/3") icin odi-pomodoro kullanilir.
---

# Gorevleri Odi'de goster

Odi'nin ekraninda ayri bir "gorevler" sayfasi var: en fazla 7 satir, acik gorevler
ustte, bitenler ustu cizili. Liste robotta saklanir; kullanici sonra robota sesle
"Odi, gorevlerim" diyerek Claude olmadan tekrar acabilir.

## 1. Listeyi al

Kaynagi kullanicinin sozunden sec:
- **Plan Defteri** baglantisi varsa: `list_tasks` ile bugunun (yoksa tarihsiz/acik)
  gorevlerini al. Bugun bitirilmisleri de al; ekranda ustu cizili gorunur.
- **Baska bir arac** (takvim, Todoist vb.) bagliysa onu kullan.
- Hicbiri yoksa ya da kullanici listeyi sohbette verdiyse onu kullan.
- Hangi kaynak oldugu belirsizse ve birden fazla bagli arac varsa tek bir soru sor.

## 2. Kisalt

Ekranda satir basina ~23 karakter sigar. Her gorevi anlami bozmadan kisalt:
"Robotistan yarismasi icin sunum provasi yap" -> "Sunum provasi". Turkce harfleri
arac kendisi cevirir. Kisisel veri (telefon, adres, sifre) yazma.

En onemli/en yakin tarihli 7 gorevi sec; fazlasi "(+3)" olarak sayilir.

## 3. Yolla

```
odi_gorevler(gorevler=["Sunum provasi", "+Kasa baskisi", "Ingilizce 3 pomodoro"],
             baslik="Bugun 24 Kasim")
```
- Bitenlerin basina `+` koy (ya da `{"ad": ..., "bitti": true}`).
- `baslik` kisa olsun: "Bugun", "Bu hafta", "Yarismaya kadar".
- Sadece guncellemek, ekrani degistirmemek icin `goster=false`.

## 4. Kullaniciya soyle

Kac gorev yollandigini ve robotta nasil tekrar acilacagini tek cumleyle soyle:
"5 gorev Odi'de; sonra 'Odi, gorevlerim' dersen yine acilir."
Bir gorev pomodoroya donusturulecekse odi-pomodoro'yu oner (`odi_gorev` etiketi).

## Gorevi isaretle ("X'i yaptim, tik at")

Kullanici bir gorevi bitirdigini soylediginde (sesle ya da yaziyla):

1. Kaynaktaki gorevleri al: Plan Defteri'nde `list_tasks` (bugun; yoksa gecikmis ve
   tarihsiz acik gorevler).
2. Kullanicinin sozunu gorev adlariyla eslestir. Ses tanima kelimeleri bozabilir
   ("algilayici" -> "algilayici aglar odevi"); anlamca en yakin acik gorevi sec.
   - **Tek eslesme:** `complete_task` ile isaretle.
   - **Birden fazla eslesme ya da hic eslesme yok:** hicbirini isaretleme. Adaylari
     kisaca say ve hangisi oldugunu sor ("Sunum mu, odev mi?").
   - "Geri al", "yapmadim" denirse ayni sekilde bulup `reopen_task`.
   - Gorevi asla silme.
3. Odi'deki listeyi tazele: guncel listeyi bitenlerin basina `+` koyarak
   `odi_gorevler` ile yolla. Ekrani acik gostermek icin `goster` varsayilan kalsin.
4. Kisa onay ver: "Sunum tamam, 1 gorev kaldi!" Hepsi bittiyse kutla.

## Yeni gorev ekle ("X yapilacak", "gorev ekle X")

1. Gorev adini cumleden cikar, duzgun Turkce yaz ve ilk harfi buyut:
   "zeki optimizasyon odevi yapilacak" -> "Zeki optimizasyon ödevi".
   Ses tanima kelimeleri bozduysa en makul hali sec; anlam cikmiyorsa ekleme, sor.
2. Once `list_tasks` ile ayni ya da cok benzer acik gorev var mi bak. Varsa yeniden
   ekleme; "Bu zaten listende" de.
3. `create_task` ile ekle:
   - Gun soylendiyse ("yarin", "cuma", "24 Kasim") `date` ver; "bugun" icin `today`.
   - Gun soylenmediyse `date` verme (tarihsiz gorev). Saat soylenmediyse saat verme.
   - Kisisel veri (telefon, adres, sifre) yazma.
4. Odi'deki listeyi tazele: bugunun gorevleri + tarihsiz acik gorevler, bitenler `+` ile,
   `odi_gorevler` ile yolla.
5. Kisa onay: "Zeki optimizasyon odevi eklendi, 3 gorev var!"
