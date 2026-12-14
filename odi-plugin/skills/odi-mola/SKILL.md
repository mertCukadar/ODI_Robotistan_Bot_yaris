---
name: odi-mola
description: Su anki oturuma ve bugunku mola gecmisine bakip "simdi mola mi, devam mi" karari ve mola suresi onerir; istenirse molayi baslatir ya da mola surelerini ayarlar. "Mola vereyim mi", "biraz dinleneyim mi", "ara vermeden calistim", "her 30 dakikada mola uygun mu", "uzun mola zamani geldi mi", "molayi 10 dakika yap" gibi isteklerde kullan. Yeni calisma plani kurmak icin odi-pomodoro kullanilir.
---

# Mola yonetimi

Katalog: **S04 Break Management**

Amac: oturum suresi, hedef ve mola gecmisine gore **mola ya da devam**
onerisi vermek. Bu bir saglik tavsiyesi degil, calisma duzeni onerisidir.

Odi molada zaten su icmeyi, esnemeyi ve masadan kalkmayi hatirlatir. Bunlari
tekrar etme; senin isin **ne zaman ve ne kadar** mola sorusu.

## Girdiler

| Arac | Alan | Ne icin |
|---|---|---|
| `odi_durum()` | `pomodoro.phase`, `running`, `remaining_sec`, `remaining_text` | su an ne oluyor |
| | `pomodoro.done`, `config` (work, short, long) | seri ve sureler |
| | `time` | saat |
| `odi_gecmis("today")` | `events`: `pomodoro_done`, `break_done`, `gave_up` | son mola ne zaman, kac pomodoro arka arkaya |

## Adimlar

1. `odi_durum` ile fazi al. `odi_gecmis("today")` ile son `break_done`
   olayinin saatini ve ondan sonraki `pomodoro_done` sayisini bul.
2. Karar tablosu:

| Durum | Oneri |
|---|---|
| `work`, kalan > 5 dk | Devam: "X dk kaldi, bitince mola." |
| `work`, kalan <= 5 dk | Devam, mola cok yakin |
| `idle`, son moladan beri 0 pomodoro | Mola gerekmez, calismaya basla |
| `idle`, son moladan beri 1-3 pomodoro | Kisa mola (`config.short`) |
| `idle`, 4+ pomodoro arka arkaya ya da 100+ dk molasiz | Uzun mola (`config.long`) |
| `short_break` / `long_break` | Zaten moladasin, `remaining_text` kadar |

3. Kullanici bir mola duzeni soruyorsa ("her 30 dk'da mola uygun mu"):
   `config` ile karsilastir, artisini ve eksisini tek cumleyle soyle.
   Pomodoro gelenegi 25+5'tir; kesin dogru diye sunma.
4. Kullanici onaylarsa uygula:
   - mola surelerini degistir: `odi_sureler(kisa_mola=10)` (sayac durmusken)
   - calismanin sonunda: kendiliginden molaya gecer, bir sey yapma
   - calismanin ortasinda molaya gec: `odi_pomodoro("atla")`. Bu "pes etme"
     sayilir ve Odi kizar; once kullaniciya bir kez soyle.
5. Hatirlatma istendiyse Odi ekranini kullan (kanal sadece ekran):
   `odi_goster("Bitince 15 dk uzun mola", yuz="relax", saniye=6)`

## Cikti bicimi

Iki satir yeterli:

```
Son moladan beri 4 pomodoro (100 dk) calistin.
Bu pomodoro bitince 15 dk uzun mola oneririm. Ayarlayayim mi?
```

## Basari ve uygunluk kontrolu

- `odi_durum` cevap vermiyorsa oneri uretme; `odi-kurulum`'a yonlendir.
- Bugun hic olay yoksa: "Bugun kayit yok; su anki duruma gore soyluyorum." de.
- `away_paused=true` ise kullanici masada degil; mola onerme, "donunce
  devam edebilirsin" de.
- Saat gec ise (`time` 00:00 sonrasi) mola yerine gunu bitirmeyi de
  secenek olarak sun, ama dayatma.

## Sinirlar

- "Saglik icin sart", "beynin yoruldu" gibi saglik ya da teshis dili kullanma.
- Kullanici sormadan calisan sayaci durdurma, atlama ya da sifirlama.
- Su, esneme, "kalk" hatirlatmalarini Odi zaten yapiyor; tekrar etme.
