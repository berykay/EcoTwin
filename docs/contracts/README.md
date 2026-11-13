# Veri ve mesaj sözleşmeleri (taslak)

Bu notlar ekip görüşmesi için başlangıç önerileridir; kesinleşmiş API, MQTT veya veritabanı sözleşmesi değildir. Bu genel taslaklar için ürün doğrulaması, migration ve JSON Schema henüz yoktur; alttaki demo v1 ayrı, dar bir uygulamadır. Alan adları, kimlik üretimi, saklama ve hata davranışı uygulamadan önce ilgili ekiplerce kararlaştırılmalıdır.

- [Telemetri taslağı](telemetry.md)
- [Komutlar ve zaman alanları](commands.md)
- [Senaryo ve eşleştirme](scenarios.md)

Gerçek occupancy/kişi sayısı yalnız ayrı bir değerlendirme etiketi olabilir; telemetri tahminleyicisinin veya kontrol girdisinin parçası olmamalıdır.

## Çalışan örneğin dar sözleşmesi

[Tek oda demo v1](demo-v1.md) yalnız örnek uygulamanın kullandığı API ve MQTT biçimini sabitler. Yukarıdaki genel ürün taslakları ayrı kalır.

## Tam kat simülatörü

[Simülatör sözleşmesi v1](simulator-v1.md), SDD'ye göre simülatör ile EcoTwin arasındaki MQTT topic'lerini, mesajları, lockstep kurallarını, Evaluation Log biçimini ve senaryo dosyalarını tanımlar. Backend tarafındaki karşılığı `backend/app/twin/` altındadır.

## Arayüz API'si

[Dashboard API sözleşmesi](dashboard-api.md), arayüzün okuduğu ve yazdığı REST uç noktalarını (IF-09) örnek cevaplarla tanımlar: uygulananlar ve biçimi sabitlenmiş planlananlar.

## Kontrol ve alarm yorumları

[URD yorumları](control-interpretations.md), kontrol ve alarm kodunun URD'nin açıkça söylemediği yerlerde ne yaptığını (ayar değeri, ön koşullandırma, pencere, 10 dk kuralı, tahmin yokken doluluk…) gerekçesiyle listeler. Değiştirmek isteyen önce buraya bakmalı.
