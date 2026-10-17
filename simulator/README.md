# Simülatör iskeleti

Bu uygulama yalnızca MQTT bağlantısını açar, bağlantı durumunu loglar ve kapanış sinyallerini işler. Sensör verisi, fizik modeli veya kontrol algoritması henüz yoktur.

Docker ile kök klasörde `docker compose up --build` komutuna dahildir.

Yerelde çalıştırmak için bu klasörde:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

Önce broker çalışmalıdır. Varsayılan adres `localhost:1883`; `MQTT_HOST` ve `MQTT_PORT` ile değiştirilebilir. Çıkış: Ctrl+C. Sonraki iş, simülasyon saati ve ölçüm/komut sözleşmesini belirlemektir.
