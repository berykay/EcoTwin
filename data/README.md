# Veri klasörü

Senaryo girdileri ve üretilen çıktılar. Hepsi MOCK veridir; gerçek bir binadan gelmez. Bu klasöre sır veya kişisel veri koymayın.

| Klasör | İçerik | Git |
| --- | --- | --- |
| `fixtures/mock-w46/` | Örnek senaryo (9–15 Kasım 2026): ayarlar, ders programı, hava, doluluk olayları, sensör arızaları | Evet |
| `scenarios/` | Yeni senaryolar için yer; simülatör ve backend bir senaryoyu önce burada, sonra `fixtures/` altında arar | Evet |
| `generation/` | ML eğitim verisi için sensör gürültüsü (simülatörle aynı model) ve testleri | Evet |
| `weather/` | Gerçek hava verisi eklenirse kaynağıyla birlikte burada tutulur; mock-w46 kendi `weather.csv`'sini kullanır | Evet |
| `generated/` | Üretilen dosyalar: Evaluation Log'lar (`generated/evaluation-logs/{run_id}.csv`), ML veri kümeleri | Hayır |

Docker'da bu klasör simülatöre `/data` olarak, backend'e salt okunur `/data` olarak bağlanır. Backend senaryonun yalnız `config.yaml`, `timetable.csv` ve `weather.csv` dosyalarını okur (IF-07); `occupancy.csv` ve `faults.yaml` gerçek kişi sayısını ve arızaları ele verdiği için yalnız simülatördedir. Dosya biçimleri: [docs/contracts/simulator-v1.md](../docs/contracts/simulator-v1.md) Bölüm 9.

Koşuların ölçümleri PostgreSQL'dedir (`postgres_data` Docker volume'ü), bu klasörde değil.
