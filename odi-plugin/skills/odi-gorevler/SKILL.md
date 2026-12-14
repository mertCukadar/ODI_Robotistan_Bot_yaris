---
name: odi-gorevler
description: Kullanicinin gorev/yapilacaklar listesini (Plan Defteri, Todoist, takvim ya da sohbette verdigi liste) Odi robotunun ayri "gorevler" sayfasinda gosterir. "Gorevlerimi Odi'de goster", "bugun ne yapacaktim Odi'ye yansit", "yapilacaklar listemi robota at", "Odi'nin ekraninda gorevlerim olsun", "gorev listesini guncelle" gibi isteklerde kullan. Tek bir pomodoro gorevi etiketi (ornek "Ingilizce 0/3") icin odi-pomodoro kullanilir.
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
