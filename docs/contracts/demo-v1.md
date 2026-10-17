# Tek oda demo sözleşmesi v1

Bu sözleşme yalnız bağlantılı örnek uygulama içindir. Ürün genelindeki telemetri/komut/senaryo taslaklarını kesinleştirmez. Demo, kalibre edilmiş fizik veya ML tahmini içermez. Gerçek/simüle kişi sayısı yayınlanmaz.

## Telemetri

Topic: `ecotwin/demo/telemetry`, QoS 1, retained değil. Simülatör her 2 gerçek saniyede bir örnek yayınlar; her örnek bir simülasyon dakikası ilerler. Gerçek alım zamanı ile simülasyon zamanı ayrı tutulur.

```json
{
  "schema_version": 1,
  "scenario_id": "demo-v1",
  "run_id": "process-start-uuid",
  "room_id": "demo-room",
  "sequence": 0,
  "simulated_at": "2030-01-01T09:00:00Z",
  "temperature_c": 22.0,
  "co2_ppm": 1100.0,
  "ventilation_on": false,
  "last_command_id": null
}
```

Backend doğrulanmış mesajı PostgreSQL `demo_telemetry` tablosuna kaydeder; UTC `received_at` ekler. `(run_id, sequence)` tekrarları ikinci kez yazılmaz. Her simülatör süreci yeni run kimliği üretir. Geçmiş son alınan run'a ait son 60 örnektir; önceki run kayıtları veritabanında korunur. Bu demo sürekli açık kalacak üretim veri saklama politikası değildir.

## API

`GET /api/demo/room`:

```json
{
  "room_id": "demo-room",
  "name": "Örnek Derslik",
  "demo": true,
  "latest": null,
  "history": [],
  "stale": true
}
```

Veri varsa latest bir telemetri + received_at nesnesidir; history aynı biçimde zaman sırasındaki örneklerdir. Son alımdan 10 saniye geçtiğinde veri eskidir. Veritabanı/servis hatası canlı veri gibi sunulmaz.

`POST /api/demo/ventilation`, gövde: `{"enabled": true}`; yanıt HTTP 202: `{"command_id": "uuid", "status": "published", "enabled": true}`. HTTP 202 broker yayınıdır; cihaz uygulaması değildir. Ekran `last_command_id` ve `ventilation_on` eşleşmesini bekler. Yeni run veya zaman aşımı başarı olarak sunulmaz. Broker bağlantısı/yayın başarısızsa HTTP 503.

## MQTT komutu

Topic: `ecotwin/demo/commands/demo-room`, QoS 1, **retain=false**.

```json
{
  "schema_version": 1,
  "room_id": "demo-room",
  "command_id": "uuid",
  "enabled": true
}
```

Aynı enabled komutunun tekrarı ayarı tersine çevirmez; açık/kapalı hedef durumu atanır. Simülatör bir sonraki telemetride uygulanan komutun kimliğini döndürür. Açık havalandırma örnek CO2 eğilimini düşürür; kapalıyken yükseltir. Bu ilişkiler bir bağlantı demosudur, gerçek bina doğruluğu iddiası değildir.

## Genişletme sınırı

Demo tablo/route/topic adları ürün geliştirmesinden ayrıdır. Kalıcı ürün modeli, kullanıcı yetkileri, gerçek hava girdisi, çok oda, ML, otomatik kontrol ve baseline kıyası ayrı ekip görevleridir. Çalıştırma yerel bilgisayar içindir.
