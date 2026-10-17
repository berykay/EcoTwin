# Senaryo sözleşmesi — taslak

Senaryo dosya biçimi ve çalıştırma sistemi henüz yoktur. Bir senaryo için `scenario_id`, açıkça belirlenmiş başlangıç girdileri, simülasyon zaman aralığı ve tekrarlanabilir bir seed düşünülebilir. Alanlar öneridir; henüz bağlayıcı değildir.

Baseline ve twin karşılaştırması aynı senaryo girdileri ve seed ile eşleştirilmelidir; değişen kontrol yaklaşımı gibi karşılaştırma değişkeni ayrıca kaydedilmelidir. Run kimliği (`run_id`) her çalıştırmayı tanımlayabilir. Gerçek occupancy varsa yalnız ayrı değerlendirme etiketi olarak tutulmalı, tahminleyici veya kontrol girdisine verilmemelidir.

Seed'in kapsamı, senaryo sürümleme, zaman adımı, başlangıç koşulları, çıktı saklama ve eşleştirme metadata'sı ekipçe kararlaştırılmalı. Henüz örnek senaryo dosyası, gerçek veri veya uygulanan doğrulama bulunmuyor.
