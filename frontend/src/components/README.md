# Paylaşılan arayüz bileşenleri

Kat ve oda:

- `FloorPlan.tsx`: `config/floor.ts` yerleşimine göre 9 oda, kat planı ya da oda kartları olarak. Odalar sıcaklık, CO₂, PM2.5 ya da doluluğa göre değerle sürekli değişen bir ısı haritası rengi alır (`lib/readings.ts`; eşikler `config/limits.ts`'teki URD sınırları); her odada kişi tahmini, seçilen değer ve cihaz çipleri (AC, VU, PU), açık pencere dış duvarda kesikli. Canlı kat ve Demo sayfalarında kullanılır.
- `RoomTopView.tsx`: bir odanın üstten görünümü (prototipten); cihaz ve pencere durumu, doluluk tahminine göre dolu koltuklar.
- `SensorChart.tsx`: bir odanın seçilen aralıktaki sensör okumaları; klima ve pencere şeritleriyle (oda sayfası).
- `HistoryChart.tsx`: geçmiş sayfasının grafiği. Tek ölçüm; konfor bandı ya da sınır çizgisi, sınır dışı dönem şeridi ve çizginin sınır dışı kısmı kırmızı, uzun aralıkta ortalama ve en düşük–en yüksek alanı, ilgili cihaz şeritleri, üstüne gelince değer.
- `DecisionLog.tsx`: ikizin komutları ve gerekçeleri (`reason_code`'dan), "uygulandı / onay bekliyor".
- `AlertList.tsx`: backend'in açtığı alarmlar.
- `RunsTable.tsx`: `GET /api/runs` listesi.
- `OverridePanel.tsx`: oda sayfasında kullanıcı müdahalesi (`GET/POST/DELETE /api/overrides`); odanın kullanıcısı cihazı süreli ayarlar, herkes durumunu görür.
- `LimitsTable.tsx`: `config/limits.ts` değerlerinin salt okunur tablosu.

Kabuk: `SignInDialog.tsx` (giriş penceresi, `POST /api/session`), `ThemeToggle.tsx`.

Ya-olursa sayfası: `SimulationControls.tsx`, `ForecastChart.tsx`, `ForecastSummary.tsx`.

Demo / Değerlendirme sayfası:

- `RunMonitor.tsx`: etkin ya da son koşu; simüle saat, hafta çizelgesi (`WeekTimeline`), gerçek hız, kalan süre, bağlantı durumu.
- `RunStartForm.tsx`: senaryo, koşu türü ve hız; senaryonun en kısa süresini gösterir.
- `ComparisonPrep.tsx`: referans koşusu → ikiz koşusu → Raporlar adımları.
- `StepCycle.tsx`: bir lockstep adımının süresinin EcoTwin ve simülatör arasındaki dağılımı.
