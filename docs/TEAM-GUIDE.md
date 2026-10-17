# Ekip için çalışma alanları

Bu teslim klasör iskeleti ve [tek odalı bağlantılı demo](DEMO.md) içerir. Yeni klasörlerin README/docstring dosyaları yerlerini Git'te korur ve sorumluluğu açıklar; özelliklerin uygulanmış olduğu anlamına gelmez. Yeni bağımlılık veya ek servis kurulmadı.

## Hangi iş nerede?

| Çalışma | Başlangıç alanı | Jira referansı |
| --- | --- | --- |
| Frontend teknoloji/iskelet | `frontend/` | SCRUM-25 |
| Backend/veritabanı teknoloji ve iskelet | `backend/`, `compose.yaml`, `infrastructure/` | SCRUM-34, SCRUM-50 |
| Mock üretim kararı ve senaryo girdileri | `data/fixtures/`, `data/scenarios/`, `simulator/generators/` | SCRUM-19, SCRUM-47 |
| SRD ve arayüz/veri sözleşmeleri | `docs/`, `docs/contracts/` | SCRUM-21 |
| Simülasyon gereksinimleri, veri besleme ve modeller | `simulator/models/`, `simulator/generators/`, `simulator/scenarios/` | SCRUM-45, SCRUM-46, SCRUM-27 |
| Simülasyonun ekranda gösterimi | `frontend/src/pages/`, `components/`, `services/`, `types/` | SCRUM-49 |
| ML problemi/model seçimi | `ml/README.md`, `docs/` | SCRUM-48, SCRUM-22 |
| ML veri hazırlama | `ml/preprocessing/` | SCRUM-24 |
| Eğitim ve performans değerlendirmesi | `ml/training/`, `ml/evaluation/` | SCRUM-23 |

Tablo ekran görüntülerindeki iş başlıklarını klasörlere eşler; kişi ataması veya Jira tamamlanma durumu bildirmez. SCRUM-48 ve SCRUM-22 kapsamlarının çakışıp çakışmadığını ilgili ekip üyeleri netleştirmelidir.

## Backend içinde yerleşim

- `app/api/`: gelecekteki oda, ölçüm ve kontrol uç noktaları. Mevcut health uçları `app/main.py` içindedir.
- `app/models/`: kalıcı tablo modelleri; `app/schemas/`: giriş/çıkış doğrulama şemaları.
- `app/messaging/`: gelecekteki MQTT aboneliği ve komut yayını. `app/mqtt.py` bugün yalnız bağlantı kontrolüdür.
- `app/services/`: kontrol, rapor ve tahmin kullanımı gibi uygulama işlemleri.
- `migrations/`: tablo şeması değişiklikleri. Demo için idempotent SQL ile yalnız demo tablosu hazırlanır; genel ürün migration aracı veya ORM eklenmedi.

## Veri ve ML sınırı

`data/` küçük örnek girdileri ve senaryo tanımlarını tutar; çalışan uygulamanın kayıt deposu PostgreSQL'dir. Büyük üretilmiş dosyalar `data/generated/`, eğitim/model çıktıları `ml/artifacts/` altında yerelde tutulabilir; bu iki yol Git tarafından yok sayılır. Dizinler ihtiyaç olduğunda üretici kod tarafından oluşturulur. Başka konuma çıktı yazılırsa o yol ayrıca değerlendirilmelidir.

`ml/` şu an offline çalışma alanıdır; Compose'a eklenmiş bir ML servisi veya çalışır tahmin modeli yoktur. Simülatörün gerçek kişi sayısı değerlendirme etiketi olarak ayrılmalı, canlı tahmin girdisi yapılmamalıdır.

## Başlama ve teslim

1. Repo kökünde `start.cmd` veya `docker compose up --build -d --wait` ile mevcut ortamı açın. Yeni klasörler için ayrı kurulum yoktur.
2. İlgili klasörün README dosyasını okuyun. API/MQTT alanlarını kodlamadan önce `docs/contracts/` taslaklarını ilgili ekiplerle kesinleştirin.
3. Kendi işinizin kodunu ve gerekli bağımlılıklarını ilgili bileşen altında geliştirin. Yeni kök klasör açmadan önce mevcut alanı kontrol edin.
4. Tam Compose akışında kod değişikliklerini almak için yeniden build edin. `data/` ve `ml/` şu an konteynerlere bağlanmış değildir; ilk kullanımda gerekli COPY/mount veya aktarım akışı ayrıca eklenecektir.

Mevcut doğrulamalar `VERIFICATION.md` içinde. Örnek telemetri, tek oda komut döngüsü ve demo tablosu eklendi; kapsamlı mock/simülasyon, ürün tablo şeması ve ML görevleri henüz tamamlanmadı. İskelet sonrası işlev geliştirme ilgili görev sahiplerine aittir.
