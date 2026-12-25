# ML: doluluk tahmini

Her oda için anlık kişi sayısı (UR-OC-01/02/07/08) ve 60 dk ilerisi için dakikalık tahmin (UR-OC-09). Tek bir XGBoost modeli iki işi de yapar: `horizon` (0–60 dk) bir özelliktir, 0 anlık tahmindir.

## Çalıştırma

Depo kökünden:

```bash
pip install -r ml/requirements.txt -r simulator/requirements.txt -r data/generation/requirements.txt
bash ml/make_dataset.sh 24                       # 24 etiketli hafta -> data/generated/measured/
python -m ml.training.train                      # model + URD raporu -> ml/artifacts/ (tam eğitim, CPU'da 15-30 dk)
python -m ml.training.train --fast               # hızlı eğitim: 300 ağaç, satırların yarısı (birkaç dk)
python -m ml.training.train --device cuda        # NVIDIA GPU ile (xgboost CUDA desteğiyle kurulmuş olmalı)
python -m unittest discover -s ml/tests -t .
```

`make_dataset.sh` her hafta için farklı seed ile senaryo üretir, koşuyu çalıştırır ve sensör gürültüsü ekler (`data/generation/`). Tek seed'ler Baseline Run'dır (cihazlar mesai takvimiyle), çift seed'ler EcoTwin'in kural tabanlı modunun simülatör içinde tekrarıdır (`simulator/tools/run_rules.py`: havalandırma 900/700 ppm, klima doluluğa göre, 10 dk kuralı); canlıda CO₂ ve sıcaklık böyle davranır. Hepsi Git dışındadır; mock-w46 eğitimde yoktur, canlı ölçüm haftasıdır. Üretilen derslerde katılım %50–100 arasında değişir (2 Aralık'a kadar %68–90'dı): dar aralıkla eğitilen model Expected Headcount'a yapışıyor, mock-w46'daki tam dolu ve yarı boş dersleri 5 kişi şaşırıyordu (docs/VERIFICATION.md, 2 Aralık).

## Dosyalar

| Dosya | Ne |
| --- | --- |
| `preprocessing/features.py` | Özellikler: gürültülü sensörler, CO₂ değişim hızı, cihaz/pencere durumu, ders programı, kart okumaları |
| `training/train.py` | Haftalara göre ayırır (1–20 eğitim, 21–22 doğrulama, 23–24 test), xgboost'un kendi API'siyle eğitir, raporu yazar |
| `evaluation/urd.py` | URD skorları (UR-OC-02, UR-OC-08, UR-OC-09); her tahminciye uygulanabilir |
| `mass_balance.py` | CO₂ kütle dengesi: ders sırasındaki dersliğin kişi sayısı, N = [V·dC/dt + Q·(C − C_dış)] / G (UR-OC-07) |
| `predictor.py` | Canlı kullanım: backend yalnız bunu çağırır |

Gerçek kişi sayısı yalnız etikettir, girdi değildir; haftalar karışmaz.

## Backend entegrasyonu

```python
from ml.predictor import OccupancyPredictor

predictor = OccupancyPredictor()      # ml/artifacts/occupancy-xgb.json
rows = predictor.predict(readings, timetable, card_reads, office_assignment)
# [{"room_id", "simulated_at", "headcount", "occupancy_state", "forecast": [60 değer]}]
```

Girdiler [docs/REFERENCE.md](../docs/REFERENCE.md)'deki tablolarla aynı sütun adlarını kullanır:

| Girdi | Sütunlar | Tablo |
| --- | --- | --- |
| `readings` (her oda için son ≥30 dk, dakikalık) | room_id, simulated_at, temperature_c, relative_humidity_pct, co2_ppm, pm25_ugm3, window_open, ac_on, vent_on, purifier_on | `telemetry`, `actuator_states` |
| `timetable` | room_id, starts_at, ends_at, enrolment | `timetable` |
| `card_reads` | simulated_at, role, pseudonym | `card_read_events` |
| `office_assignment` | {pseudonym: oda} | senaryo |

Çıktının `headcount` ve `occupancy_state` alanları `occupancy_estimates` tablosuna yazılır; `forecast[i]`, i+1 dk sonrası içindir. Kurallar: 15 dk boyunca 0 ise Unoccupied (UR-OC-03), dersten 30 dk önce ders süresi için Expected Headcount (UR-OC-10). `predict` ayrıca senaryonun `attendance_rate` ve oda kapasitelerini alır (`attendance_rate=`, `capacity=`); `features.py`'deki sabitler yalnız varsayılandır.

