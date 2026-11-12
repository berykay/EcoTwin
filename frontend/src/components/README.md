# Paylaşılan arayüz bileşenleri

Kat ve oda:

- `FloorPlan.tsx`: `config/floor.ts` yerleşimine göre 9 oda; canlı veriye bağlı oda ortalama CO₂'ye göre renklenir.
- `RoomTopView.tsx`: bir odanın üstten görünümü (prototipten); cihaz ve pencere durumu, doluluk tahminine göre dolu koltuklar.
- `SensorChart.tsx`: bir odanın seçilen aralıktaki sensör okumaları; klima ve pencere şeritleriyle.
- `DecisionLog.tsx`: ikizin komutları ve gerekçeleri (`reason_code`'dan), "uygulandı / onay bekliyor".
- `AlertList.tsx`: backend'in açtığı alarmlar.
- `RunsTable.tsx`: `GET /api/runs` listesi.
- `NotConnectedGrid.tsx`: URD'de olup uç noktası henüz olmayan öğeler (değer göstermez).
- `LimitsTable.tsx`: `config/limits.ts` değerlerinin salt okunur tablosu.

Kabuk: `SignInDialog.tsx` (giriş penceresi, `POST /api/session`), `ThemeToggle.tsx`.

Ya-olursa sayfası: `SimulationControls.tsx`, `ForecastChart.tsx`, `ForecastSummary.tsx`.
