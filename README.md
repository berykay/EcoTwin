# EcoTwin

We built a program that runs a building's heating and air by itself. It is never told how many people are in a room: it works that out and switches things on only where they are needed.

**[Watch it run in your browser](https://berykay.github.io/EcoTwin/)**, nothing to install.

<a href="https://berykay.github.io/EcoTwin/"><picture><source srcset="docs/images/demo-dark.webp" media="(prefers-color-scheme: dark)"><img src="docs/images/demo-light.webp" alt="The floor on Monday at 11:00: on the left the building with 59 people, on the right its digital twin, which guesses 55" width="100%"></picture></a>

1. **The building.** A university floor with seven offices and two classrooms. People come and go.
2. **Sensors** report the temperature and the air of every room. A card reader and the timetable help too.
3. **The digital twin** is a live copy of the floor inside our program. From those reports it guesses who is where.
4. **Commands** go back to the building: heat this room before the class, air that one, switch the empty one off.

**The result:** in one recorded week it used 40% less energy than a fixed 08:00 to 18:00 schedule (143.3 instead of 240.5 kWh), and people were at a comfortable temperature 98% of the time instead of practically always.

## The program

The picture above is simplified. This is the real screen at the same moment:

<picture><source srcset="demo/interface-dark.webp" media="(prefers-color-scheme: dark)"><img src="demo/interface-light.webp" alt="The live floor page: every room with its temperature, the estimated people and the devices that are on" width="100%"></picture>

We made all of it: a simulator that plays the building and its people, because there is no real one to control, the twin that guesses and decides, and this interface.

Built with React and TypeScript, FastAPI, PostgreSQL, MQTT and an XGBoost model for the number of people. Team project for the Digital Twin Systems course at TOBB ETÜ. The documentation below is in Turkish.

## Proje

TOBB ETÜ Bilgisayar Mühendisliği katının dijital ikizi (Digital Twin Systems dersi projesi). Amaç enerji tasarrufu, ısıl konfor ve iç hava kalitesini birlikte sağlamak. Gerçek bir kat yok: **Simülatör** fiziksel katın yerine geçer ve EcoTwin'den ayrı bir sistemdir; ikisi yalnız MQTT ile konuşur. Gereksinimler User Requirements Document'ta (URD), tasarım System Design Document'tadır (SDD).

Kat: bölüm başkanı odası, 6 öğretim üyesi ofisi, 2 derslik. Her odada klima (ısıtma ve soğutma yalnız klimayla) ve hava temizleyici, dersliklerde ayrıca havalandırma ünitesi; her odada sıcaklık/nem ve CO₂/PM2.5 sensörü, pencere kontağı; bina girişinde kart okuyucu.

## Hızlı başlangıç

Gerekenler: Docker Desktop (Windows, macOS) ya da Docker Engine ve Compose v2 (Linux), 8 GB RAM. Python, Node.js, veritabanı ve MQTT broker kapsayıcıların içinde gelir; ayrıca kurulmaz. Ücretli servis ya da internet hesabı gerekmez.

1. Depoyu indirin (GitHub'da **Code → Download ZIP** de olur):

   ```sh
   git clone https://github.com/berykay/EcoTwin.git
   cd EcoTwin
   ```

2. Docker Desktop'ı açın ve proje klasöründe sistemi başlatın. Windows'ta `start.cmd` dosyasına çift tıklamak yeterlidir (arayüzü tarayıcıda da açar); diğer sistemlerde:

   ```sh
   docker compose up --build -d --wait
   ```

   İlk açılışta imajlar indirilip kurulduğu için birkaç dakika sürer; komut bütün servisler hazır olunca döner.
3. Tarayıcıda http://localhost:5173 adresini açın. Sağ üstten **Operatör** olarak giriş yapın (şifre `123`).
4. **Demo / Değerlendirme** sayfasında senaryo olarak `mock-w46`'yı seçin. Önce **Referans koşusu**nu başlatın (birkaç saniyede biter), sonra **İkiz koşusu**nu 600× hızla başlatın (bir simüle hafta yaklaşık 18–20 dakika). Koşu sürerken **Canlı kat**, oda, **Geçmiş**, **Enerji** ve **Alarmlar** sayfaları dolar; koşu bitince **Raporlar** sayfası iki koşuyu karşılaştırır. Kontrol modu (Manuel, Kural tabanlı, Öngörülü) **Ayarlar** sayfasından seçilir. Ayrıntılı akış: [docs/DEMO.md](docs/DEMO.md).
5. Durdurmak için `docker compose down` (veriler kalır); veritabanını da silmek için `docker compose down -v`.

Sorun çıkarsa: `docker compose ps` servislerin durumunu, `docker compose logs backend` (ya da `simulator`, `frontend`, `database`) günlüklerini gösterir. 5173, 8000, 5433 ve 1883 portlarını başka bir program kullanmamalıdır. Servislerin ayrıntısı aşağıda, [Çalıştırma](#çalıştırma) bölümündedir.

## Durum

- **Simülatör:** 9 odanın fiziği (iki düğümlü ısıl model, CO₂, PM2.5, nem, klima gücü), senaryodan oynatılan insanlar, pencereler ve kart okumaları, gerçek sensörlerin doğruluk ve çözünürlüğüyle ölçümler (kalibrasyon sapması ve odaya özgü zamanda bağıntılı gürültü), sensör arızaları (`faults.yaml`: anlık saçma değer, sensör kopması ve takılı sensör), cevap anahtarı olarak Evaluation Log. İkiz koşusu EcoTwin'le adım adım (lockstep), baseline koşusu sabit mesai takvimiyle çalışır; duraklatma ve ileri sarma vardır.
- **EcoTwin (backend):** mesajları doğrular ve saklar, her adımı onaylar, doluluğu tahmin eder, üç kontrol modundan biriyle komut üretir (her komutun gerekçesiyle), oda kullanıcısının süreli müdahalesini uygular, alarmları açar ve kapatır, ikiz ile baseline koşusunu karşılaştırır.
- **Arayüz:** canlı kat planı, oda ayrıntısı, geçmiş, enerji, karşılaştırma raporu, alarmlar, ayarlar, koşu yönetimi; Türkçe ve İngilizce.

Son ölçüm (23 Kasım 2026; mock-w46 senaryosu, sensör gürültüsü ve 519 sensör arızasıyla bir simüle hafta, doluluk modeliyle; her ikiz koşusu aynı baseline koşusuna, 240,5 kWh, karşı):

| | Manuel | Kural tabanlı | Öngörülü |
| --- | --- | --- | --- |
| Enerji | 240,4 kWh (%0) | 125,5 kWh (%47,8 tasarruf) | 137,6 kWh (%42,8 tasarruf) |
| Ofis konforu (bölüm başkanı dahil) | %100 | %90,4–95,5 | %94,5–99,5 |
| Derslik konforu | %99–100 | %98,9–99,8 | %100 |
| CO₂ / PM2.5, en kötü oda | %92,8 / %100 | %91,3 / %92,3 | %92,4 / %98,2 |
| Ders başında oda bantta (UR-PF-06) | 15/15 | 15/15 | 15/15 |

Üç modda da klima 22 °C'de çalışır (manuel takvimle aynı ayar), bu yüzden tasarruf yalnız cihazların ne zaman çalıştığından gelir. Kural tabanlı ve öngörülü mod URD ölçütlerinin hepsini karşılar (en az %10 tasarruf, her odada en az %80 konfor, CO₂ ve PM2.5 dolu dakikaların en az %90'ında sınırın altında); manuel mod tanım gereği tasarruf etmez. Öngörülü mod kural tabanlıdan %10 fazla enerji harcar: hocayı ısınmış odada karşılar, kural tabanlı ise odanın dolduğunu fark edince açar ve oda ısınana kadar ilk 20–30 dakika soğuk kalır. Bir hafta 600× hızda yaklaşık 18 dakika sürer (UR-PF-05: en çok 20 dk). Takılı sensör alarmı yalnız dolu odadaki takılmada açıldı.

Bilinen açıklar:
- Doluluk tahmini dersliklerde UR-OC-02'nin %80'ini tutmuyor (2 Aralık, mock-w46: Derslik 1 %76, Derslik 2 %74 dakikada ±2 kişi; ofisler %100). UR-OC-08 geçiyor (13/15 ders). Ayrıntı: docs/VERIFICATION.md.
- 30 dakikalık sıcaklık ve CO₂ tahmini (UR-PM-04…06, Could) yok. "Ya-olursa" tahmini yalnız Derslik 1 içindir.
- Simülatörde URD'deki arıza türlerinden yalnız sensör arızaları var (anlık saçma değer, kopma, takılı sensör); klima arızası, mesaj kaybı, filtre tıkanması gibi türler ve klima sağlığı ölçümleri (UR-SM-23) yok.

## Çalıştırma

Docker Desktop açıkken `start.cmd` ya da:

```powershell
docker compose up --build -d --wait
```

| Adres | Ne |
| --- | --- |
| http://localhost:5173 | Arayüz |
| http://localhost:8000/docs | API belgesi |

| Servis | Görevi |
| --- | --- |
| `database` | PostgreSQL 17 (`localhost:5433`, `ecotwin` / `ecotwin_local`); backend açılışta migration'ları uygular |
| `broker` | Mosquitto MQTT (`localhost:1883`) |
| `backend` | EcoTwin: FastAPI, koşuları izler ve yönetir |
| `frontend` | React arayüzü |
| `simulator` | Tam kat simülatörü (`SIM_MODE=v1`); koşu başlatılınca çalışır |
| `demo-simulator` | Eski tek odalı demo (`SIM_MODE=demo`, `/api/demo/*`) |

Koşu başlatmak için arayüzde **Demo / Değerlendirme** sayfasına Operatör olarak girin ve senaryo (`mock-w46`), koşu türü (ikiz ya da baseline) ve hızı seçin; ya da `POST /api/runs`. Kontrol modu **Ayarlar** sayfasından seçilir. Demo şifreleri: Operatör `123`, ofisler `oda 1` … `oda 6`, bölüm başkanı `başkan`, derslikler `derslik 1`, `derslik 2`; izleyici şifresiz.

Eğitilmiş doluluk modeli (`ml/artifacts/occupancy-xgb.json`) depoyla gelir; backend onsuz başlamaz. Modeli yeniden üretmek için `ml/README.md`: `bash ml/make_dataset.sh 24` ve `python -m ml.training.train`. `OCCUPANCY_ENABLED=0` ile backend tahminsiz başlar ve yedek kuralla çalışır (derslik ders saatinde, diğer odalar CO₂ 700 ppm'in üstünde dolu sayılır).

`docker compose down` veriyi silmez, `down -v` veritabanını siler. Adım adım demo: [docs/DEMO.md](docs/DEMO.md); ilk iskeletin kapsamı ve kararları: [docs/SETUP.md](docs/SETUP.md).

> Yalnız yerel kullanım içindir: portlar `127.0.0.1`'e açık, MQTT anonim, DB parolası örnek. İnternete açmayın; `.env` dosyasını Git'e eklemeyin.

## Testler

| Bölüm | Komut |
| --- | --- |
| Backend | `backend` içinde (venv; `pip install -r requirements.txt -r ../ml/requirements.txt -r requirements-test.txt`) `python -m pytest -q`; veritabanı testleri `docker compose` veritabanını kullanır, yoksa atlanır |
| Simülatör | `simulator` içinde `python -m unittest discover -s tests` (Python 3.10 uyumlu); gerçek broker testi için ayrıca `MQTT_TEST_HOST=127.0.0.1` |
| Veri üretimi | `data/generation` içinde `python -m unittest discover -s tests` |
| ML | depo kökünden `python -m unittest discover -s ml/tests -t .` |
| Arayüz | `frontend` içinde `npm run build` ve `npm run lint` |
| Uçtan uca demo | `python scripts/verify_demo.py` |

## Teknolojiler

| Katman | Teknoloji |
| --- | --- |
| Arayüz | React 19, TypeScript, Vite (grafikler SVG, ek grafik kütüphanesi yok) |
| Backend | Python 3.11, FastAPI, pydantic, SQLAlchemy, Alembic |
| Veritabanı | PostgreSQL 17 |
| Mesajlaşma | MQTT 3.1.1 (Eclipse Mosquitto), paho-mqtt |
| Simülatör | Python (3.10 uyumlu), PyYAML |
| Doluluk tahmini | XGBoost 3.2, pandas 3.0, numpy 2.4 (`ml/requirements.txt`, sabit sürümler) |
| Çalıştırma | Docker Compose; tamamı yerel ve ücretsiz |

## Akış

```
Simülatör ──ölçümler, cihaz durumları, olaylar, clock (MQTT)──▶ Backend ──▶ PostgreSQL
    ▲                                                            │             │
    └────────────────── komutlar, ack (MQTT) ────────────────────┘             └──REST──▶ Arayüz
```

Her simüle dakika: simülatör ölçümleri ve adımın son mesajı `clock`'u yayınlar ve bekler; backend bütün mesajlar gelince veriyi yazar, doluluğu tahmin eder, kontrol kararını verir, komutları gönderir ve adımı onaylar (`clock/ack`); simülatör komutları bir sonraki dakikanın başında uygular. Bağlantı koparsa cihazlar son durumda kalır ve koşu sürer. Mesajlar JSON'dur; topic'ler ve alanlar [docs/contracts/simulator-v1.md](docs/contracts/simulator-v1.md)'de. Gerçek kişi sayısı ve gerçek değerler yalnız Evaluation Log'a (`data/generated/evaluation-logs/`) yazılır; EcoTwin onları koşu sırasında görmez, karşılaştırma koşu sonunda oradan yapılır.

## Kontrol modları

| Mod | Davranış |
| --- | --- |
| Manuel | Hafta içi 08:00–18:00 bütün cihazlar açık, klima 22 °C; doluluğa bakmaz (bugünkü alışkanlık) |
| Kural tabanlı | URD kuralları: oda doluyken konfor bandı, boşalınca 120 sn içinde bekleme, derse 30 dk kala ön ısıtma, CO₂ 900/700 ppm, PM2.5 15/10 µg/m³, açık pencerede klima kapanır |
| Öngörülü | Kural tabanlı + önceden davranma: öğrenilen ısınma süresiyle en geç uygun anda ön ısıtma, derslik öğrencilerin geldiği ders başından 10 dk önceye hazır, ofiste kart okuması ve olağan geliş saatiyle ön ısıtma (hoca 20 dk gecikirse klima kapanır), CO₂ eğilimiyle erken havalandırma, temizleyici 10 µg/m³'te |

Her modda kullanıcı müdahalesi önce gelir, klima ayar değeri 18–26 °C'ye sınırlanır ve klima 10 dakikadan sık açılıp kapanmaz. URD'nin açık bıraktığı yerlerdeki kararlar gerekçeleriyle [docs/contracts/control-interpretations.md](docs/contracts/control-interpretations.md)'dedir.

## Dosya yapısı

| Klasör | İçerik |
| --- | --- |
| `simulator/` | Tam kat simülatörü: `models/` (fizik, cihazlar, kat, arızalar), `generators/` (sensörler, Evaluation Log), `scenarios/` (senaryo okuyucu, oda ve cihaz değerleri), `messaging/` (MQTT, lockstep, koşu kontrolü), `tools/` |
| `backend/app/twin/` | Dijital ikiz: veri alımı, kontrol (`control.py`, `predictive.py`), alarmlar, karşılaştırma, geçmiş, panel sorguları, servis |
| `backend/app/` | API (`main.py`), giriş ve roller, şemalar, doluluk tahmini servisi, veritabanı modelleri |
| `backend/alembic/` | Veritabanı şeması (migration'lar) |
| `frontend/src/` | Sayfalar, bileşenler, servisler, Türkçe ve İngilizce metinler |
| `demo/` | Tarayıcı demosu: kaydedilmiş bir hafta, sunucu gerekmez; `record.py` bir ikiz ve bir baseline koşusundan yeniden üretir |
| `ml/` | Doluluk tahmini (XGBoost): özellikler, eğitim, URD skorları, canlı tahminci |
| `data/fixtures/mock-w46/` | Mock senaryo, 9–15 Kasım 2026: ders programı, hava, doluluk, ayarlar, sensör arızaları |
| `data/generation/` | ML eğitim verisi için sensör gürültüsü (simülatörle aynı model) |
| `docs/contracts/` | Sözleşmeler: simülatör MQTT (`simulator-v1.md`), panel API'si (`dashboard-api.md`), kontrol yorumları |
| `docs/simulator/` | Simülatörün fiziği, sensör modeli, senaryolar |
| `prototype/` | Tarayıcıda çalışan tasarım prototipi (üretim kodu değil) |
| `scripts/` | Uçtan uca doğrulama |

## Arayüz sayfaları

| Sayfa | Ne gösterir | URD |
| --- | --- | --- |
| `#/kat` Canlı kat | Kat planı ya da oda kartları (sıcaklık, CO₂, PM2.5 ya da doluluğa göre renk), oda tablosu, etkin alarmlar, karar kaydı | UR-UX-01…03, 07 |
| `#/oda/:id` Oda | Okumalar, doluluk tahmini, üstten görünüm, son 60 dk, odanın kararları ve alarmları, kullanıcı müdahalesi | UR-UX-01, 03, UR-RC-01…05 |
| `#/gecmis` Geçmiş | Koşu, oda, ölçüm ve zaman aralığı seçimi; konfor bandı ya da sınır dışı dönemler işaretli | UR-UX-04 |
| `#/enerji` Enerji | Gün, oda ve cihaz bazında kWh | UR-UX-05, UR-PM-01 |
| `#/karsilastirma` Raporlar | İkiz ile baseline koşusu: enerji, tasarruf, oda bazında konfor ve hava kalitesi uyumu | UR-UX-06 |
| `#/alarmlar` Alarmlar | Etkin ve son alarmlar, URD alarm koşulları | UR-AL-01…05, UR-DA-07, UR-PM-07, 08 |
| `#/ayarlar` Ayarlar | Kontrol modu, müdahale süresi, oda sınırları (yalnız Operatör değiştirir) | UR-CT-09, 10 |
| `#/demo` Demo / Değerlendirme | Koşu başlat/durdur, hız, duraklat, ileri sar; simüle saat, hafta çizelgesi, ikizin teknik durumu | SDD Tablo 19 |
| `#/simulasyon` Ya-olursa | Derslik 1 için kısa "ne olur" tahmini (ikizin kendi modeli; cihazları değiştirmez) | — |

Ekran–URD eşlemesi: [docs/FRONTEND-ROADMAP.md](docs/FRONTEND-ROADMAP.md).

## API uç noktaları

| Uç nokta | Ne yapar |
| --- | --- |
| `POST /api/session` | Giriş; rol ve oda (Operatör, oda kullanıcısı, izleyici) |
| `GET /api/runs`, `POST /api/runs` | Koşular; ikiz ya da baseline koşusu başlatma |
| `POST /api/runs/{id}/stop`, `/pause`, `/resume`, `/fast-forward` | Koşu kontrolü |
| `GET /api/runs/compare?twin=&baseline=` | İkiz–baseline karşılaştırması (Evaluation Log'lardan) |
| `GET /api/floor`, `GET /api/floor/rooms/{id}/history` | Katın son durumu; odanın son ölçümleri |
| `GET /api/rooms/{id}/history?quantity=&from=&to=` | Ölçüm geçmişi ve sınır dışı dönemler |
| `GET /api/recommendations` | Komutlar ve gerekçeleri |
| `GET /api/alerts` | Alarmlar |
| `GET /api/energy` | Günlük enerji |
| `GET /api/occupancy` | Doluluk tahmini ve 60 dk öngörüsü |
| `GET/POST /api/overrides`, `DELETE /api/overrides/{id}` | Kullanıcı müdahaleleri |
| `GET/PUT /api/settings` | Kontrol modu, müdahale süresi, oda sınırları |
| `GET /api/twin/status` | İkizin teknik durumu (adım süresi, kuyruk, bağlantı) |
| `GET /api/simulation/defaults`, `POST /api/simulation/forecast` | Ya-olursa tahmini |
| `GET /api/demo/room`, `POST /api/demo/ventilation` | Eski tek odalı demo |
| `GET /api/health`, `/api/health/ready` | Sağlık kontrolü |

Ayrıntı: [docs/contracts/dashboard-api.md](docs/contracts/dashboard-api.md).

## Veritabanı

Tablolar `backend/app/models/` içinde SQLAlchemy modeli olarak tanımlıdır; şema Alembic ile yönetilir (`backend/alembic/versions/`). `docker compose up` migration'ları otomatik uygular; yerelde `alembic upgrade head` çalıştırın. Ayrıntı: [backend/migrations/README.md](backend/migrations/README.md).

**Şu an** (revizyon `0007`): eski tek odalı demo için `demo_telemetry` ve aşağıdaki ürün tabloları. Koşular bu tablolara yazar.

| Tablo | Temel alanlar | URD |
| --- | --- | --- |
| `rooms` | id, kind (head/office/classroom), name_tr, name_en, width_m, depth_m, height_m, capacity | 2.6.1 |
| `sensors` | id, room_id, kind (temperature/air_quality/window/energy) | UR-DA-07 |
| `actuators` | id, room_id, kind (ac/purifier/ventilation), rated_power_w | UR-SM-04 |
| `users` | id, role (operator/occupant/viewer), room_id (occupant için zorunlu), password_hash | UR-CN-05, UR-RC-03 |
| `settings` | tek satır: control_mode (manual/rule_based/predictive), override_minutes, updated_by | UR-CT-09, UR-RC-03 |
| `room_settings` | room_id, comfort_min_c, comfort_max_c, co2_limit_ppm, pm25_limit_ugm3, updated_by | UR-CT-10 |
| `settings_changes` | user_id, changed_at, before, after (JSONB) | UR-CN-05 |
| `scenarios` | id, seed, config (JSONB: attendance_rate, office_assignment — IF-07'de EcoTwin'e verilenler; doluluk ve arıza senaryosu yalnız Simülatör'de), weather_profile | 1.3.1, SDD IF-07 |
| `timetable` | scenario_id, room_id, course, starts_at, ends_at, enrolment | UR-DA-05 |
| `runs` | id, scenario_id, seed, mode (twin/baseline), state (requested/running/finished/rejected/failed), speed_up, paused, settings_snapshot, requested_at, started_at, ended_at | UR-CN-04 |
| `run_requests` | id (request_id), run_id, action (start/stop; duraklatma, sürdürme ve ileri sarma kaydedilmez), status, reason, requested_at, answered_at | SDD IF-06 |
| `telemetry` | run_id, message_id, step, sensor_id, quantity, value, simulated_at, received_at, valid, rejected_reason | UR-DA-01, 06, 08 |
| `actuator_states` | run_id, message_id, step, actuator_id, state (on/standby), setpoint_c, last_command_id, simulated_at | UR-DA-02 |
| `energy_readings` | run_id, message_id, step, actuator_id, energy_wh (adım başına), simulated_at | UR-DA-03 |
| `window_states` | run_id, message_id, step, room_id, state (open/closed; yalnız değişince), simulated_at | IF-03, UR-WN-02…04 |
| `card_read_events` | run_id, message_id, step, role, pseudonym, attributed_room_id, simulated_at (isim/kart no yok) | UR-CN-03, UR-OC-05, 06 |
| `occupancy_estimates` | run_id, room_id, step, headcount, state, forecast_headcounts (60 dakikalık dizi), low_confidence, made_at | UR-OC-01, 09 |
| `commands` | id (command_id), seq (artan, öneri imleci), run_id, message_id, step, actuator_id, state, setpoint_c, source (twin/override/schedule), reason, reason_code, published_at, confirmed_at | UR-SM-06, UR-RC-01 |
| `overrides` | run_id, actuator_id, user_id, state, setpoint_c, starts_at, ends_at, ended_by (erken iptal edenin kimliği) | UR-RC-03..05 |
| `alerts` | run_id, kind (comfort/co2/pm25/window/sensor/anomaly/connection), severity, room_id / sensor_id / actuator_id (bağlantı alarmı dışında en az biri), message, raised_at, cleared_at | UR-AL-*, UR-DA-07 |
| `run_metrics` | run_id, room_id, period_kind (day/week), period_start, energy_kwh, occupied_minutes, comfort_compliance, air_quality_compliance | UR-PM-01..03, UR-UX-06 |

Notlar:
- `telemetry` satır başına tek ölçüm tutar; yeni ölçüm türü eklemek tabloyu değiştirmez. Tekrar gönderilen MQTT mesajı `(run_id, message_id)` anahtarıyla elenir (SDD 5.3). Makul aralık dışı örnekler silinmez, `valid = false` ile işaretlenir.
- Simülatörün bildiği gerçek kişi sayısı veritabanına hiç girmez (SDD 4.3); yalnız Evaluation Log'da (IF-12) kalır ve doluluk tahmini onunla çevrimdışı değerlendirilir (`ml/evaluation/urd.py`). Baseline Run'ın ham ölçümleri de saklanmaz: log içe aktarılırken günlük enerji ve haftalık uyum hesaplanıp `run_metrics`'e yazılır.
- Pencere durumu (IF-03) `window_states` tablosundadır; doluluk tahmini ve açık pencere kuralı oradan okur.
- Her koşu başladığında `settings` ve `room_settings` kopyası `runs.settings_snapshot` içine alınır; twin/baseline karşılaştırması böylece tekrarlanabilir.
- Koşuya ait satırlar `ON DELETE CASCADE` ile koşuyla birlikte silinir; haftalık koşularda veri hızla büyür, eski koşuları silmek yeterlidir.
