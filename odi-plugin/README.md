# Odi eklentisi

Odi, Arduino UNO Q ile yapilmis bir pomodoro masa robotu: ekraninda duygulari
olan bir yuz, pomodoro sayaci ve ortam sensorleri (hava kalitesi, sicaklik,
nem, isik) var. Bu eklenti Odi'yi Claude'a baglar. API anahtari gerekmez,
Claude aboneliginizle calisir.

## Neler yapar

**Araclar (MCP):** Claude, Odi'yi bunlarla yonetir.

| Arac | Ne yapar |
|---|---|
| `odi_durum` | Sayac, sensorler, yuz, masada misin, Wi-Fi |
| `odi_pomodoro` | basla, dur, devam, atla, sifirla |
| `odi_sureler` | Calisma ve mola sureleri (kalici) |
| `odi_goster` | Ekrana yazi + yuz ifadesi |
| `odi_yuz` | Yalnizca yuz ifadesi |
| `odi_gorev` | Sayac ekraninda gorev etiketi ve hedef ("Ingilizce 2/3") |
| `odi_ekran` | Ekran: istatistik, ana, uyu, uyan, wifi, gorevler, rapor |
| `odi_gorevler` | Gorev listesini (or. Plan Defteri) Odi'nin gorevler sayfasina yollar |
| `odi_rapor` | Gun sonu raporunu Odi'nin ekraninda gosterir |
| `odi_ayarlar` | Goz ve kulak ayarlarini gosterir/degistirir (tepki hizi, kamera, mikrofon) |
| `odi_gecmis` | Gunluk defter: pomodoro, odak suresi, telefon, hava... |
| `odi_bul` | Odi'yi agda bulur |
| `odi_duyular` | Bu bilgisayarin goz ve kulagini baslatir/durdurur |

**Skill'ler:** Claude'a Odi'yi nasil kullanacagini ogretir.

| Skill | Ne zaman |
|---|---|
| `odi-pomodoro` | "3 pomodoro Ingilizce calisacagim", "ne kadar kaldi" |
| `odi-ortam` | "Oksijen", "hava nasil", "pencere acayim mi" |
| `odi-gun-sonu` | "Gunu ozetle", "bugun kac pomodoro yaptim" |
| `odi-kurulum` | "Odi bulunamiyor", "kamerayi ac", Wi-Fi |
| `odi-odak-analizi` | S02: "Bugun ne kadar odaklandim?" |
| `odi-mola` | S04: "Mola versem mi?", mola duzeni |
| `odi-verim-oruntusu` | S08: "Hangi saatlerde daha verimliyim?" (birkac gun veri ister) |
| `odi-oneri-dogrulama` | S13: "Bu oneri neye dayaniyor?" |
| `odi-karar-aciklama` | S14: "Hangi skill'i neden sectin?" (yarisma demosu) |
| `odi-netlestirme` | S10: belirsiz istekte tek netlestirme sorusu |
| `odi-gorevler` | "Gorevlerimi Odi'de goster" (Plan Defteri ya da baska liste) |
| `odi-seriler` | "Serilerim", "Ingilizce serisini yaptim" (Plan Defteri aliskanlik serileri) |

**Goz ve kulak (istege bagli, `companion/`):** Bu bilgisayarin kamerasi ve
mikrofonuyla calisir.
- El sallayinca selam verir.
- Masadan kalkinca sayaci durdurur.
- Calisirken elinde telefon gorunce kizar.
- "Odi, ..." diye baslayan sesli komutlari anlar.

Odi'nin tanimadigi cumleler, Claude Code'da oturum aciksa Claude'a sorulur ve
cevap Odi'nin ekraninda gorunur.

## Kurulum (yeni bir bilgisayarda)

1. **Odi'yi Wi-Fi'ya baglayin.** Odi'nin ekraninda sag alttaki Wi-Fi
   dugmesine dokunun, agi secin, sifreyi dokunmatik klavyeyle girin.
   Bilgisayar ve Odi ayni agda olmali.
