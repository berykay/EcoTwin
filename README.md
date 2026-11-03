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

**Şu an:** yalnız `demo_telemetry` tablosu (tek oda; sıcaklık, CO₂, havalandırma durumu; `run_id` + `sequence` benzersiz).

**Olması gereken yapı:**

| Tablo | Temel alanlar | URD |
| --- | --- | --- |
| `rooms` | id, kind (head/office/classroom), width_m, depth_m, capacity | 2.6.1 |
| `sensors` | id, room_id, kind (temperature/air_quality/illuminance/window/energy) | UR-DA-07 |
| `actuators` | id, room_id, kind (ac/purifier/ventilation/luminaire), rated_power_w | UR-SM-04 |
| `runs` | id, scenario_id, mode (twin/baseline), speed_up, started_at, ended_at | UR-CN-04 |
| `scenarios` | id, timetable, occupancy, weather_profile, faults, seed | 1.3.1 |
| `telemetry` | run_id, sensor_id, quantity, value, simulated_at, received_at | UR-DA-01, 08 |
| `actuator_states` | run_id, actuator_id, state (on/standby), setpoint_c, simulated_at | UR-DA-02 |
| `energy_readings` | run_id, actuator_id, energy_wh, simulated_at | UR-DA-03 |
| `commands` | id, run_id, actuator_id, value, source (twin/user), published_at, confirmed_at | UR-SM-06 |
| `recommendations` | command_id, reason | UR-RC-01 |
| `overrides` | id, actuator_id, user_id, value, starts_at, ends_at | UR-RC-03..05 |
| `alerts` | id, run_id, room_id, kind, raised_at, cleared_at | UR-AL-* |
| `timetable` | id, room_id, course, starts_at, ends_at, enrolment, projector | UR-DA-05 |
| `card_read_events` | run_id, role, pseudonym, simulated_at (isim/kart no yok) | UR-CN-03 |
| `occupancy_estimates` | run_id, room_id, headcount, state, simulated_at | UR-OC-01 |
| `run_metrics` | run_id, room_id, day, energy_kwh, comfort_compliance, air_quality_compliance | UR-PM-01..03 |
| `settings` | control_mode, comfort_min_c, comfort_max_c, co2_limit_ppm, override_minutes | UR-CT-09, 10 |
| `users` | id, role (operator/occupant/viewer) | UR-CN-05 |

Notlar:
- `telemetry` satır başına tek ölçüm tutar; yeni ölçüm türü eklemek tabloyu değiştirmez. `(sensor_id, simulated_at)` indeksi olmalı.
- Simülatörün bildiği gerçek kişi sayısı canlı tablolara değil, yalnız değerlendirme kaydına yazılır.
- Haftalık koşularda veri hızla büyür; koşu bazında silme veya arşivleme planlanmalı.
