# Doğrulama kaydı

Projede yapılan doğrulamaların kaydı; en yenisi üstte. Testlerin nasıl çalıştırılacağı kök README'deki "Testler" bölümündedir.

## 2 Aralık 2026: gereksinim denetimi sonrası ölçümler (TS-08, UR-OC-02/08, UR-PM-01..03)

`fix/review-gaps-2` dalı (PR #27 üstüne), Docker'sız: PostgreSQL 16, Python MQTT broker (amqtt), backend, simülatör ve Vite doğrudan süreç olarak; Linux, 2 çekirdek. Birim testleri: backend 218 (veritabanı dahil), simülatör 134, ml 8, `alembic` 0001→0009 ileri/geri, frontend `tsc` ve `lint` temiz.

**Haftalık koşu** `twin-mock-w46-20261202-095505` (mock-w46, kural tabanlı mod, 600×) ve `baseline-mock-w46-20261202-101410`:

| Ölçüt | Sonuç |
| --- | --- |
| UR-PF-05 süre | 18 dk 21 s (09:55:05 → 10:13:26), adım p95 8,7 ms |
| UR-OC-01 tahmin yaşı | koşu boyunca 1 adım (`occupancy_step` = adım − 1); 17 atlanan adım, hepsi ilk 30 dk'da |
| UR-CN-01 bellek (TS-08, ilk ölçüm) | backend + tahminci süreci en çok 1,13 GB (medyan 1,02 GB), PostgreSQL en çok 0,68 GB, simülatör 33 MB, broker 38 MB; toplam en çok **1,8 GB** (8 GB sınırının çok altında; Docker'da imaj yükü hariç) |
| Enerji | ikiz 126,2 kWh, baseline 240,5 kWh, **%47,5 tasarruf** (README: %47,8) |
| Konfor, en kötü oda | %91,1 (Ofis 3); derslikler %98,9–99,8 |
| CO₂ / PM2.5, en kötü oda | %91,3 / %92,4 |

**UR-PM-01..03, `run_metrics`:** ReportingEvaluation koşu sırasında 7 günün enerjisini (24:00'te) ve haftanın uyumunu (koşu bitince) yazdı (`source: twin`); `POST /api/runs/{id}/evaluation-log` her iki koşu için 63 gün + 9 hafta satırı yazdı (`source: evaluation_log`). İkizin kendi doluluk durumuna göre saydığı günlük enerji Evaluation Log'dakiyle 0,03 kWh içinde örtüşür (26,76 / 26,73 kWh Pazartesi); haftalık uyum ikizin kendi dolu dakikalarıyla (ör. Derslik 1 konfor 0,964, gerçek 0,989) gerçek sayıya göre olanın 2–8 puan yakınında.

**UR-OC-02 / UR-OC-08 (Evaluation Log'a karşı, `occupancy_estimates`):**

| Model | Derslik 1 ±2 içinde | Derslik 2 | Ofisler | UR-OC-08 geçen ders | ortalama bağıl hata |
| --- | --- | --- | --- | --- | --- |
| Eski (katılım %68–90 ile eğitilmiş, 23 Kas) | %77,7 | %50,2 | %100 | 11/15 (%73) | %14,1 |
| Yeni (katılım %50–100, 12 hafta, 1.226 ağaç) | %65,6 | %77,1 | %100 | **13/15 (%87) ✓** | %13,4 |

| Yeni, 24 karışık hafta (12 baseline + 12 kural tabanlı `tools.run_rules`, 555 ağaç) — **depodaki model** | %75,9 | %74,0 | %100 | 13/15 (%87) ✓ | **%9,2** |

Bulgu: gecikme düzeltmesi (PR #27) derslik skorlarını değiştirmedi (bir dakikalık kaymayla %75,4 / %49,1); eksik, eğitim verisinin dağılımındaydı. mock-w46'da Salı Derslik 2'ye 40/40 (%100), Cuma 9/15 (%62) geliyor; %68–90 katılımla eğitilen model Expected Headcount'a yapışıp Salı −5,2, Cuma +5,0 kişi sapıyordu. Katılım aralığı %50–100'e açılıp yeniden eğitilince Salı −0,8'e indi; Cuma'nın 15 kişilik dersi (gerçek 9) hâlâ +5. Kütle dengesi canlıda yardımcı olmuyor (MAE 4,8; ders içi ±2 oranı %47; havalandırmanın 900 ppm'de açılıp kapanması eğimi bozuyor). Eğitim verisinin yarısı kural tabanlı kontrol altında üretilince (havalandırma 900/700 ppm'de, canlıdaki gibi) iki derslik dengelendi ve bağıl hata %14'ten %9'a indi; üretilen test haftalarında (s23 baseline, s24 kural) %82,8 / %92,1. mock-w46'da UR-OC-02 iki derslikte de %80'in 4–6 puan altında; UR-OC-08 geçiyor. 48 haftayla deneme 8 GB'ta belleğe sığmadı (9,4 M satır). Depodaki model 24 haftalık olan.

**UR-OC-07:** derslik derste 1.650 dakika `co2_headcount` aldı; kapasite anomalisi (eşik kapasite × 1,2, havalandırma değişince güven düşük) bu koşuda açılmadı.

## 30 Kasım 2026: gözden geçirme, broker kesintisi

`main` (`dfb0c57`, PR #25 dahil) temiz bir klonda, Windows 11, Docker Desktop 29.9.2, Python 3.12 (yerel testler) ve Python 3.11 (Docker imajları) ile.

**Birim testleri:**

| Paket | Sonuç |
| --- | --- |
| Backend | 200 test geçti (veritabanı testleri Docker'daki PostgreSQL ile) |
| Simülatör | 134 test geçti, gerçek broker testi dahil (`MQTT_TEST_HOST=127.0.0.1`) |
| Veri üretimi (`data/generation`) | 7 test geçti |
| ML (`ml/tests`) | 4 test geçti |
| Frontend | `npm run build` ve `npm run lint` hatasız |
| Şema | `alembic history` 0001→0007 tek zincir; `alembic check` modellerle veritabanı arasında fark bulmadı |

Bu turda düzeltilenler:

- `simulator/tests/test_twin_run.py`: proje OneDrive klasöründeyken dört test geçici klasörü silemeyip hata veriyordu (OneDrive klasörleri salt okunur işaretler, `copytree` bunu kopyaya taşıyordu). Test artık yalnız dosya içeriklerini kopyalar.
- `ml/preprocessing/features.py`: pandas'ın kaldıracağı `Series.dt.weekday` yerine `dt.day_of_week` (aynı değerler).
- Ayarlar sayfası: arayüzün kendi denetimi backend'inkinden gevşekti (CO₂ sınırı için yalnız "> 0"); artık backend ile aynı (CO₂ 400 ppm'den büyük ve en çok 5000, PM2.5 en çok 500, müdahale süresi tam sayı ve 1–1440 dk).
- `simulator/tests/test_lockstep.py`: `test_step_lasts_at_least_its_minimum_time` Windows'ta arada bir 0,188 s ölçüp düşüyordu. Python 3.12'de Windows'ta `time.monotonic()` 15,6 ms'de bir ilerler, `time.sleep()` ise hassastır; ölçülen süre gerçek adımdan bir saat tıkı kısa çıkabiliyor. Test artık bir tık pay bırakır (lockstep kodu değişmedi).
- Migration dosyası `007_run_paused.py` → `0007_run_paused.py` (revizyon kimliği değişmedi).
- Belgeler koda göre güncellendi: kök README veritabanı tablosu, backend ve migration README'leri, DEMO, TEAM-GUIDE, sözleşme taslakları, `data/` ve `infrastructure/` README'leri, frontend README'leri, dashboard sözleşmesindeki örnek JSON ve ayar sınırları.

**Docker'da uçtan uca:**

- `docker compose config --quiet` geçerli; `docker compose up --build -d --wait` çıkış kodu 0, altı servis çalışıyor, `/api/health/ready` HTTP 200 (`database: ok`, `mqtt: ok`).
- `scripts/verify_demo.py` geçti.
- Arayüzün tarayıcı kontrollerinin API karşılıkları, 44/44: Operatör, oda kullanıcısı (büyük/küçük harf ve boşluk duyarsız şifre) ve izleyici girişi; yanlış şifre 401; ayarlar okuma açık, oda kullanıcısı 403, belirteçsiz 401, Operatör kaydı, ters konfor bandı 422; bilinmeyen senaryo 404; baseline koşusu bitti; ikinci ikiz koşusu 409; duraklatma (simüle saat durur, kat `live` ve `paused`), duraklatılmışken ileri sarma 409, sürdürme, bir saat ileri sarma; başka odaya müdahale 403, kendi odasına müdahale 201 ve ayar değerinin 26 °C'ye kırpılması, aynı cihaza ikinci müdahale 409, Operatör müdahalesi 403, iptal edilen müdahalenin `ended_by` ile kayıtta kalması; bütün okuma uçları 200; önerilerde `reason_code`; doluluk modeli çalışıyor; koşu sürerken karşılaştırma 409.
- Headless Chrome ile dokuz sayfa (`#/kat`, `#/oda/office-3`, `#/gecmis`, `#/enerji`, `#/karsilastirma`, `#/alarmlar`, `#/ayarlar`, `#/demo`, `#/simulasyon`) açıldı; konsolda hata yok.
- **Broker kesintisi ve toparlanma (SDD TS-04'ün ikinci yarısı; 21 Kasım'da açık kalmıştı):** 60× ikiz koşusu sırasında broker durduruldu: `/api/health/ready` 503, EcoTwin Degraded, kat `live: false`, adım ilerlemedi, bağlantı alarmı açıldı. Broker başlatılınca koşu kaldığı adımdan sürdü, Degraded bitti, hazırlık 200 oldu ve bağlantı alarmı 5 simüle dakika sonra kapandı (UR-AL-05). 13/13 kontrol geçti.

**Haftalık koşu** (mock-w46, öngörülü mod, doluluk modeliyle, aynı senaryonun yeni baseline koşusuna karşı; baseline 240,5 kWh): `twin-mock-w46-20261130-120851` 137,1 kWh (%43,0 tasarruf); ofis konforu %94,5–99,5, derslik %100; CO₂ en kötü %92,4 (Derslik 2), PM2.5 en kötü %98,3; alarmlar: 21 pencere, 15 sessiz sensör, 6 konfor, 1 takılı sensör. Koşuda test için bir saat ileri sarıldı; 59 adım karşılaştırma dışında kaldı. Sonuç README'deki 23 Kasım ölçümüyle (137,6 kWh, %42,8) örtüşür.

Bu koşu sırasında bilgisayar yaklaşık 47 dakika uykuya geçti; lockstep sayesinde koşu bozulmadı (Degraded olmadı, mesaj kaybı yok), ama toplam süre UR-PF-05 ölçümü sayılmaz. Uyku dışındaki adım hızı saniyede 9,9 adımdı: bir hafta (10.080 adım) yaklaşık 17 dakika (UR-PF-05: en çok 20 dk).

**21 Kasım'daki açık maddelerin durumu:** doluluk modeli artık depoda ve Docker imajında (backend onsuz başlamaz); manuel ve kural tabanlı mod arızalı senaryoyla 23 Kasım'da koşuldu (sonuçlar kök README'de); broker kesintisi yukarıda sınandı.

**Doğrulanmayan:** Tarayıcıda tıklamalı etkileşimler (giriş penceresi, düğmeler) bu turda elle denenmedi; aynı işlemler API üzerinden sınandı. Backend testlerinde Starlette'in `httpx` kullanımına ilişkin deprecation uyarısı sürüyor (testleri etkilemiyor).

## 21 Kasım 2026: tam kat, arızalı senaryo

**Birim testleri** (`main`, açık PR'lar hariç):

| Paket | Sonuç |
| --- | --- |
| Backend | 196 test geçti (veritabanı testleri Docker'daki PostgreSQL ile) |
| Simülatör | 131 test geçti; gerçek broker testi `MQTT_TEST_HOST=127.0.0.1` ile ayrıca koşuldu, o da geçti |
| Veri üretimi (`data/generation`) | 7 test geçti |
| ML (`ml/tests`) | 4 test geçti |
| Frontend | `npm run build` ve `npm run lint` hatasız |

**Docker'da uçtan uca** (`main` ile açık PR'lar #22 ve #23 birlikte kuruldu):

- `scripts/verify_demo.py` geçti: tek odalı demo hâlâ çalışıyor (havalandırma komutu onaylandı, CO₂ beklenen yönde değişti, önceki durum geri yüklendi).
- Tarayıcıda (headless Chrome) 30 kontrol geçti: Operatör girişi ve yanlış şifrenin reddi; Demo sayfasında ikiz koşusu başlatma, duraklatma (simüle saat durur, ileri sarma düğmeleri kapanır, backend ileri sarmayı 409 ile reddeder), sürdürme ve bir saat ileri sarma; ayarların kaydı; oda kullanıcısının müdahalesi ve başka odada müdahale formunun görünmemesi; karşılaştırma raporu; İngilizce sayfalar; konsolda hata olmaması.
- mock-w46 senaryosunda bir simüle hafta 600× hızda 17–18 dakikada bitti (UR-PF-05: en çok 20 dk). Baseline koşusu yaklaşık 2 saniye sürer.

**Haftalık koşular** (mock-w46, öngörülü mod, aynı baseline koşusuna karşı; baseline 240,5 kWh):

| Kod | Koşu | Enerji (tasarruf) | Alarmlar |
| --- | --- | --- | --- |
| `main` (#20 arızalarıyla) | `twin-mock-w46-20261120-125432` | 93,99 kWh (%60,9) | 15 sessiz sensör, 1 yanlış takılı sensör, 12 pencere |
| + #22 | `twin-mock-w46-20261121-074302` | 95,14 kWh (%60,4) | 15 sessiz sensör, 12 pencere |
| + #22 + #23 | `twin-mock-w46-20261121-104627` | 94,19 kWh (%60,8) | 15 sessiz sensör, 1 takılı sensör (dolu ofiste, doğru), 12 pencere |

Üç koşuda da ders başında oda konfor bandında (UR-PF-06: 15/15), ofis konforu %90,2–96,5, CO₂ ve PM2.5 ölçütleri aynı.

**Doğrulanmayan ya da açık kalan:**

- Doluluk modeli (`ml/artifacts/`) Docker imajında yok; backend yedek kuralla çalıştı. Bu yüzden bölüm başkanı odasının konforu %28 (tek kişi algılanmıyor). Model eklenince dört mod (baseline, manuel, kural tabanlı, öngörülü) yeniden karşılaştırılacak.
- Kural tabanlı ve manuel mod arızalı senaryoyla henüz yeniden koşulmadı.
- Broker kesintisi ve toparlanma (SDD TS-04'ün ikinci yarısı) elle sınanmadı.

## 17–18 Ekim 2026: kurulum ve tek odalı demo (tarihsel)

Aşağıdaki kayıtlar projenin ilk iskeletine aittir; test sayıları ve kapsam o günkü duruma göredir.

### Geçen kontroller

- `frontend`: `npm run build` ve `npm run lint` başarılı.
- `backend`: `.venv/Scripts/python.exe -m pytest -q` — 4 test başarılı. Liveness bağımsızlığı, sağlıklı/bozuk readiness ve gerçek Paho ReasonCode tipinin işlenmesi kontrol edildi.
- `docker compose config --quiet`: yapılandırma geçerli.
- Python backend ve simülatör kaynakları derlenebilir.
- Backend yerelde çalıştırıldı: `/api/health` HTTP 200.
- Frontend yerelde çalıştırıldı: `/api/health` proxy üzerinden HTTP 200.
- Bağımlılıklar çalışmadığında `/api/health/ready` HTTP 503 ve `degraded` döndü. Tarayıcıda backend hazır, bağımlılıklar kısmi olarak görüldü.

### Docker ile birlikte çalıştırma — başarılı yeniden deneme

Berkay Docker Desktop'ı açtıktan sonra motor sürümü `28.3.2` yanıt verdi. `docker compose up --build -d --wait` çıkış kodu 0 ile tamamlandı. Frontend, backend, database, broker ve simulator konteynerleri çalışıyor. Backend, database ve broker healthcheck'leri sağlıklı; frontend ve simulator için ayrı Docker healthcheck yoktur, Compose bunların çalışır durumda olmasını bekler.

- `http://127.0.0.1:5173/api/health/ready` HTTP 200 ve `{"status":"ok","database":"ok","mqtt":"ok"}` döndü. Bu sonuç gerçek PostgreSQL SELECT 1 ve MQTT CONNACK kontrollerinden geliyor.
- Simülatör logunda `Simulator skeleton connected to MQTT` görüldü.
- Tarayıcıda EcoTwin açıldı; backend ve hazırlık hazır, veritabanı ve MQTT `ok` olarak görüldü.
- Servisler çalışır durumda bırakıldı. Kapatmak için proje kökünde `docker compose down`; yeniden başlatmak için `start.cmd` veya README komutu.

Ek publish/subscribe ve broker'ı geçici durdurup toparlanmayı sınayan komut araç güvenlik denetimince reddedildi; komut çalışmadı ve bu iki senaryo doğrulanmış sayılmıyor. İlk bağlantı iskeleti doğrulandı; fizik simülasyonu ve uçtan uca sensör/komut döngüsü sonraki aşamalardır.

### Önceki engel — artık etkin değil

İlk denemede Docker Desktop, `Docker/run/dockerInference` geçici soket dosyasına erişim hatasıyla kapanmıştı. Geçici soketi yeniden adlandırma Windows erişim hatası verdi; silme araç güvenlik denetimince engellendi. Dosya silinmedi, fabrika ayarlarına dönülmedi ve mevcut veritabanı/volume verilerine dokunulmadı. Kullanıcının Docker'ı açması sonrasında yeniden deneme başarılı oldu; sorunun kök nedeninin kalıcı olarak giderildiği ayrıca kanıtlanmadı.

Not: Test çalışmasında Starlette/TestClient ile httpx kullanımına ilişkin bir deprecation uyarısı var; dört test de başarılı. 8 GB/600 kat simülasyon performansı henüz ölçülmedi.

### Klasör iskeletinin genişletilmesi — 18 Ekim 2026

- Backend mevcut pytest paketi: 4 test geçti; önceden görülen deprecation uyarısı sürüyor.
- Frontend build ve lint geçti; backend/simülatör/ML Python kaynakları derlendi.
- Compose yapılandırması geçerli. Halihazırda çalışan beş servisin durumları kontrol edildi: backend, database ve broker sağlıklı; frontend ve simulator çalışıyor.
- Bu değişiklikler README dosyaları ve başlangıç paketlerinden oluşuyor; çalışan servis girişleri, Compose ve bağımlılıklar değiştirilmedi. Bu tur konteyner imajları yeniden derlenmedi.
- `data/generated/` ve `ml/artifacts/` Git ignore kuralları doğrulandı. Başlangıç sözleşmeleri taslaktır; mock üretimi, eğitim, tablolar veya sensör/komut akışı için başarı iddiası yoktur.

### Tek odalı bağlantılı demo — 18 Ekim 2026

Bu bölüm önceki yalnız iskelet kapsamının üzerine eklenen demoyu doğrular.

- Backend: 15 pytest testi geçti; önceden görülen Starlette/httpx uyarısı sürüyor. Simülatör: 3 unittest geçti. Frontend: build/lint geçti.
- `docker compose up --build -d --wait` başarılı; backend/frontend/simulator imajları güncellendi, mevcut PostgreSQL volume'ü korundu. Beş servis çalışıyor; backend, broker ve database sağlıklı.
- `py -3 scripts/verify_demo.py` frontend proxy üzerinden gerçek API/MQTT/PostgreSQL akışını geçti: açma komutunun kimliği geri döndü ve iki adımda CO2 100 ppm düştü; kapama komutunda 24 ppm yükseldi. Script önceki cihaz durumunu geri yükledi.
- Çalışan backend içinden gerçek `TelemetryStore.insert` ile aynı run/sequence tekrarının reddedildiği doğrulandı. SQL sayımında 18 kayıt/18 benzersiz run-sequence vardı. Son değer/geçmiş aynı run ve aynı son kayıt sınırını kullandı.
- Backend yeniden başlatıldığında aynı run ve önceki ölçüm geçmişte korundu. Simülatör yeniden başlatıldığında yeni run oluştu; ekranda yeni run geçmişi ayrıldı, SQL'de eski ve yeni run kayıtları birlikte korundu.
- Tarayıcıda düğme önce ölçüm onayı bekliyor durumunu, ardından açık cihazı ve doğrulama mesajını gösterdi. CO2 kartı ve grafik güncellendi; 2B derslik görünümü incelendi.
- Simülatör kısa süre duraklatıldığında API stale=true döndü, arayüz canlı yerine ölçüm bekleniyor gösterdi ve komut düğmesi devre dışı kaldı. Simülatör devam ettirilince canlı görünüm geri geldi. Servisler çalışır bırakıldı.
- Bu örnek kalibre edilmiş fizik, gerçek ML/doluluk tahmini, çok oda veya ürün baseline başarısı kanıtlamaz. Broker kesintisi/toparlanma ayrıca sınanmadı.
