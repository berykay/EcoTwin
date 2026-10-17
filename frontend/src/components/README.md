# Paylaşılan arayüz bileşenleri

Demo ekranının görsel parçaları:

- `RoomPlan.tsx`: 10 × 8 m örnek dersliğin SVG planı; zemin rengi, hava akışı, cihaz ve sensör etiketleri yalnız canlı telemetriden beslenir.
- `ReadingsPanel.tsx`: CO₂/sıcaklık değeri, simülasyon dakikası başına eğilim ve CO₂ ölçeği.
- `VentilationControl.tsx`: havalandırma düğmesi ve komutun "istek → yayın (202) → telemetri onayı" adımları.
- `HistoryChart.tsx`: son 60 simülasyon dakikası; havalandırma aralıkları ve onaylanan komutlarla.

Yeni oda veya kat görünümleri geliştirildiğinde bu bileşenler örnek olarak kullanılabilir; şu an yalnız tek demo odasına bağlıdır.

Kat ve iskelet bileşenleri:

- `FloorPlan.tsx`: `config/floor.ts` yerleşimine göre 9 oda; yalnız canlı veriye bağlı oda renklenir.
- `NotConnectedGrid.tsx`: URD'de olup henüz verisi olmayan büyüklük/cihaz kartları (değer göstermez).
- `PlannedPage.tsx`: henüz yapılmamış ekranların çerçevesi (URD maddeleri + gereken veri).
- `LimitsTable.tsx`: `config/limits.ts` değerlerinin salt okunur tablosu.
