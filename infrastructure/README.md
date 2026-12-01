# Altyapı ayarları

`mosquitto/mosquitto.conf` yerel MQTT broker ayarlarını tutar (MQTT 3.1.1, anonim, yalnız yerel kullanım için). Servisleri birleştiren dosya proje kökündeki `compose.yaml`'dır.

PostgreSQL kayıtları `postgres_data` Docker volume'ünde yaşar. Tablo modelleri `backend/app/models/`, şema değişiklikleri (Alembic) `backend/alembic/versions/` altındadır; backend imajı açılışta `alembic upgrade head` çalıştırır. Senaryo girdileri kökteki `data/` klasöründedir.

Portlar yalnız `127.0.0.1`'e açıktır. İnternete açmayın.
