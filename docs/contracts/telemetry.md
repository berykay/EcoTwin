# Telemetri sözleşmesi — taslak

Henüz uygulanmış MQTT mesajı veya ölçüm doğrulaması yoktur. Aşağıdaki alanlar tartışma önerisidir: `schema_version`, `scenario_id`, `run_id`, `room_id`, timezone içeren simülasyon zamanı (`simulated_at`), kaynak cihaz/sensör kimliği ve değer-birim çiftleri. Backend'in atadığı gerçek alım zamanı `received_at`, simülatörün simülasyon zamanı ile ayrı tutulabilir.

Yalnız biçimi göstermek için örnek (sözleşme değildir):

```json
{
  "schema_version": "draft",
  "scenario_id": "example-only",
  "run_id": "example-only",
  "room_id": "example-only",
  "simulated_at": "2030-01-01T09:00:00Z",
  "device_id": "example-only",
  "sensor_id": "example-only",
  "values": {
    "temperature": { "value": 21.5, "unit": "°C" }
  }
}
```

`received_at` backend tarafından atanırsa istemciden gelen değer güvenilir kabul edilmemelidir. Zorunlu alanlar, birimler, topic yapısı, mesaj başına tek/çoklu ölçüm ve hata/tekrar davranışı açık karardır. Gerçek kişi sayısı telemetri tahmin girdisi değildir; değerlendirme etiketi ayrı tutulur.
