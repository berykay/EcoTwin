# Senaryolar

Yeni senaryolar için yer. Simülatör ve backend bir `scenario_id`'yi önce `data/scenarios/<id>/`, sonra `data/fixtures/<id>/` altında arar; bir senaryo klasörü `fixtures/mock-w46/` ile aynı dosyaları taşır (biçim: [docs/contracts/simulator-v1.md](../../docs/contracts/simulator-v1.md) Bölüm 9).

İkiz ve baseline koşusu aynı senaryo dosyalarını ve seed'i kullanır; böylece karşılaştırmada değişen tek şey kontrol yaklaşımıdır. Arayüzün senaryo listesi `frontend/src/config/scenarios.ts` içindedir; yeni senaryo oraya da eklenir.
