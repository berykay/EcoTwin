# Altyapı ayarları

`mosquitto/mosquitto.conf` yerel MQTT broker ayarlarını tutar. Servisleri birleştiren dosya proje kökündeki `compose.yaml` dosyasıdır.

PostgreSQL kayıtları `postgres_data` Docker volume'ünde yaşar. Bu klasör veri dosyaları veya SQL tabloları için değildir: tablo modelleri `backend/app/models/`, şema değişiklikleri `backend/migrations/`, örnek girdiler ise kökteki `data/` alanına aittir.

İlk iskeletin yerel bağlantı ayarları hazırdır. Uygulama tabloları, veri aktarım işleri ve kalıcı MQTT aboneliği henüz uygulanmadı.
