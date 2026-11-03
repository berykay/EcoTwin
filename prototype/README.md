# Tarayıcı prototipi

EcoTwin'in tek dosyalık, etkileşimli prototipi (EcoTwin.URD/4, EcoTwin.SDD/1). Kat, simülatör ve ikiz tamamen tarayıcıda çalışır; bu deponun backend'ini kullanmaz ve değiştirmez. Tasarım kontrolü içindir, üretim kodu değildir.

## Açma

`index.html` dosyasını Google Chrome'da açın. Kurulum, derleme ya da sunucu gerekmez. İnternet yalnızca yazı tipleri için kullanılır.

## İçerik

| Sekme | Ne |
| --- | --- |
| Canlı kat | Kat planı, oda durumu, odaların üstten görünümü, cihazlar, uyarılar, karar kaydı |
| Geçmiş, Enerji, İkiz ve referans | Zaman serileri, oda ve cihaz bazında günlük enerji, ikiz çalıştırma ile referans çalıştırmanın karşılaştırması |
| Gereksinimler | Ölçülebilir URD gereksinimlerinin canlı kontrolü |
| Testler | SDD Bölüm 6.2'deki TS-01 – TS-09 ve Could Have gereksinimleri için TS-10 |
| Ayarlar | Konfor bandı ve hava kalitesi sınırları (oda bazında da), müdahale süresi, ofis sayısı, havalandırma debisi, senaryo tohumu, arıza senaryosu |

Arayüz varsayılan olarak Türkçedir; sağ üstteki EN/TR ile İngilizceye geçilir.

## Kurallar

- **Referans çalıştırma (Manuel Davranış Modeli):** sabit mesai takvimi. Hafta içi 08:00'de bütün cihazlar açılır, 18:00'de beklemeye geçer, klima sabit 22 °C'de çalışır. Rastgelelik yoktur; ikizin "Manuel referans" moduyla aynı takvimdir.
- **Elle müdahale (override):** yalnızca odanın kendi kullanıcısı yapar (UR-RC-03, UR-CN-05). Operatör müdahale süresini Ayarlar'dan belirler ama cihazlara müdahale etmez; izleyici yalnızca okur.
- **Simülatör gerçeği:** simülatörün bildiği gerçek kişi sayısı canlı panelde gösterilmez. Yalnızca "İkiz ve referans" sekmesindeki oda tablosunda, "Simülatör (yalnız değerlendirme)" başlığı altında görünür (gerçek dolu dakika ve kişi sayısı tahmininin ±2 kişi içinde kaldığı pay).
- **Kapsam dışı:** aydınlatma, armatür ve projektör (URD'de Won't Have). Isı dengesindeki güneş kazancı korunur; aydınlatmayla ilgisi yoktur.

## Testler

"Testler" sekmesi 10 senaryoda 92 kontrol çalıştırır: 89'u geçer, TS-02'deki 3 satır kural gereği yalnızca raporlanır (kabul ölçütü değildir). Referans tohum 4319 ile öngörülü modda ikiz, referans çalıştırmadan %41,4 daha az enerji kullanır (88,3 / 150,7 kWh); manuel modun farkı ≈ %0'dır (SDD 6.2: manuel referans UR-PF-01'i tanımı gereği karşılayamaz).

## Notlar

- Oda boyutları, ders programı, kayıt sayıları ve hava durumu sentetiktir. Parametreler SDD Tablo 11 ve 12'ye uyar (derslik havalandırması 1200 m³/sa, ~300 W).
- Prototipin modeli `simulator/` altındaki simülatörden sadedir: tek durumlu ısı modeli, havalandırmanın sıcaklığa etkisi yok, güneş kazancı var.
- Testler tasarımın simülasyonda tanımlandığı gibi davrandığını gösterir; uygulanan sistemin kabul testinin yerini tutmaz.
