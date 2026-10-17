# EcoTwin

Bilgisayar mühendisliği bölümünün bir katı için dijital ikiz ders projesi. Bu sürüm, geliştirme iskeleti ve tek odalı bağlantılı örnek demo içerir.

## Hızlı başlangıç

Gerekenler: Docker Engine ve Docker Compose; Windows'ta çalışan Docker Desktop ve WSL 2. Yalnız Docker ile başlatmak için ayrıca Node.js, Python veya PostgreSQL kurmak gerekmez. İlk çalıştırmada internetten imaj ve bağımlılıklar indirilir.

Windows'ta `start.cmd` dosyasına çift tıklayabilirsiniz. Servisler hazır olduğunda tarayıcı açılır. Eşdeğer terminal komutu aşağıdadır.

Depoyu indirdiğiniz üst klasörden PowerShell'de:

```powershell
cd EcoTwin
docker compose up --build -d --wait
```

- Başlangıç ekranı: http://localhost:5173
- Backend API belgesi: http://localhost:8000/docs
- Uygulama sağlık kontrolü: http://localhost:8000/api/health
- PostgreSQL ve MQTT bağlantı kontrolü: http://localhost:8000/api/health/ready

`--wait` temel bağımlılıkların sağlıklı olmasını bekler; ilk imaj indirmesi zaman alabilir. Hata durumunda `docker compose ps` ve `docker compose logs --tail 100` kullanın.

```powershell
docker compose logs -f simulator
docker compose down
```

`down` PostgreSQL verisini silmez. Veriler `postgres_data` adlı Docker volume'ünde tutulur. Verileri silmek istemiyorsanız `down -v` kullanmayın. Her geliştirici kendi yerel veritabanını çalıştırır; bu kurulum ortak bir çevrimiçi sunucu değildir.

## Yapı ve çalışma alanları

| Klasör | Sorumluluk |
| --- | --- |
| `frontend/` | React, TypeScript ve Vite; kullanıcı ekranları ve ileride 2B kat planı |
| `backend/` | FastAPI; API, veri erişimi ve ileride tahmin/kontrol modülleri |
| `simulator/` | Python; örnek oda telemetrisi ve havalandırma komutuna tepki |
| `data/` | Küçük örnek girdiler, senaryo tanımları ve hava verisi kaynakları; çalışan veritabanı değildir |
| `ml/` | Veri hazırlama, eğitim ve değerlendirme için başlangıç paketleri; model henüz yok |
| `infrastructure/` | Mosquitto yapılandırması; servisleri kökteki Compose birleştirir |
| `docs/` | Teknoloji kararları, aşamalar ve ekip için geliştirme sınırları |

Frontend `/api` üzerinden son örnek ölçümleri ve geçmişi okur. Simülatör MQTT ile örnek sıcaklık/CO2 ve havalandırma durumu yayınlar; backend bunları PostgreSQL'e kaydeder. Ekrandaki havalandırma komutu MQTT üzerinden simülatöre gider, sonraki ölçümlerde cihaz durumu ve CO2 eğilimi değişir. Ayrıntılı kullanım: [docs/DEMO.md](docs/DEMO.md).

## Yerel geliştirme

Yalnız altyapıyı Docker'da açmak için `docker compose up -d database broker`; frontend ve backend'i kendi README dosyalarına göre çalıştırın. Frontend geliştirme sunucusu kod değişikliklerini otomatik yansıtır. Tam Compose akışında uygulama kodu değiştiğinde `docker compose up --build -d --wait` ile yeniden derleyin.

Varsayılan yerel veritabanı: `localhost:5433`, veritabanı: `ecotwin`, kullanıcı: `ecotwin`, parola: `ecotwin_local`. Konteyner içinde PostgreSQL standart 5432 portunu kullanır; bilgisayarda mevcut PostgreSQL ile çakışmaması için dış port 5433 seçildi. İsterseniz `.env.example` dosyasını `.env` adıyla kopyalayın. İlk veritabanı oluşturulduktan sonra `.env` parolasını değiştirmek mevcut volume'deki parolayı otomatik değiştirmez. Kullanılan dış portlar: 5173, 8000, 5433, 1883; başka uygulamalar kullanıyorsa başlatmadan önce çakışmayı giderin.

## Yerel kullanım sınırı

Bu iskelet ücretsiz yerel geliştirme içindir; bulut, ücretli API veya gerçek öğrenci verisi gerektirmez. Servis portları yalnız `127.0.0.1` üzerinden açılır. Broker anonim bağlantı kabul eder ve veritabanının varsayılan parolası örnektir. Bu ayarlarla internete yayınlamayın; `.env` dosyasını Git'e eklemeyin. Docker Desktop eğitim amaçlı ücretsiz olsa da kendisi tamamen açık kaynaklı bir uygulama değildir; uygulama servisleri Docker Engine/Compose üzerinde çalışır.

Aşama ve kararlar: [docs/SETUP.md](docs/SETUP.md).

Gerçek test sonuçları: [docs/VERIFICATION.md](docs/VERIFICATION.md). Docker ile beş servisin başlatılması, frontend–backend bağlantısı, PostgreSQL ve MQTT bağlantıları doğrulandı. İlk Docker açılış engeli başarılı yeniden denemeyle aşıldı.

Ekip çalışma alanları ve Jira eşlemesi: [docs/TEAM-GUIDE.md](docs/TEAM-GUIDE.md). Ürün geneli için paketler ve sözleşmeler başlangıç alanlarıdır; ML henüz uygulanmadı. Tek odalık örnek için dar bir [demo sözleşmesi](docs/contracts/demo-v1.md) ve demo tablosu kullanılır; genel ürün sözleşmeleri taslaktır.
