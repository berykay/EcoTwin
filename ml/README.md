# ML çalışma alanı iskeleti

Bu alan offline makine öğrenmesi çalışmaları için ayrıldı. Henüz model seçimi, eğitim, tahmin veya ML bağımlılığı eklenmedi; Python paketleri yalnız çalışma sınırlarını tanımlar.

- `preprocessing/`: kaydedilmiş verilerin hazırlanması ve özellik çıkarımı.
- `training/`: model eğitimi ve model çıktılarının üretilmesi.
- `evaluation/`: aday modellerin değerlendirilmesi ve raporlanması.

İlişkili gözlemlerin eğitim ve test kümelerine karışmaması için zaman/senaryo bazlı ayırma planlanmalı. Gerçek kişi sayısı offline eğitim/değerlendirme etiketi olabilir; canlı tahminin girdisi olamaz.

İleride canlı tahmin backend uygulama sınırından kullanılabilir; henüz backend entegrasyonu veya çalışır eğitim akışı yok. Model ve bağımlılık seçimi ilgili görev sahiplerine aittir. Küçük örnek girdiler kökteki `data/` altında; yerelde üretilecek model ve rapor çıktıları `ml/artifacts/` altında tutulabilir (Git dışında).
