---
name: odi-kurulum
description: Odi robotunu yeni bir bilgisayara baglar ve sorunlarini giderir - Odi'yi agda bulma, Wi-Fi'ya baglama, goz (kamera) ve kulak (mikrofon) programlarini baslatma. "Odi'yi kur", "Odi bulunamiyor", "Odi baglanmiyor", "kamerayi/mikrofonu ac", "Odi beni duymuyor", "Odi'yi baska Wi-Fi'ya bagla" gibi isteklerde kullan.
---

# Odi kurulum ve sorun giderme

## Parcalar

- **Odi (robot):** Arduino UNO Q. Ekran, yuz, sayac, sensorler ve "beyin"
  robotun icinde calisir; bilgisayar kapali olsa da Odi pomodoro yapar.
  Agda 7000 portundan konusur (tarayicidan `http://<ip>:7000` kontrol sayfasi).
- **Bu eklenti:** Claude'un Odi'yi yonetmesi (`odi_*` araclari) + skill'ler.
- **Goz ve kulak (istege bagli):** bu bilgisayarin kamerasi ve mikrofonuyla
  calisan iki program. El sallama, masada mi, telefon ve "Odi, ..." sesli
  komutlari bunlarla calisir.

## 1. Odi'yi bul

`odi_durum` dene. Hata verirse:
1. `odi_bul()` agi tarar (birkac saniye).
2. Bulamazsa: Odi acik mi? Ekranda yuz gorunuyor mu? Bu bilgisayarla
   **ayni Wi-Fi**'da mi?
3. Kullanici IP'yi biliyorsa (Odi'nin Wi-Fi ekraninin ust satirinda yazar)
   `odi_bul(adres="192.168.x.x")`.

## 2. Odi'yi Wi-Fi'ya bagla

Bunu Claude yapamaz, Odi'nin ekranindan yapilir (sifre robota dogrudan girilir):
1. Ana ekranda sag alttaki **Wi-Fi** dugmesine dokun.
2. Listeden agi sec. Kilitli ve kayitsiz ise klavye acilir; sifreyi yaz, **OK**.
   (`!#1` semboller, `Aa` buyuk harf, `<` sil)
3. "Baglandi 192.168.x.x" yazar. Baglanamazsa Odi eski agina geri doner.
4. Bilgisayar yeni agdaysa `odi_bul()` ile adresi guncelle.

Kullanicidan Wi-Fi sifresini sohbete yazmasini isteme.

## 3. Goz ve kulagi baslat

`odi_duyular(eylem="baslat")`
- Ilk sefer: `~/.odi/venv` icine Python paketleri (yaklasik 1 GB: Whisper,
  MediaPipe, OpenCV) ve modeller iner. Internete gore 5-20 dk surer.
  Ilerleme: `~/.odi/logs/kurulum.log`.
- Sonra `odi_duyular(eylem="durum")` ile kontrol et; kayitlar
  `~/.odi/logs/goz.log` ve `kulak.log`.
- Durdurmak: `odi_duyular(eylem="durdur")`.

Gereksinimler: Python 3.10+, bir kamera ve mikrofon (varsayilan: Logi C270;
baska mikrofonsa `ODI_MIC` ortam degiskenine adinin bir parcasini yaz).

Sesli komutlar "Odi" ile baslar: "Odi, oksijen", "Odi, baslat", "Odi, ne kadar
kaldi". Sadece "Odi" denirse robot "Efendim?" der ve 6 sn dinler. Odi'nin
anlamadigi cumleler, bilgisayarda Claude Code varsa ona sorulur ve cevap Odi'nin
ekraninda gorunur.

## Sik sorunlar

| Belirti | Ne yap |
|---|---|
| `odi_durum` zaman asimi | Odi yeniden basliyor olabilir, 30 sn bekle; sonra `odi_bul()` |
| Ekran donuk / yuz yok | Odi'nin USB-C gucunu cikar-tak |
| Kulak cumleleri duyuyor ama Odi tepki vermiyor | Cumle "Odi" ile baslamiyor ya da komut taninmiyor; `kulak.log`'a bak |
| Sahte "telefon" tepkileri | Kamera acisini degistir, telefonu gorunur tut; model kucuk |
| Python bulunamadi | python.org'dan Python 3.12 kur ("Add to PATH" isaretli), Claude'u yeniden ac |
