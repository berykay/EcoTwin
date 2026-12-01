# İlk iskelet: kapsam ve kararlar

> Bu belge projenin ilk iskeletinin (Ekim 2026) teknoloji kararlarını ve o günkü kapsamını kaydeder. "Henüz yok" ya da "sonraya bırakıldı" denen işlerin çoğu sonra yapıldı: ürün tabloları (Alembic), tam kat simülatörü, kontrol modları, doluluk tahmini, giriş ve roller, TR/EN arayüz, geçmiş ve baseline karşılaştırması. Güncel durum, servisler ve sonuçlar kök [README](../README.md)'dedir.

## Teknolojiler

- React + TypeScript + Vite: tarayıcıdaki dashboard için küçük başlangıç.
- Python + FastAPI: API ve sonraki hesaplama modelleri için Python çalışma alanı.
- PostgreSQL 17: oda, senaryo ve zaman damgalı ölçümler için tek veritabanı. Ürün tabloları henüz yok; tek oda örneği için idempotent SQL ile demo tablosu hazırlanır.
- MQTT + Eclipse Mosquitto 2: simülatör ve backend arasındaki gelecekteki çift yönlü mesajlaşma sınırı.
- Docker Compose: servisleri birlikte yerelde başlatma (bugün altı servis: database, broker, backend, frontend, simulator, demo-simulator).

Frontend Node 22, backend ve simülatör Python 3.11 kullanır. npm kilit dosyası frontend bağımlılıklarını sabitler. Docker imaj etiketleri güvenlik güncellemeleri alabilir; birebir imaj tekrarı gerekiyorsa ileride doğrulanan digest'ler sabitlenmelidir.

## Aşamalı teslim

1. Frontend ve backend başlangıçları; frontend'den gerçek API sağlık kontrolü.
2. PostgreSQL ve MQTT broker; backend'den gerçek bağlantı doğrulaması.
3. Simülatör giriş noktası; broker bağlantısı ve düzgün kapanış. Sonraki demo genişletmesi örnek telemetri/komut döngüsünü ekler.
4. Compose ile birlikte çalıştırma, kontroller ve ekip README dosyaları.

## Ekip için sonraki işler

İsim bazında görev atanmadı. Frontend ekibi ekranları; backend ekibi API/veri/kontrol modüllerini; simülasyon ekibi oda ve cihaz modellerini geliştirebilir. API ve MQTT mesaj sözleşmeleri değişmeden önce ilgili ekipler anlaşmalıdır.

İlk özellik geliştirmeden önce oda kimliklerini, ölçüm birimlerini, senaryo/run kimliklerini ve mesaj biçimini kararlaştırın. Simülatörün bildiği gerçek kişi sayısını kontrol algoritmasına vermeyin; bu veri yalnız değerlendirme için ayrılmalıdır.

Gereksinim dosyasında açıklığa kavuşturulacak noktalar: bir dakikalık simülasyon adımıyla beş saniyelik güncellik hedefinin ilişkisi; simülasyon zamanı ve gerçek zaman ayrımı; tahmine dayalı kontrolün zorunlu kapsamı; özel zaman serisi veritabanı beklentisi. 8 GB RAM ve 600 kat hız hedefi bu iskeletin doğruladığı bir performans iddiası değildir.

## Bilerek sonraya bırakılanlar

2B kat planı, sensör üretimi, fizik denklemleri, kontrol/tahmin modelleri, kalıcı uygulama tabloları, kimlik doğrulama/yetkilendirme, Türkçe/İngilizce ürün arayüzü, tarihçe ve baseline karşılaştırması. Başlangıç ekranındaki bağlantı durumu tamamlanmış dashboard değildir.

## Genişletilmiş klasör iskeleti

Backend API/model/şema/mesajlaşma/servis paketleri, migration alanı; simülatör model/üretici/senaryo paketleri; frontend bileşen/sayfa/API/tip alanları; `data/`, `ml/` ve `docs/contracts/` başlangıçları eklendi. İşlev uygulanmadan görev alanları hazırlandı; yeni bağımlılık ve servis yok. Ayrıntılı yerleşim ve Jira eşlemesi [TEAM-GUIDE.md](TEAM-GUIDE.md) içinde.

## Tek odalı örnek

İskelet üzerine örnek telemetri, PostgreSQL kaydı, API, küçük oda arayüzü ve havalandırma komut döngüsü eklendi. Ürün gereksinimlerinin tamamlandığı anlamına gelmez. [Çalıştırma ve sınırlar](DEMO.md).
