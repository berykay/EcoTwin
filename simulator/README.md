# Simülatör iskeleti

Bu uygulama yalnızca MQTT bağlantısını açar, bağlantı durumunu loglar ve kapanış sinyallerini işler. Sensör verisi, fizik modeli veya kontrol algoritması henüz yoktur.

## Paket sınırları

- `models/`: fiziksel sistem ve bileşen modelleri için Python kodu.
- `generators/`: ölçüm veya olay üretme kodu.
- `scenarios/`: senaryo tanımlama ve yükleme kodu.
- Kökteki `data/scenarios/` senaryo girdi dosyaları, `data/fixtures/` statik örnek girdiler içindir. Python modülleri `simulator/` paketlerinde, girdi dosyaları `data/` altında tutulur; kökte ayrıca bir `scenarios/` klasörü yoktur.

Bu klasörler yalnızca başlangıç iskeletidir; henüz model, veri üretimi veya senaryo uygulaması içermez. MQTT başlangıç noktası ve Docker çalıştırma komutu değişmemiştir.

Docker ile kök klasörde `docker compose up --build` komutuna dahildir.

Yerelde çalıştırmak için bu klasörde:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

Önce broker çalışmalıdır. Varsayılan adres `localhost:1883`; `MQTT_HOST` ve `MQTT_PORT` ile değiştirilebilir. Çıkış: Ctrl+C. Sonraki iş, simülasyon saati ve ölçüm/komut sözleşmesini belirlemektir.
