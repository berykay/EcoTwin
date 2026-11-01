# Tarayıcı prototipi

EcoTwin'in tek dosyalık, etkileşimli prototipi (EcoTwin.URD/4, EcoTwin.SDD/0). Kat, simülatör ve ikiz tamamen tarayıcıda çalışır; bu deponun backend'ini kullanmaz ve değiştirmez.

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

## Notlar

- Oda boyutları, ders programı, kayıt sayıları ve hava durumu sentetiktir. Parametreler SDD Tablo 11 ve 12'ye uyar; yalnızca derslik havalandırma debisi 1200 m³/sa'dir (SDD Bölüm 6.2).
- Testler tasarımın simülasyonda tanımlandığı gibi davrandığını gösterir; uygulanan sistemin kabul testinin yerini tutmaz.
