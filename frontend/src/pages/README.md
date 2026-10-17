# Sayfalar

Her URD ekranı için bir sayfa vardır; rotalar `src/app/router.ts` içindedir (kütüphanesiz hash yönlendirme).

| Sayfa | Rota | Durum |
| --- | --- | --- |
| `FloorPage` | `#/kat` | Çalışıyor: 9 oda, yalnız Derslik 1 canlı |
| `RoomPage` | `#/oda/:id` | Derslik 1 canlı; diğer odalar "bağlı değil" |
| `HistoryPage` | `#/gecmis` | Kısmi: Derslik 1 son 60 dk |
| `SimulationPage` | `#/simulasyon` | Çalışıyor: Derslik 1 için kısa "ne olur" tahmini (`/api/simulation/*`) |
| `EnergyPage`, `ComparisonPage`, `AlertsPage`, `SettingsPage` | `#/enerji`, `#/karsilastirma`, `#/alarmlar`, `#/ayarlar` | Yer tutucu (`PlannedPage`) |

Yer tutucu sayfalar ilgili URD maddelerini ve gereken API'yi listeler; değer üretmez. Bir ekranı geliştirirken `PlannedPage` çerçevesini gerçek içerikle değiştirin. Ayrıntılı eşleme: `docs/FRONTEND-ROADMAP.md`.

`SimulationPage` ile `ComparisonPage` farklıdır: Karşılaştırma, değerlendirme için bir haftalık twin ve manuel baseline koşularını yan yana koyar (UR-UX-06); Simülasyon ise tek oda için, dijital ikizin kendi modeliyle çalışan kısa ve etkileşimli bir "ne olur" tahminidir. Tahmin ölçüm değildir, canlı simülasyonu ve cihazları değiştirmez. Sözleşme: `docs/contracts/simulation-v1.md`.
