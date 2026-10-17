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

## Klasör iskeletinin genişletilmesi — 18 Ekim 2026

- Backend mevcut pytest paketi: 4 test geçti; önceden görülen deprecation uyarısı sürüyor.
- Frontend build ve lint geçti; backend/simülatör/ML Python kaynakları derlendi.
- Compose yapılandırması geçerli. Halihazırda çalışan beş servisin durumları kontrol edildi: backend, database ve broker sağlıklı; frontend ve simulator çalışıyor.
- Bu değişiklikler README dosyaları ve başlangıç paketlerinden oluşuyor; çalışan servis girişleri, Compose ve bağımlılıklar değiştirilmedi. Bu tur konteyner imajları yeniden derlenmedi.
- `data/generated/` ve `ml/artifacts/` Git ignore kuralları doğrulandı. Başlangıç sözleşmeleri taslaktır; mock üretimi, eğitim, tablolar veya sensör/komut akışı için başarı iddiası yoktur.

## Tek odalı bağlantılı demo — 18 Ekim 2026

Bu bölüm önceki yalnız iskelet kapsamının üzerine eklenen demoyu doğrular.

- Backend: 15 pytest testi geçti; önceden görülen Starlette/httpx uyarısı sürüyor. Simülatör: 3 unittest geçti. Frontend: build/lint geçti.
- `docker compose up --build -d --wait` başarılı; backend/frontend/simulator imajları güncellendi, mevcut PostgreSQL volume'ü korundu. Beş servis çalışıyor; backend, broker ve database sağlıklı.
- `py -3 scripts/verify_demo.py` frontend proxy üzerinden gerçek API/MQTT/PostgreSQL akışını geçti: açma komutunun kimliği geri döndü ve iki adımda CO2 100 ppm düştü; kapama komutunda 24 ppm yükseldi. Script önceki cihaz durumunu geri yükledi.
- Çalışan backend içinden gerçek `TelemetryStore.insert` ile aynı run/sequence tekrarının reddedildiği doğrulandı. SQL sayımında 18 kayıt/18 benzersiz run-sequence vardı. Son değer/geçmiş aynı run ve aynı son kayıt sınırını kullandı.
- Backend yeniden başlatıldığında aynı run ve önceki ölçüm geçmişte korundu. Simülatör yeniden başlatıldığında yeni run oluştu; ekranda yeni run geçmişi ayrıldı, SQL'de eski ve yeni run kayıtları birlikte korundu.
- Tarayıcıda düğme önce ölçüm onayı bekliyor durumunu, ardından açık cihazı ve doğrulama mesajını gösterdi. CO2 kartı ve grafik güncellendi; 2B derslik görünümü incelendi.
- Simülatör kısa süre duraklatıldığında API stale=true döndü, arayüz canlı yerine ölçüm bekleniyor gösterdi ve komut düğmesi devre dışı kaldı. Simülatör devam ettirilince canlı görünüm geri geldi. Servisler çalışır bırakıldı.
- Bu örnek kalibre edilmiş fizik, gerçek ML/doluluk tahmini, çok oda veya ürün baseline başarısı kanıtlamaz. Broker kesintisi/toparlanma ayrıca sınanmadı.
