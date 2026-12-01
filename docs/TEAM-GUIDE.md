# Ekip için çalışma alanları

Hangi işin depoda nerede olduğu. Kişi ataması veya Jira tamamlanma durumu bildirmez; güncel durum ve sonuçlar kök [README](../README.md)'de, doğrulamalar [VERIFICATION.md](VERIFICATION.md)'de.

## Hangi iş nerede?

| Çalışma | Yer | Jira referansı |
| --- | --- | --- |
| Arayüz (sayfalar, bileşenler, TR/EN) | `frontend/src/` | SCRUM-25, SCRUM-49 |
| Backend, API, veritabanı | `backend/app/`, `backend/alembic/`, `compose.yaml`, `infrastructure/` | SCRUM-34, SCRUM-50 |
| Dijital ikiz: veri alımı, kontrol, alarmlar, karşılaştırma | `backend/app/twin/` | — |
| Mock senaryo ve girdiler | `data/fixtures/`, `data/scenarios/`, `simulator/tools/make_mock_scenario.py` | SCRUM-19, SCRUM-47 |
| Sözleşmeler ve tasarım belgeleri | `docs/`, `docs/contracts/` | SCRUM-21 |
| Simülatör: fizik, cihazlar, sensörler, arızalar | `simulator/models/`, `simulator/generators/`, `simulator/scenarios/`, `docs/simulator/` | SCRUM-45, SCRUM-46, SCRUM-27 |
| Simülatör–EcoTwin mesajlaşması (MQTT, lockstep) | `simulator/messaging/`, `backend/app/twin/bus.py`, `messages.py` | — |
| Doluluk tahmini: problem ve model | `ml/README.md` | SCRUM-48, SCRUM-22 |
| ML veri hazırlama | `ml/preprocessing/`, `data/generation/`, `ml/make_dataset.sh` | SCRUM-24 |
| Eğitim ve değerlendirme | `ml/training/`, `ml/evaluation/` | SCRUM-23 |

## Backend içinde yerleşim

- `app/main.py`: bütün REST uç noktaları (sözleşme: `docs/contracts/dashboard-api.md`); `app/auth.py`: giriş ve roller.
- `app/twin/`: simülatörün ikiz koşusunu izleyen dijital ikiz (`service.py` lockstep ve komutlar, `ingest.py` veri alımı, `control.py` ve `predictive.py` kontrol, `alerts.py`, `compare.py`, `history.py`, `views.py`, `store.py` veritabanı erişimi).
- `app/services/`: doluluk tahmini (`occupancy.py`), ya-olursa modeli (`twin_model.py`), eski tek oda demosu (`demo.py`).
- `app/models/`: SQLAlchemy tablo modelleri; `app/schemas/`: giriş/çıkış doğrulama şemaları.
- `alembic/versions/`: şema değişiklikleri (bkz. `backend/migrations/README.md`).

## Veri ve ML sınırı

`data/` senaryo girdilerini tutar; çalışan uygulamanın kayıt deposu PostgreSQL'dir. Üretilen dosyalar (`data/generated/`: Evaluation Log'lar ve ML veri kümeleri) Git dışındadır. Eğitilmiş doluluk modeli (`ml/artifacts/occupancy-xgb.json`, `occupancy-meta.json`) Git'te tutulur ve backend imajına kopyalanır; ML ayrı bir servis değildir, backend içinde çalışır.

Simülatörün gerçek kişi sayısı yalnız değerlendirme etiketidir (Evaluation Log); canlı tahmin veya kontrol girdisi yapılmaz.

## Başlama ve teslim

1. Repo kökünde `start.cmd` veya `docker compose up --build -d --wait` ile ortamı açın.
2. İlgili klasörün README dosyasını ve `docs/contracts/` altındaki sözleşmeyi okuyun. Bir mesajı veya API alanını değiştirmeden önce ilgili ekiplerle anlaşın.
3. Değişikliği ilgili bileşen altında yapın ve kök README'deki "Testler" bölümündeki testleri çalıştırın.
4. Compose akışında kod değişikliklerini almak için `docker compose up --build -d --wait` ile yeniden derleyin.
5. Kontrol veya alarm davranışını değiştiren her URD yorumunu gerekçesiyle `docs/contracts/control-interpretations.md`'ye ekleyin; doğrulama sonuçlarını `docs/VERIFICATION.md`'ye yazın.
