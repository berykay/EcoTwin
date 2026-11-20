# Sayfalar

Her URD ekranı için bir sayfa vardır; rotalar `src/app/router.ts` içindedir (kütüphanesiz hash yönlendirme). Veriler `docs/contracts/dashboard-api.md` uç noktalarından gelir.

| Sayfa | Rota | Durum |
| --- | --- | --- |
| `FloorPage` | `#/kat` | Canlı kat: özet göstergeler, kat planı ya da oda kartları (sıcaklık / CO₂ / PM2.5 / doluluğa göre renk), oda tablosu (kişi tahmini dahil), etkin alarmlar, karar kaydı |
| `RoomPage` | `#/oda/:id` | Okumalar, doluluk tahmini, üstten görünüm, son 60 dk, odanın alarmları ve kararları, kullanıcı müdahalesi (`/api/overrides`) |
| `HistoryPage` | `#/gecmis` | Koşu, oda, ölçüm ve zaman aralığı (son 60 dk / 6 sa / 24 sa, bir gün, tüm koşu, özel aralık) seçimi; konfor bandı ya da sınır dışı dönemler işaretli, dönem tablosu (UR-UX-04, `GET /api/rooms/{id}/history`) |
| `EnergyPage` | `#/enerji` | `GET /api/energy`: gün, oda ve cihaz bazında kWh |
| `AlertsPage` | `#/alarmlar` | `GET /api/alerts`: etkin ve son değişen alarmlar (anomali ve takılı sensör dahil; anomalide cihaz adı) |
| `ComparisonPage` (Raporlar) | `#/karsilastirma` | Bitmiş bir ikiz ve referans koşusunu seçip karşılaştırır (`GET /api/runs/compare`): enerji, tasarruf, oda bazında konfor ve hava kalitesi uyumu; koşu listesi |
| `SimulationPage` (Ya-olursa) | `#/simulasyon` | Derslik 1 için kısa "ne olur" tahmini (`/api/simulation/*`) |
| `SettingsPage` | `#/ayarlar` | `GET/PUT /api/settings`: Operatör kontrol modunu, müdahale süresini ve oda sınırlarını düzenler; diğer roller salt okur |
| `DemoPage` | `#/demo` | Koşu başlat/durdur, hız, duraklat/sürdür ve ileri sar (`POST /api/runs`, `/api/runs/{id}/...`); etkin koşunun simüle saati, hafta çizelgesi, gerçek hızı ve kalan süresi (`GET /api/floor`); renklendirilmiş simüle kat; karşılaştırmaya hazırlık adımları; ikizin teknik durumu ve adım döngüsü (`GET /api/twin/status`) |

Arayüz metinleri `src/i18n/tr.ts` ve `en.ts` içindedir (varsayılan Türkçe, üst bardan EN). Öneri gerekçeleri `reason_code`'dan, alarm metinleri `kind`'dan üretilir. Kontrol, alarm ve enerji hesabı backend'dedir; sayfalar yalnız gösterir.

Giriş penceresi şifreyi `POST /api/session`'a gönderir; sunucu demo hesaplarını doğrular ve imzalı bir oturum belirteci verir. Değişiklik yapan istekler bu belirteci taşır; sunucu belirteci reddederse (süresi doldu, backend yeniden başladı) arayüz İzleyici'ye döner ve girişi yeniden sorar. Operatör modunda arayüz maviye döner.

`SimulationPage` ile `ComparisonPage` farklıdır: Karşılaştırma, değerlendirme için bir haftalık twin ve manuel baseline koşularını yan yana koyar (UR-UX-06); Simülasyon ise tek oda için, dijital ikizin kendi modeliyle çalışan kısa ve etkileşimli bir "ne olur" tahminidir. Tahmin ölçüm değildir, canlı simülasyonu ve cihazları değiştirmez. Sözleşme: `docs/contracts/simulation-v1.md`.