2. **Python 3.10+ kurun** (python.org, "Add to PATH" isaretli).
3. **Eklentiyi kurun.** Klasorden ya da GitHub'dan:
   ```
   claude plugin marketplace add <bu deponun klasoru ya da github kullanici/depo>
   claude plugin install odi@odi-robot
   ```
4. Claude'a "Odi'nin durumu ne?" deyin. Odi agda kendiliginden bulunur;
   adres `~/.odi/config.json`'a kaydedilir.
5. **Goz ve kulak icin:** Claude'a "Odi'nin goz ve kulagini baslat" deyin.
   Ilk seferde yaklasik 1 GB paket ve modeller `~/.odi` altina iner.
6. **Odi'nin Claude'a soru sorabilmesi icin:** terminalde bir kez `claude`
   calistirip giris yapin.

## Ayarlar

| Ayar | Nerede |
|---|---|
| Robot adresi | `~/.odi/config.json` -> `host` (ya da `ODI_HOST`) |
| Paketleri kurulu hazir bir Python | `~/.odi/config.json` -> `python` (ya da `ODI_PYTHON`) |
| Goz ve kulak | `~/.odi/config.json` -> `goz` ve `kulak` bolumleri (asagida) |
| Kayitlar | `~/.odi/logs/` (kurulum, goz, kulak) |

En kolayi Claude'a soylemek: "Odi beni gec fark ediyor, daha hizli yap" ya da
"Odi'nin kamerasini 1 yap". Claude `odi_ayarlar` araciyla degistirir ve goz/kulagi
yeniden baslatir. Elle duzenlemek icin ornek `~/.odi/config.json`:

```json
{
  "host": "192.168.1.50",
  "goz":   {"kamera": 0, "uzaklasma_sn": 5, "gelme_sn": 0.8},
  "kulak": {"mikrofon": "C270", "model": "small", "sessizlik_sn": 0.5}
}
```

| Ayar | Varsayilan | Ne yapar |
|---|---|---|
| `goz.kamera` | 0 | Kamera sirasi (yanlis kamera acilirsa 1, 2) |
| `goz.uzaklasma_sn` | 5 | Bu kadar sn kimse gorulmezse "masadan kalkti" |
| `goz.gelme_sn` | 0.8 | Bu kadar sn gorulunce "geldi" |
| `goz.el_salinim` | 3 | El sallama icin yon degisimi (az = kolay algilar, yanlis alarm artar) |
| `goz.telefon_tekrar` | 3 | Son 2 sn'de kac kez elde telefon gorulmeli |
| `goz.nesne_her_kac_karede` | 2 | 1 = her kare (daha hizli fark eder, daha cok islemci) |
| `kulak.mikrofon` | C270 | Mikrofon adinin bir parcasi |
| `kulak.model` | small | `base` daha hizli ama daha az dogru; ekran karti varsa `medium` |
| `kulak.sessizlik_sn` | 0.5 | Konusmanin bittigini anlama suresi |
| `kulak.cekirdek` | 0 | Islemci cekirdegi (0 = otomatik) |
| `kulak.claude` | true | Anlasilmayan cumleyi Claude'a sor |

Eski `ODI_MIC` ve `ODI_KAMERA` ortam degiskenleri hala calisir ve ayarlarin onune gecer.

macOS/Linux'ta `python` komutu yoksa `.mcp.json` icinde `python3` yazin.

## Odi'nin ag arayuzu (robot tarafi)

Port 7000: `/status`, `/history`, `/config`, `/cmd/{action}`, `/say`,
`/face/{name}`, `/event/{name}`, `/hear`, `/wave`, `/see/{what}`, `/ui/{name}`,
`/sound/{name}`, `/tasks?items=..&title=..`, `/tasks/show`, `/report`.
Tarayicidan `http://<odi-ip>:7000` adresinde basit bir kontrol sayfasi var.
