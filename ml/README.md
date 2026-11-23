# ML: doluluk tahmini

Her oda için anlık kişi sayısı (UR-OC-01/02/07/08) ve 60 dk ilerisi için dakikalık tahmin (UR-OC-09). Tek bir XGBoost modeli iki işi de yapar: `horizon` (0–60 dk) bir özelliktir, 0 anlık tahmindir.

## Çalıştırma

Depo kökünden:

```bash
pip install -r ml/requirements.txt -r simulator/requirements.txt -r data/generation/requirements.txt
bash ml/make_dataset.sh 12                       # 12 etiketli hafta -> data/generated/measured/
python -m ml.training.train                      # model + URD raporu -> ml/artifacts/ (tam eğitim, CPU'da 15-30 dk)
python -m ml.training.train --fast               # hızlı eğitim: 300 ağaç, satırların yarısı (birkaç dk)
python -m ml.training.train --device cuda        # NVIDIA GPU ile (xgboost CUDA desteğiyle kurulmuş olmalı)
python -m unittest discover -s ml/tests -t .
```

`make_dataset.sh` her hafta için farklı seed ile senaryo üretir, Baseline Run'ı çalıştırır ve sensör gürültüsü ekler (`data/generation/`). Hepsi Git dışındadır.

## Dosyalar

| Dosya | Ne |
| --- | --- |
| `preprocessing/features.py` | Özellikler: gürültülü sensörler, CO₂ değişim hızı, cihaz/pencere durumu, ders programı, kart okumaları |
| `training/train.py` | Haftalara göre ayırır (1–8 eğitim, 9–10 doğrulama, 11–12 test), eğitir, raporu yazar |
| `evaluation/urd.py` | URD skorları (UR-OC-02, UR-OC-08, UR-OC-09); her tahminciye uygulanabilir |
| `predictor.py` | Canlı kullanım: backend yalnız bunu çağırır |

Gerçek kişi sayısı yalnız etikettir, girdi değildir; haftalar karışmaz.

## Backend entegrasyonu

```python
from ml.predictor import OccupancyPredictor

predictor = OccupancyPredictor()      # ml/artifacts/occupancy-xgb.json
rows = predictor.predict(readings, timetable, card_reads, office_assignment)
# [{"room_id", "simulated_at", "headcount", "occupancy_state", "forecast": [60 değer]}]
```

Girdiler README'deki hedef tablolarla aynı sütun adlarını kullanır:

| Girdi | Sütunlar | Tablo |
| --- | --- | --- |
| `readings` (her oda için son ≥30 dk, dakikalık) | room_id, simulated_at, temperature_c, relative_humidity_pct, co2_ppm, pm25_ugm3, window_open, ac_on, vent_on, purifier_on | `telemetry`, `actuator_states` |
| `timetable` | room_id, starts_at, ends_at, enrolment | `timetable` |
| `card_reads` | simulated_at, role, pseudonym | `card_read_events` |
| `office_assignment` | {pseudonym: oda} | senaryo |

Çıktının `headcount` ve `occupancy_state` alanları `occupancy_estimates` tablosuna yazılır; `forecast[i]`, i+1 dk sonrası içindir. Kurallar: 15 dk boyunca 0 ise Unoccupied (UR-OC-03), dersten 30 dk önce ders süresi için Expected Headcount (UR-OC-10).

Bir çağrı 9 oda için yaklaşık 0,1 s sürer. Bu, 600× hızda simülasyon dakikası başına düşen süreye (UR-PF-05) denk gelir. Anlık tahmin her dakika gerekir (UR-OC-01: Data Age ≤ 60 s), 60 dk tahmini ise 5 dakikada bir yeterlidir (UR-OC-09: ≤ 300 s). Ara dakikalarda `predict(..., horizon=0)` çağrılabilir.

Entegrasyon `backend/app/services/occupancy.py`'dedir (SDD'deki OccupancyEstimator): girdileri veritabanından okur, her simülasyon adımında `predict` çağırır ve sonucu `occupancy_estimates` tablosuna yazar; `GET /api/occupancy` oradan okur. Backend Docker imajı depo kökünden kurulur ve `ml/` ile `ml/artifacts/` klasörlerini içerir. Eğitilmiş model (`occupancy-xgb.json`, `occupancy-meta.json`) git'te tutulur; model yoksa backend açılışta hata verip durur (`OCCUPANCY_ENABLED=0` ile tahminci olmadan çalıştırılabilir). Pencere durumu `window_states` tablosundan gelir.

## URD yorumları

- UR-OC-02: Occupied Minute = gerçek kişi sayısı > 0 olan dakika. Her oda ve hafta için hata ≤ 2 kişi olan dakikaların payı ≥ %80 olmalı.
- UR-OC-08: Bir ders, başlangıç + 15 dk'dan bitişe kadar ortalama mutlak hata, ortalama gerçek sayının ≤ %20'si ise geçer. Her hafta derslerin ≥ %80'i geçmeli.
- UR-OC-09: URD doğruluk hedefi vermez; ufka göre ortalama mutlak hata raporlanır.

Veri MOCK'tur ve hep aynı ders programı ile hava durumunu kullanır. Bu yüzden skorlar gerçek bir binadaki başarıyı göstermez. Twin Run'da havalandırma farklı çalışacağı için model o veriyle yeniden değerlendirilmelidir.
