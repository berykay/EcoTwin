# Frontend yol haritası (URD → ekran)

Bu belge, User Requirements Document'taki (URD) dashboard gereksinimlerini frontend iskeletindeki yerlerine eşler. Amaç, ekip arkadaşlarının hangi ekranı, hangi veriyle ve nerede geliştireceğini görmesi. Kişi ataması veya tamamlanma durumu bildirmez.

## Bugünkü durum

- **Çalışan:** kat planı (9 oda), Derslik 1 oda sayfası (CO₂, sıcaklık, havalandırma, komut onayı, son 60 dk geçmiş). Veri `simülatör → MQTT → backend → PostgreSQL → /api/demo/room` zincirinden gelir.
- **İskelet:** uygulama kabuğu, hash yönlendirme, rol önizlemesi, URD terimleriyle domain tipleri, URD limit yapılandırması.
- **Çalışan (tahmin):** Simülasyon sayfası, tek oda için kısa "ne olur" tahmini üretir (model tahmini, ölçüm değil). Karşılaştırma sayfasından farkı: Karşılaştırma bir haftalık twin ve manuel baseline koşularını değerlendirme için yan yana koyar (UR-UX-06); Simülasyon etkileşimli, dakikalar süren ve yalnız twin modeline dayanan bir tahmindir.
- **Yer tutucu:** enerji, karşılaştırma, alarmlar, ayarlar. Bu sayfalar değer üretmez; yalnız gereksinimleri ve gereken veriyi listeler.
- **Kural:** Bağlı olmayan oda, sensör veya cihaz için sahte canlı değer gösterilmez; "Bağlı değil" yazılır.

## Ekran eşlemesi

| Ekran (rota) | URD | Kullanım senaryosu | Gereken veri / API | Kod yeri |
| --- | --- | --- | --- | --- |
| Kat planı (`#/kat`) | UR-UX-02, UR-UX-07 | I | Tüm odaların son durumu (büyüklükler, doluluk durumu, eyleyiciler, veri yaşı) | `pages/FloorPage.tsx`, `components/FloorPlan.tsx`, `config/floor.ts` |
| Oda ayrıntısı (`#/oda/:id`) | UR-UX-01, UR-UX-03, UR-OC-01, UR-RC-02 | I, XI | Oda başına 4 büyüklük (sıcaklık, nem, CO₂, PM2.5), kişi sayısı, klima/setpoint, temizleyici, havalandırma, pencere, öneri gerekçesi | `pages/RoomPage.tsx`, `components/RoomPlan.tsx`, `ReadingsPanel.tsx`, `VentilationControl.tsx` |
| Override | UR-RC-03, UR-RC-04, UR-RC-05 | XI | Süreli override API'si, kalan süre, denetim kaydı | Şimdilik `VentilationControl` (demo: elle komut) |
| Geçmiş (`#/gecmis`) | UR-UX-04, UR-DA-08 | II | Oda, büyüklük ve aralık parametreli geçmiş; doluluk dönemleri | `pages/HistoryPage.tsx`, `components/HistoryChart.tsx` |
| Simülasyon (`#/simulasyon`) | UR-UX-01 (oda ayrıntısına ek) | — | `GET /api/simulation/defaults`, `POST /api/simulation/forecast` (`docs/contracts/simulation-v1.md`) | `pages/SimulationPage.tsx`, `components/SimulationControls.tsx`, `ForecastChart.tsx`, `ForecastSummary.tsx`, `lib/simulation.ts` |
| Enerji (`#/enerji`) | UR-UX-05, UR-PM-01 | III | Günlük kWh (oda × cihaz) | `pages/EnergyPage.tsx` |
| Karşılaştırma (`#/karsilastirma`) | UR-UX-06, UR-PF-01..04, UR-CN-04 | XII | Twin ve baseline koşu metrikleri | `pages/ComparisonPage.tsx` |
| Alarmlar (`#/alarmlar`) | UR-AL-01..05, UR-DA-07, UR-WN-02 | VIII–X | Backend'in ürettiği alarm listesi/akışı | `pages/AlertsPage.tsx` |
| Ayarlar (`#/ayarlar`) | UR-CT-09, UR-CT-10, UR-RC-03, UR-SM-08, UR-CN-05 | — | Ayar okuma/yazma, rol doğrulama, simülatör hız komutu | `pages/SettingsPage.tsx`, `config/limits.ts` |
| Dil | UR-CN-08 | — | — | Çift dilli arayüz (UR-CN-08) ekibin kararıyla şimdilik bırakıldı; arayüz yalnız Türkçe |

## Ortak altyapı

- **Dil:** Arayüz yalnız Türkçedir; metinler bileşenlerde düz dize olarak durur. UR-CN-08 (çift dilli arayüz) ekibin kararıyla şimdilik bırakıldı.
- **Rol:** `app/contexts.ts` içindeki `can.*` yalnız arayüzü gizler. Gerçek yetkilendirme (UR-CN-05) backend işidir.
- **Limitler:** `config/limits.ts` URD varsayılanlarını tutar. CO₂ bantları ve grafik çizgileri buradan okunur. Operatör ayarı backend'e taşınınca bu dosya yalnız varsayılan olarak kalır.
- **Kat yerleşimi:** `config/floor.ts` URD Şekil 1 varsayımıdır. Gerçek ölçüler bilinince yalnız bu dosya değişir. `demoRoomId`, odanın canlı veriye bağlı olduğunu belirtir.
- **Domain tipleri:** `types/domain.ts` URD sözlüğüyle adlandırılmıştır; backend sözleşmesi kesinleşince alan adları uyarlanmalıdır. Demo tipleri (`types/demo.ts`) ayrı kalır.

## Bilinen açıklar

- **Veri eskime ölçütü:** Bugün 10 sn'lik gerçek zamana bakılıyor. URD veri yaşını simülasyon zamanıyla tanımlar (UR-DA-01: 60 sn). Hızlandırılmış koşularda backend'in `stale` hesabı simülasyon zamanına göre yapılmalıdır.
- **Doğrudan komut:** Demo düğmesi doğrudan aç/kapat komutu gönderiyor. URD'de cihazları twin otomatik yönetir; kullanıcı yalnız süreli override yapar. Override API'si gelince düğme bu akışa dönüşmeli.
- **Tek oda:** Simülatör tek oda ve sabit doluluk kullanıyor. Çok oda, doluluk senaryosu ve PM2.5/nem modelleri simülatör ekibinin işi (UR-SM-01..23; aydınlatma URD'de Won't Have).
- **Kimlik doğrulama:** Yok. Rol seçici yalnız önizlemedir.
