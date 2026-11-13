# Tarayıcı prototipi

EcoTwin'in tek dosyalık, etkileşimli prototipi (EcoTwin.URD/4, EcoTwin.SDD/1). Kat, simülatör ve ikiz tamamen tarayıcıda çalışır; bu deponun backend'ini kullanmaz ve değiştirmez. Tasarım kontrolü içindir, üretim kodu değildir.

## Açma

`index.html` dosyasını Google Chrome'da açın. Kurulum, derleme ya da sunucu gerekmez. İnternet yalnızca yazı tipleri için kullanılır.

## Oturum

Açılışta rol seçilir. Şifreler demo içindir ve giriş penceresinde de yazar; gerçek bir güvenlik sağlamaz.

| Rol | Şifre | Yetki |
| --- | --- | --- |
| Operatör | `123` | Kontrol modu, sınırlar, müdahale süresi, simülasyon ve senaryo; cihazlara müdahale etmez |
| Oda (ofis) | `oda 1`, `oda 2`… · Bölüm Başkanı: `başkan` | Yalnızca kendi odasındaki cihazlara müdahale |
| Derslik | `derslik 1`, `derslik 2` | Yalnızca kendi dersliğindeki cihazlara müdahale |
| İzleyici | yok | Yalnızca görüntüleme |

Operatör girişinde arayüzün vurgu rengi ve arka planı maviye döner.

## İçerik

İkiz arayüzü (bir binanın kullanacağı kısım):

| Sekme | Ne |
| --- | --- |
| Canlı kat | Kat planı, oda durumu, odaların üstten görünümü, cihazlar, ya-olursa tahmini, uyarılar, karar ve müdahale kayıtları |
| Geçmiş, Enerji | Zaman serileri; oda ve cihaz bazında günlük enerji |
| Raporlar | İkiz çalıştırma ile referans çalıştırmanın karşılaştırması (UR-UX-06) |
| Ayarlar | Konfor bandı ve hava kalitesi sınırları (oda bazında da), müdahale süresi |

Demo / Değerlendirme (simüle kata ve değerlendirmeye ait kısım):

| Bölüm | Ne |
| --- | --- |
| Simülasyon | Başlat/duraklat, hız, hızlı ileri sar; havalandırma debisi, ofis sayısı, senaryo tohumu, arıza senaryosu |
| İkiz ve referans | Karşılaştırma |
| Doğrulama | Ölçülebilir URD gereksinimlerinin canlı kontrolü; SDD Bölüm 6.2'deki TS-01 – TS-09 ve Could Have gereksinimleri için TS-10 |
| Belirtimler | Sensör ve eyleyici tabloları, arıza listesi |

Arayüz varsayılan olarak Türkçedir; sağ üstteki EN/TR ile İngilizceye geçilir. Üst bardaki "SİMÜLASYON" etiketi verilerin simüle olduğunu ve simülasyon hızını gösterir.

## Kurallar

- **Referans çalıştırma (Manuel Davranış Modeli):** sabit mesai takvimi. Hafta içi 08:00'de bütün cihazlar açılır, 18:00'de beklemeye geçer, klima sabit 22 °C'de çalışır. Rastgelelik yoktur; ikizin "Manuel referans" moduyla aynı takvimdir.
- **Elle müdahale (override):** yalnızca odanın kendi kullanıcısı yapar (UR-RC-03, UR-CN-05). Operatör müdahale süresini Ayarlar'dan belirler ama cihazlara müdahale etmez; izleyici yalnızca okur.
- **Simülatör gerçeği:** simülatörün bildiği gerçek kişi sayısı canlı panelde gösterilmez. Yalnızca karşılaştırmanın (Raporlar ya da Demo / Değerlendirme → İkiz ve referans) oda tablosunda, "Simülatör (yalnız değerlendirme)" başlığı altında görünür (gerçek dolu dakika ve kişi sayısı tahmininin ±2 kişi içinde kaldığı pay).
- **Referans verisi** (referans enerjisi, referans çizgileri) ikiz sayfalarında gösterilmez; yalnızca karşılaştırmada yer alır.

## Testler

Demo / Değerlendirme sayfasındaki "Doğrulama" bölümü 10 senaryoda 92 kontrol çalıştırır: 89'u geçer, TS-02'deki 3 satır kural gereği yalnızca raporlanır (kabul ölçütü değildir). Referans tohum 4319 ile öngörülü modda ikiz, referans çalıştırmadan %41,4 daha az enerji kullanır (88,3 / 150,7 kWh); manuel modun farkı ≈ %0'dır (SDD 6.2: manuel referans UR-PF-01'i tanımı gereği karşılayamaz).

## Notlar

- Oda boyutları, ders programı, kayıt sayıları ve hava durumu sentetiktir. Parametreler SDD Tablo 11 ve 12'ye uyar (derslik havalandırması 1200 m³/sa, ~300 W).
- Prototipin modeli `simulator/` altındaki simülatörden sadedir: tek durumlu ısı modeli, havalandırmanın sıcaklığa etkisi yok, güneş kazancı var.
- Giriş, SDD 5.3'teki `POST /api/session` yerine basitleştirilmiş bir demo girişidir.
- Testler tasarımın simülasyonda tanımlandığı gibi davrandığını gösterir; uygulanan sistemin kabul testinin yerini tutmaz.
