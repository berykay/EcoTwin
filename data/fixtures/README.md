# Senaryo fixture'ları

`mock-w46/`: bir simüle haftalık örnek senaryo (9–15 Kasım 2026, seed 4319). MOCK – gerçek veri değil.

| Dosya | İçerik |
| --- | --- |
| `config.yaml` | Başlangıç, gün sayısı, seed, katılım oranı, oda kapasiteleri, ofis yerleşimi (takma adlar) |
| `timetable.csv` | Derslik ders programı ve kayıtlı öğrenci sayısı |
| `weather.csv` | Dış sıcaklık, nem ve PM2.5 (saatlik) |
| `occupancy.csv` | Gelişler, gidişler, pencere olayları, kart okumaları (yalnız simülatör) |
| `faults.yaml` | Sensör arızaları: `sensor_spike`, `sensor_dropout`, `stuck_sensor` (yalnız simülatör) |

Biçimler [docs/contracts/simulator-v1.md](../../docs/contracts/simulator-v1.md) Bölüm 9'da, nasıl üretildiği [docs/simulator/scenarios.md](../../docs/simulator/scenarios.md)'de. Yeni bir mock hafta `simulator/tools/make_mock_scenario.py` ile üretilir.
