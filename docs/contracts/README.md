# Veri ve mesaj sözleşmeleri

Simülatör, EcoTwin (backend) ve arayüz arasındaki sözleşmeler. Aşağıdakiler uygulanmıştır ve testlerle sınanır; bir sözleşme değişmeden önce ilgili ekipler anlaşmalıdır.

| Sözleşme | Ne tanımlar | Uygulama |
| --- | --- | --- |
| [Simülatör sözleşmesi v1](simulator-v1.md) | SDD'ye göre simülatör ile EcoTwin arasındaki MQTT topic'leri, mesajlar (IF-01…IF-06), lockstep kuralları, Evaluation Log biçimi (IF-12) ve senaryo dosyaları (IF-07) | `simulator/messaging/`, `backend/app/twin/` |
| [Dashboard API sözleşmesi](dashboard-api.md) | Arayüzün okuduğu ve yazdığı REST uç noktaları (IF-09), örnek cevaplarla | `backend/app/main.py`, `frontend/src/services/` |
| [URD yorumları](control-interpretations.md) | Kontrol ve alarm kodunun URD'nin açıkça söylemediği yerlerde ne yaptığı (ayar değeri, ön koşullandırma, pencere, 10 dk kuralı, tahmin yokken doluluk…) ve gerekçesi | `backend/app/twin/control.py`, `predictive.py`, `alerts.py` |
| [Ya-olursa tahmini v1](simulation-v1.md) | Derslik 1 için kısa "ne olur" tahmini (IF-11) | `backend/app/services/twin_model.py` |
| [Tek oda demo v1](demo-v1.md) | İlk iskeletin tek odalı demosu; `scripts/verify_demo.py` bunu kullanır | `simulator/scenarios/demo_v1.py`, `backend/app/services/demo.py` |

Gerçek kişi sayısı yalnız Evaluation Log'da bulunan bir değerlendirme etiketidir; doluluk tahmininin veya kontrolün girdisi değildir.

İlk iskeletteki tartışma taslakları ([telemetri](telemetry.md), [komutlar ve zaman](commands.md), [senaryolar](scenarios.md)) yukarıdaki sözleşmelerle yerini aldı; dosyalar yalnız ilgili bölümlere yönlendirir.
