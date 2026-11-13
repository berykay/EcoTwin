# EcoTwin

TOBB ETÜ Bilgisayar Mühendisliği katı için dijital ikiz ders projesi. Şu an proje iskeleti ve uçtan uca çalışan **tek odalı demo** (Derslik 1) var. Gereksinimler User Requirements Document'tadır (URD).

## Çalıştırma

Docker Desktop açıkken `start.cmd` ya da:

```powershell
docker compose up --build -d --wait
```

| Adres | Ne |
| --- | --- |
| http://localhost:5173 | Arayüz |
| http://localhost:8000/docs | API belgesi |

`docker compose down` veriyi silmez. `down -v` veritabanını siler. Yerel DB: `localhost:5433`, `ecotwin` / `ecotwin_local`. Ayrıntı: [docs/DEMO.md](docs/DEMO.md), [docs/SETUP.md](docs/SETUP.md).

> Yalnız yerel kullanım içindir: portlar `127.0.0.1`'e açık, MQTT anonim, DB parolası örnek. İnternete açmayın; `.env` dosyasını Git'e eklemeyin.

## Teknolojiler

| Katman | Teknoloji |
| --- | --- |
| Arayüz | React 19, TypeScript, Vite (ek kütüphane yok; grafikler SVG) |
| Backend | Python, FastAPI, pydantic |
| Veritabanı | PostgreSQL 17 |
| Mesajlaşma | MQTT (Eclipse Mosquitto) |
| Simülatör | Python, paho-mqtt |
| Çalıştırma | Docker Compose; tamamı yerel ve ücretsiz |

## Akış

```
Simülatör ──MQTT──▶ Backend ──▶ PostgreSQL
   ▲                   │
   └──MQTT komut───────┤◀── REST ── Arayüz
```

Simülatör "gerçek kat"ın yerine geçer. Backend dijital ikizdir: ölçümleri saklar, komut gönderir, kendi modeliyle tahmin yapar.

## Dosya yapısı

| Klasör | İçerik |
| --- | --- |
| `frontend/src/pages/` | Her ekran bir sayfa |
| `frontend/src/components/` | Plan, grafik, panel bileşenleri |
| `frontend/src/app/` | Kabuk, yönlendirme, tema, rol |
| `frontend/src/config/` | Kat yerleşimi, URD limitleri |
| `backend/app/` | API (`main.py`), şemalar, servisler (`twin_model.py`) |
| `backend/migrations/` | SQL tablo tanımları |
| `simulator/` | Oda modeli (`models/room.py`), parametreler, MQTT döngüsü |
| `docs/contracts/` | API ve MQTT sözleşmeleri |
| `data/`, `ml/` | Örnek veri ve ML çalışma alanı (henüz boş) |
| `scripts/verify_demo.py` | Uçtan uca doğrulama |

## Arayüz sayfaları

| Sayfa | Ne işe yarar | Şu an | Olması gereken |
| --- | --- | --- | --- |
| `#/kat` Kat planı | Tüm odaların durumu | 9 oda çizili, yalnız Derslik 1 canlı | Her oda canlı: ölçümler, doluluk, cihazlar |
| `#/oda/:id` Oda | Bir odanın ayrıntısı | Derslik 1: CO₂, sıcaklık, havalandırma komutu, 60 dk geçmiş | 4 ölçüm (sıcaklık, nem, CO₂, PM2.5), tüm cihazlar, kişi tahmini, twin önerisi ve süreli override |
| `#/gecmis` Geçmiş | Zaman içindeki değerler | Derslik 1, son 60 dk | Oda, ölçüm ve aralık seçimi; limit dışı dönemler işaretli |
| `#/simulasyon` Simülasyon | "Şunu değiştirirsem ne olur?" | Derslik 1: kişi, pencere, havalandırma, dış sıcaklık, ısıtma | Tüm odalar, klima/setpoint, enerji tahmini |
| `#/enerji` Enerji | Günlük kWh | Yer tutucu | Oda ve cihaz bazında günlük tüketim |
| `#/karsilastirma` Karşılaştırma | Twin ile elle yönetim kıyası | Yer tutucu | Aynı senaryoda enerji, konfor ve hava kalitesi yan yana |
| `#/alarmlar` Alarmlar | Müdahale gereken durumlar | Yer tutucu, limit tablosu | Konfor, CO₂, PM2.5, pencere, sensör alarmları |
| `#/ayarlar` Ayarlar | Mod ve limitler (yalnız Operatör) | Salt okunur | Kontrol modu, limitler, override süresi, simülasyon hızı |

Ekran–URD eşlemesi: [docs/FRONTEND-ROADMAP.md](docs/FRONTEND-ROADMAP.md).

## API uç noktaları

