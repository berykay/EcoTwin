# Tek odalı bağlantılı demo

Bu örnek, ekip arkadaşlarının mevcut parçaların nasıl konuştuğunu görmesi içindir. Ekrandaki değerler örnek simülasyon verisidir; kalibre edilmiş fizik veya ML çıktısı değildir.

## Başlatma

Docker Desktop çalışırken proje kökünde `start.cmd` açın veya:

```sh
docker compose up --build -d --wait
```

Arayüz: http://localhost:5173 . İlk ölçümün gelmesi birkaç saniye sürebilir. Ek ML/veri indirmesi veya ücretli servis gerekmez. Önceki kurulumdan kalan PostgreSQL volume'ü korunur; backend kendi demo tablosunu idempotent SQL ile hazırlar.

## Deneme

1. Ekranın merkezindeki 2B planda örnek dersliği izleyin. Zemin rengi odanın ortalama CO₂ düzeyini, sensör etiketi son ölçümü gösterir.
2. Sağ paneldeki düğmeyle havalandırmayı açın. Komut adımları "İstek → Broker yayını (HTTP 202) → Cihaz onayı" olarak ilerler; onay ancak simülatör komut kimliğini telemetride döndürünce verilir.
3. Onaydan sonra planda hava akışı görünür; CO₂ birkaç ölçüm içinde belirgin biçimde düşer ve yaklaşık 730 ppm dengesine yavaşlayarak yaklaşır. Oda yavaşça serinler.
4. Kapatınca CO₂ yeniden yükselir (kapalı dengesi yaklaşık 4160 ppm, zaman sabiti 2 saat). Alttaki grafik havalandırmanın açık olduğu aralıkları ve onaylanan komutları işaretler.

Model, tek hacimli basit bir CO₂/ısı dengesidir; parametreleri ve varsayımları [simulator/README.md](../simulator/README.md) içinde belgelidir. Gerçek bina doğruluğu iddia etmez.

Simülatör varsayılan olarak iki gerçek saniyede bir dakikalık simülasyon adımı üretir. Ekran simülasyon zamanı ile gerçek veri alım zamanını ayrı gösterir. Simülatör yeniden başlatılınca yeni run kimliği ve başlangıç koşulları oluşur; eski ölçümler DB'de kalır, ekranda son run'ın son 60 örneği gösterilir.

## Akış ve çalışma yerleri

- `simulator/`: tek oda örneği, MQTT telemetrisi ve komut uygulaması.
- `backend/`: mesaj doğrulama, PostgreSQL kaydı, son durum/geçmiş API'si ve komut yayını.
- `frontend/`: 2B oda planı, ölçüm paneli, geçmiş grafik ve komut onayını izleyen arayüz.
- `backend/migrations/`: yalnız demo tablosunun SQL başlangıcı.
- [Demo v1 sözleşmesi](contracts/demo-v1.md): kesin demo mesaj/API biçimi.

Komutlar retained değildir. HTTP 202 yalnız broker yayınıdır; uygulandı bilgisi telemetrideki komut kimliği ve cihaz durumu ile doğrulanır. Veri eskirse veya API erişilemezse ekranda canlı gibi sunulmaz. Bu demo kullanıcı yetkilendirmesi içermez ve mevcut yalnız yerel bağlantı ayarlarıyla kullanılmalıdır.

## Otomatik bağlantı kontrolü

Sistem çalışırken, Python varsa proje kökünde:

```sh
py -3 scripts/verify_demo.py
```

Yalnız standart Python kütüphanesi kullanır. Geçici olarak havalandırmayı önce kapatır, sonra açar; komut kimliğinin geri dönüşünü, kapalıyken CO₂ artışını, açıkken düşüşünü, geçmişin sırasını ve tekrar içermediğini kontrol eder. Kapalı aşama CO₂'yi her zaman açık-havalandırma dengesinin üstüne taşıdığı için betikte model sayısı sabitlenmez. Sonunda önceki havalandırma durumuna döner. `--base-url http://127.0.0.1:8000` ile doğrudan backend de kullanılabilir.

## Ekip işlerinin sınırı

Çok oda, gerçek kat geometrisi, ayrıntılı fizik, gerçek/mock ders programı, ML eğitimi, gerçek doluluk tahmini, otomatik kontrol ve baseline kıyası geliştirilmedi. Demo, bu görevlerin başlangıç örneğidir; Jira tamamlanma durumları ayrıca ekipçe değerlendirilmelidir. Büyük çıktı/artifact klasörlerinin Git ignore kuralları devam eder. Demo ölçümleri kesintisiz çalışmada büyür; ürün için veri saklama/temizleme politikası ayrı tasarlanmalıdır.
