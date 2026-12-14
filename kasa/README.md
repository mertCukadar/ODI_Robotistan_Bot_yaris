# Odi kasası v1

Eğik önlü kutu. Ölçüsü 91 × 101 × 92 mm (en × boy × tabanda derinlik). İki parçadan oluşur, ikisi de desteksiz basılır. Malzeme gri PETG.

| Dosya | Ne |
|---|---|
| `stl/odi_govde_pinler_solda.stl` | Gövde. Ekran düz görüntü verirken 14 pinli ucu **solda** kalıyorsa bunu bas |
| `stl/odi_govde_pinler_sagda.stl` | Aynı gövde, pinler **sağda** ise |
| `stl/odi_arka_kapak.stl` | Arka kapak: kızak, tırnaklar, ızgara |
| `odi_kasa.scad` | OpenSCAD kaynağı. Ölçüler dosyanın başında |
| `onizleme/` | Önden, arkadan, kapak ve yan görünüş resimleri |

## Baskı (Creality Hi, 25 × 25 tabla)

- **Yön:** STL'ler baskı yönünde hazır.
  - Gövde **ön yüzü tablada**, açık arkası yukarıda basılır. Ön yüz pürüzsüz çıkar, hiçbir yerde tavan ya da köprü yok.
  - Kapak düz yatar, kızaklar yukarı bakar.
- **Ayarlar:** PETG, 0,2 mm katman, 3 duvar, %20 dolgu, destek **kapalı**.
- **Süre:** Gövde yaklaşık 76 cm³, kapak 30 cm³ (dolguyla daha az).
- **Köşe kalkması:** Dilimleyici bir köşede bir "kulak" (brim) önerirse ekle; PETG köşelerden kalkabilir.

## Montaj

1. **Ekran:** Ekranı gövdenin içinden pencereye yasla, 4 × **M2.5×8** vidayla ön yüzdeki yuvalara vidala. Fazla sıkma; vida plastikte kendi yolunu açar.
2. **Plaket:** UNO Q + plaket bütününü **sensörler altta, UNO Q üstte** olacak şekilde kapağın kızaklarına yukarıdan kaydır. Plaketin alt kenarı dayanağa oturur. UNO Q kapağa bakar.
3. **Işık sensörü:** Üst yüzdeki pencerenin iç cebine sıcak silikonla yapıştır. Sensörün gözü pencereye gelsin.
4. **Kapatma:** Kabloları içeri alıp kapağı arkadan it. İki yandaki tırnaklar tık diye yerine oturur. Açmak için yandaki pencerelerden tırnaklara bastır.
5. **USB-C:** Kablo yan duvardaki arkaya açık geniş yarıktan girer. Yarık iki yanda da var; plaketin yönü hangi yanı gösterirse o kullanılır.

## Hava

- **Akış yönü:** Hava tabandan ve yanların altından girer, sensörlerin üstünden geçer. UNO Q'nun ısısı yukarı çıkıp üst ve yanların üstündeki ızgaralardan çıkar.
- **Neden sensörler altta:** DHT22'nin kartın ısısıyla fazla okumaması için.

## Belirsiz kalanlar (ilk baskıda kontrol et)

| Ne | Risk | Çözüm |
|---|---|---|
| Ekran penceresinin hizası | Kırmızı klonlarda aktif alan farklı olabilir; LCDWiki çizimi esas alındı | Penceredeki boşluk bir yanda fazlaysa diğer pin dosyasını dene |
| Ekranın dokunmatik kalınlığı | Yuva yüksekliği 6,5 mm. Cam pencereye değmemeli | Değiyorsa `boss_h` değerini 7'ye çıkar |
| Kızak oluğu | Plaket kalınlığı 1,1 mm, oluk 1,9 mm; gevşek olabilir | Sallanıyorsa oluğa bir şerit bant yapıştır |
| Tırnaklar | PETG esner ama ilk denemede sıkı ya da gevşek gelebilir | `snap_arm_bump` içindeki 0.9 değerini 0,6-1,2 arasında ayarla |