Ders sırasındaki her derslik için `co2_headcount` da döner: CO₂ artış hızından kütle dengesiyle hesaplanan kişi sayısı (UR-OC-07, `mass_balance.py`; son 15 dakikanın en küçük kareler eğimi, havalandırma açıkken 1200 m³/h, sızıntı 0,4 ACH, 210 m³, 5,2 mL/s kişi başı). Modelin yerine geçmez, yanında tutulur: ml-s11/ml-s12 test haftalarında model ders dakikalarının %82–98'inde ±2 kişi içindeyken kütle dengesi %55–70'inde kalıyor (ortalama hata ~2,5 kişi; UR-OC-08'in %20 sınırını %7–14 ile tutuyor). Pencere açıkken ya da CO₂ okuması eski/reddedilmişken `low_confidence`, kapasiteye kırpıldığında `capacity_exceeded` işaretlenir (kullanım senaryosu V, 3B ve 4B).

Bir tam çağrı (60 ufuk) 9 oda için yaklaşık 70 ms, yalnız anlık tahmin (`forecast=False`) yaklaşık 40 ms sürer. Anlık tahmin her dakika gerekir (UR-OC-01: Data Age ≤ 60 s), 60 dk tahmini ise 5 dakikada bir yeterlidir (UR-OC-09: ≤ 300 s); backend böyle çağırır ve aradaki dakikalarda son öngörüyü kaydırarak taşır.

Entegrasyon `backend/app/services/occupancy.py`'dedir (SDD'deki OccupancyEstimator). Lockstep her adımın sonunda odaların durumunu ve kart okumalarını bellekten tahminci sürecine verir (`StepUpdate`, SDD Tablo 8); tahminci 45 dakikalık geçmişi kendi belleğinde tutar, veritabanını yalnız açılışta ve uzun boşluklardan sonra okur. Böylece tahmin 600× hızda bir adım (60 s) gecikmeyle hazırdır. Sonuç `occupancy_estimates` tablosuna yazılır; `GET /api/occupancy` oradan okur. Bir sensör susunca oda tahminsiz kalmaz: son değer taşınır ve tahmin `low_confidence` olur. Backend Docker imajı depo kökünden kurulur ve `ml/` ile `ml/artifacts/` klasörlerini içerir. Eğitilmiş model (`occupancy-xgb.json`, `occupancy-meta.json`) git'te tutulur; model yoksa backend açılışta hata verip durur (`OCCUPANCY_ENABLED=0` ile tahminci olmadan çalıştırılabilir). Pencere durumu `window_states` tablosundan gelir.

## Değerlendirme

Modeli canlıya en yakın haftaya karşı ölçmek için mock-w46'yı kural tabanlı modda koşturup gürültü eklemek yeter (veritabanı gerekmez):

```bash
cd simulator && python -m tools.run_rules --scenario mock-w46 --run-id w46-rules --data-dir ../data && cd ..
cd data/generation && python add_noise.py ../generated/evaluation-logs/w46-rules.csv --seed 46 --out ../generated/measured/w46-rules.csv && cd ../..
cp data/fixtures/mock-w46/timetable.csv data/generated/measured/w46-rules.timetable.csv
cp data/fixtures/mock-w46/occupancy.csv data/generated/measured/w46-rules.events.csv
cp data/fixtures/mock-w46/config.yaml   data/generated/measured/w46-rules.config.yaml
python -m ml.evaluation.score_week data/generated/measured/w46-rules
```

Bu hafta gerçek ikiz koşusuyla aynı sonucu verir (2 Aralık: depodaki model %81,7 / %78,8, canlı koşuda %75,9 / %74,0; eski model %82,8 / %45,5, canlı %77,6 / %50,2). Eşik: her derslikte %80 (UR-OC-02), derslerin %80'i (UR-OC-08).

## URD yorumları

- UR-OC-02: Occupied Minute = gerçek kişi sayısı > 0 olan dakika. Her oda ve hafta için hata ≤ 2 kişi olan dakikaların payı ≥ %80 olmalı.
- UR-OC-08: Bir ders, başlangıç + 15 dk'dan bitişe kadar ortalama mutlak hata, ortalama gerçek sayının ≤ %20'si ise geçer. Her hafta derslerin ≥ %80'i geçmeli.
- UR-OC-09: URD doğruluk hedefi vermez; ufka göre ortalama mutlak hata raporlanır.

Veri MOCK'tur ve hep aynı ders programı ile hava durumunu kullanır. Bu yüzden skorlar gerçek bir binadaki başarıyı göstermez. Twin Run'da havalandırma farklı çalışacağı için model o veriyle yeniden değerlendirilmelidir.
