# Senaryo sözleşmesi (eski taslak)

Bu dosya ilk iskeletteki tartışma taslağıydı. Senaryolar artık [simulator-v1.md](simulator-v1.md) Bölüm 9 ile tanımlı ve uygulanıyor. Örnek senaryo `data/fixtures/mock-w46/` altındadır (9–15 Kasım 2026, seed 4319):

| Dosya | İçerik | Kim okur |
| --- | --- | --- |
| `config.yaml` | Başlangıç, gün sayısı, seed, katılım oranı, oda kapasiteleri, ofis yerleşimi | Simülatör ve EcoTwin (IF-07) |
| `timetable.csv` | Ders programı | Simülatör ve EcoTwin |
| `weather.csv` | Dış hava | Simülatör ve EcoTwin |
| `occupancy.csv` | Gelişler, gidişler, pencere olayları, kart okumaları | Yalnız Simülatör |
| `faults.yaml` | Sensör arızaları | Yalnız Simülatör |

İkiz ve baseline koşusu aynı senaryo dosyalarını ve seed'i kullanır; karşılaştırma iki koşunun Evaluation Log'larından yapılır (Bölüm 8, `GET /api/runs/compare`). Gerçek kişi sayısı yalnız simülatörde ve Evaluation Log'da kalır; EcoTwin'e verilmez. Senaryo üretici: `simulator/tools/make_mock_scenario.py`; ayrıntı: [../simulator/scenarios.md](../simulator/scenarios.md).
