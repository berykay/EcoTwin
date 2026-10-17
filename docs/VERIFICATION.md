# Kurulum doğrulaması — 17 Ekim 2026

## Geçen kontroller

- `frontend`: `npm run build` ve `npm run lint` başarılı.
- `backend`: `.venv/Scripts/python.exe -m pytest -q` — 4 test başarılı. Liveness bağımsızlığı, sağlıklı/bozuk readiness ve gerçek Paho ReasonCode tipinin işlenmesi kontrol edildi.
- `docker compose config --quiet`: yapılandırma geçerli.
- Python backend ve simülatör kaynakları derlenebilir.
- Backend yerelde çalıştırıldı: `/api/health` HTTP 200.
- Frontend yerelde çalıştırıldı: `/api/health` proxy üzerinden HTTP 200.
- Bağımlılıklar çalışmadığında `/api/health/ready` HTTP 503 ve `degraded` döndü. Tarayıcıda backend hazır, bağımlılıklar kısmi olarak görüldü.

## Docker ile birlikte çalıştırma — başarılı yeniden deneme

Berkay Docker Desktop'ı açtıktan sonra motor sürümü `28.3.2` yanıt verdi. `docker compose up --build -d --wait` çıkış kodu 0 ile tamamlandı. Frontend, backend, database, broker ve simulator konteynerleri çalışıyor. Backend, database ve broker healthcheck'leri sağlıklı; frontend ve simulator için ayrı Docker healthcheck yoktur, Compose bunların çalışır durumda olmasını bekler.

- `http://127.0.0.1:5173/api/health/ready` HTTP 200 ve `{"status":"ok","database":"ok","mqtt":"ok"}` döndü. Bu sonuç gerçek PostgreSQL SELECT 1 ve MQTT CONNACK kontrollerinden geliyor.
- Simülatör logunda `Simulator skeleton connected to MQTT` görüldü.
- Tarayıcıda EcoTwin açıldı; backend ve hazırlık hazır, veritabanı ve MQTT `ok` olarak görüldü.
- Servisler çalışır durumda bırakıldı. Kapatmak için proje kökünde `docker compose down`; yeniden başlatmak için `start.cmd` veya README komutu.

Ek publish/subscribe ve broker'ı geçici durdurup toparlanmayı sınayan komut araç güvenlik denetimince reddedildi; komut çalışmadı ve bu iki senaryo doğrulanmış sayılmıyor. İlk bağlantı iskeleti doğrulandı; fizik simülasyonu ve uçtan uca sensör/komut döngüsü sonraki aşamalardır.

## Önceki engel — artık etkin değil

İlk denemede Docker Desktop, `Docker/run/dockerInference` geçici soket dosyasına erişim hatasıyla kapanmıştı. Geçici soketi yeniden adlandırma Windows erişim hatası verdi; silme araç güvenlik denetimince engellendi. Dosya silinmedi, fabrika ayarlarına dönülmedi ve mevcut veritabanı/volume verilerine dokunulmadı. Kullanıcının Docker'ı açması sonrasında yeniden deneme başarılı oldu; sorunun kök nedeninin kalıcı olarak giderildiği ayrıca kanıtlanmadı.

Not: Test çalışmasında Starlette/TestClient ile httpx kullanımına ilişkin bir deprecation uyarısı var; dört test de başarılı. 8 GB/600 kat simülasyon performansı henüz ölçülmedi.