| Uç nokta | Ne yapar | Şu an | Olması gereken |
| --- | --- | --- | --- |
| `GET /api/demo/room` | Son ölçüm ve geçmiş | Tek oda, son 60 örnek | `GET /api/rooms`, `/api/rooms/{id}`, `/api/rooms/{id}/history` |
| `POST /api/demo/ventilation` | Havalandırma komutu | Elle aç/kapat; 202 = yalnız yayınlandı | Twin otomatik komut verir; kullanıcı için `POST /api/overrides` |
| `GET /api/simulation/defaults` | Tahmin varsayılanları | Derslik 1 parametreleri | Oda bazında parametreler |
| `POST /api/simulation/forecast` | "Ne olur" tahmini | Twin modeli, Derslik 1 | Tüm odalar, klima ve enerji |
| `GET /api/health`, `/api/health/ready` | Sağlık kontrolü | Çalışıyor | — |
| Yok | Alarmlar, enerji, koşular, ayarlar | — | `/api/alerts`, `/api/energy`, `/api/runs`, `/api/settings` |

Sözleşmeler: [demo-v1](docs/contracts/demo-v1.md), [simulation-v1](docs/contracts/simulation-v1.md).

## Veritabanı

Tablolar `backend/app/models/` içinde SQLAlchemy modeli olarak tanımlıdır; şema Alembic ile yönetilir (`backend/alembic/versions/`). `docker compose up` migration'ları otomatik uygular; yerelde `alembic upgrade head` çalıştırın. Ayrıntı: [backend/migrations/README.md](backend/migrations/README.md).

**Şu an:** demo için `demo_telemetry` (tek oda; geçici) ve aşağıdaki ürün tabloları (revizyon `0002`, henüz boş).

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
| `runs` | id, scenario_id, seed, mode (twin/baseline), state (requested/running/finished/rejected/failed), speed_up, settings_snapshot, requested_at, started_at, ended_at | UR-CN-04 |
| `run_requests` | id (request_id), run_id, action (start/stop), status, reason, requested_at, answered_at | SDD IF-06 |
| `telemetry` | run_id, message_id, step, sensor_id, quantity, value, simulated_at, received_at, valid, rejected_reason | UR-DA-01, 06, 08 |
| `actuator_states` | run_id, message_id, step, actuator_id, state (on/standby), setpoint_c, last_command_id, simulated_at | UR-DA-02 |
| `energy_readings` | run_id, message_id, step, actuator_id, energy_wh (adım başına), simulated_at | UR-DA-03 |
| `card_read_events` | run_id, message_id, step, role, pseudonym, attributed_room_id, simulated_at (isim/kart no yok) | UR-CN-03, UR-OC-05, 06 |
| `occupancy_estimates` | run_id, room_id, step, headcount, state, forecast_headcounts (60 dakikalık dizi), low_confidence, made_at | UR-OC-01, 09 |
| `commands` | id (command_id), seq (artan, öneri imleci), run_id, message_id, step, actuator_id, state, setpoint_c, source (twin/override/schedule), reason, published_at, confirmed_at | UR-SM-06, UR-RC-01 |
| `overrides` | run_id, actuator_id, user_id, state, setpoint_c, starts_at, ends_at | UR-RC-03..05 |
| `alerts` | run_id, kind, severity, room_id / sensor_id / actuator_id (en az biri), raised_at, cleared_at | UR-AL-*, UR-DA-07 |
| `run_metrics` | run_id, room_id, period_kind (day/week), period_start, energy_kwh, occupied_minutes, comfort_compliance, air_quality_compliance | UR-PM-01..03, UR-UX-06 |

Notlar:
- `telemetry` satır başına tek ölçüm tutar; yeni ölçüm türü eklemek tabloyu değiştirmez. Tekrar gönderilen MQTT mesajı `(run_id, message_id)` anahtarıyla elenir (SDD 5.3). Makul aralık dışı örnekler silinmez, `valid = false` ile işaretlenir.
- Simülatörün bildiği gerçek kişi sayısı veritabanına hiç girmez (SDD 4.3); yalnız Evaluation Log'da (IF-12) kalır ve doluluk tahmini onunla çevrimdışı değerlendirilir (`ml/evaluation/urd.py`). Baseline Run'ın ham ölçümleri de saklanmaz: log içe aktarılırken günlük enerji ve haftalık uyum hesaplanıp `run_metrics`'e yazılır.
- Pencere durumu (IF-03) `window_states` tablosundadır; doluluk tahmini ve açık pencere kuralı oradan okur.
- Her koşu başladığında `settings` ve `room_settings` kopyası `runs.settings_snapshot` içine alınır; twin/baseline karşılaştırması böylece tekrarlanabilir.
- Koşuya ait satırlar `ON DELETE CASCADE` ile koşuyla birlikte silinir; haftalık koşularda veri hızla büyür, eski koşuları silmek yeterlidir.
