# Frontend yol haritası (URD → ekran)

Bu belge, User Requirements Document'taki (URD) dashboard gereksinimlerini frontend'deki yerlerine eşler. Amaç, ekip arkadaşlarının hangi ekranı, hangi veriyle ve nerede geliştireceğini görmesi. Kişi ataması bildirmez.

## Bugünkü durum

- **Çalışan:** canlı kat (9 oda, kişi tahmini, karar kaydı, etkin alarmlar), oda ayrıntısı (üstten görünüm, son 60 dk, odanın kararları ve alarmları), geçmiş (koşu, oda, ölçüm ve zaman aralığı seçimi; sınır dışı dönemler işaretli), enerji, alarmlar, Demo / Değerlendirme (koşu başlat/durdur, hız, duraklatma ve ileri sarma; simüle saat, hafta çizelgesi, gerçek hız ve kalan süre; simüle kat; karşılaştırmaya hazırlık; adım döngüsü). Kat planı ya da oda kartları sıcaklık, CO₂, PM2.5 ya da doluluğa göre renklenir. Veri `simülatör → MQTT → backend → PostgreSQL → REST API` zincirinden gelir (`docs/contracts/dashboard-api.md`).
- **Çalışan (tahmin):** Ya-olursa sayfası, tek oda için kısa "ne olur" tahmini üretir (model tahmini, ölçüm değil). Karşılaştırmadan farkı: Karşılaştırma bir haftalık ikiz ve referans koşularını değerlendirme için yan yana koyar (UR-UX-06); Ya-olursa etkileşimli ve yalnız ikiz modeline dayanan bir tahmindir.
- **Giriş:** `POST /api/session` demo hesaplarıyla çalışır (şifreler sözleşmede); değişiklik yapan istekler oturum belirteci ister, okuma açıktır.
- **Ayarlar:** `GET/PUT /api/settings` çalışır; Operatör kontrol modunu, müdahale süresini ve oda sınırlarını değiştirir, çalışan koşu bir sonraki adımdan itibaren uygular.
- **Kullanıcı müdahalesi:** oda sayfasında odanın kullanıcısı cihazı süreli ayarlar, herkes durumunu (10 dk kuralı, onay bekliyor, uygulandı) görür (`GET/POST/DELETE /api/overrides`).
- **Karşılaştırma:** Raporlar sayfası seçilen bitmiş ikiz ve referans koşusunu Evaluation Log'lardan, iki koşunun ortak adımları üzerinden karşılaştırır (`GET /api/runs/compare`); URD hedefinin altındaki oranlar işaretlenir.
- **Kural:** Bağlı olmayan oda, sensör veya cihaz için sahte canlı değer gösterilmez. Kontrol, alarm ve enerji hesabı backend'dedir; arayüz yalnız gösterir.

## Ekran eşlemesi

| Ekran (rota) | URD | Kullanım senaryosu | Veri / API | Kod yeri |
| --- | --- | --- | --- | --- |
| Canlı kat (`#/kat`) | UR-UX-02, UR-UX-07, UR-OC-01, UR-RC-01/02 | I | `GET /api/floor`, `/api/recommendations`, `/api/alerts` | `pages/FloorPage.tsx`, `components/FloorPlan.tsx`, `DecisionLog.tsx`, `AlertList.tsx`, `config/floor.ts` |
| Oda ayrıntısı (`#/oda/:id`) | UR-UX-01, UR-UX-03, UR-OC-01, UR-RC-02 | I, XI | `GET /api/floor`, oda geçmişi, öneriler, alarmlar | `pages/RoomPage.tsx`, `components/RoomTopView.tsx`, `SensorChart.tsx` |
| Müdahale | UR-RC-03, UR-RC-04, UR-RC-05 | XI | `GET/POST/DELETE /api/overrides` | `components/OverridePanel.tsx` (oda sayfası); yalnız odanın kendi kullanıcısı (`can.overrideRoom`) |
| Geçmiş (`#/gecmis`) | UR-UX-04, UR-DA-08 | II | `GET /api/rooms/{id}/history?quantity=&from=&to=` | `pages/HistoryPage.tsx`, `components/HistoryChart.tsx` |
| Ya-olursa (`#/simulasyon`) | UR-UX-01 (oda ayrıntısına ek) | — | `GET /api/simulation/defaults`, `POST /api/simulation/forecast` (`docs/contracts/simulation-v1.md`) | `pages/SimulationPage.tsx`, `components/SimulationControls.tsx`, `ForecastChart.tsx`, `ForecastSummary.tsx`, `lib/simulation.ts` |
| Enerji (`#/enerji`) | UR-UX-05, UR-PM-01 | III | `GET /api/energy` | `pages/EnergyPage.tsx` |
| Raporlar (`#/karsilastirma`) | UR-UX-06, UR-PF-01..04, UR-CN-04 | XII | `GET /api/runs`, `GET /api/runs/compare` | `pages/ComparisonPage.tsx`, `components/RunsTable.tsx` |
| Alarmlar (`#/alarmlar`) | UR-AL-01..05, UR-DA-07, UR-WN-02, UR-PM-07, UR-PM-08 | VIII–X | `GET /api/alerts` | `pages/AlertsPage.tsx` |
| Ayarlar (`#/ayarlar`) | UR-CT-09, UR-CT-10, UR-RC-03, UR-CN-05 | — | `GET/PUT /api/settings` | `pages/SettingsPage.tsx`, `config/limits.ts` |
| Demo / Değerlendirme (`#/demo`) | UR-SM-08, UR-CN-04, UR-CN-07 | — | `POST /api/runs`, `POST /api/runs/{id}/stop`, `GET /api/twin/status`, `GET /api/floor` | `pages/DemoPage.tsx`, `components/RunMonitor.tsx`, `FloorPlan.tsx`, `RunStartForm.tsx`, `ComparisonPrep.tsx`, `StepCycle.tsx`, `config/scenarios.ts` |
| Giriş | UR-CN-05 | — | `POST /api/session` | `components/SignInDialog.tsx`, `app/AppProviders.tsx` |
| Dil | UR-CN-08 | — | — | `src/i18n/` (varsayılan Türkçe, üst bardan EN) |

## Ortak altyapı

- **Dil:** Metinler `src/i18n/tr.ts` ve `en.ts` içindedir; `en.ts` aynı anahtarları taşımazsa TypeScript hata verir. Öneri metni `reason_code`'dan, alarm metni alarmın `code`'undan üretilir.
- **Rol:** `app/contexts.ts` içindeki `can.*` yalnız arayüzü gizler: müdahaleyi yalnız odanın kendi kullanıcısı, ayar ve koşuları yalnız Operatör yapar. Gerçek yetkilendirme (UR-CN-05) backend işidir.
- **Limitler:** `config/limits.ts` URD varsayılanlarını tutar; `/api/settings` gelene kadar Ayarlar sayfası bunları gösterir.
- **Kat yerleşimi:** `config/floor.ts` URD Şekil 1 varsayımıdır. Gerçek ölçüler bilinince yalnız bu dosya değişir.
- **Tipler:** API biçimleri `types/floor.ts` ve `types/dashboard.ts` içindedir.

## Bilinen açıklar

- **Kişi tahmini:** Koşunun ilk ~30 simüle dakikasında ve ileri sarmanın hemen ardından tahmin yoktur ya da birkaç adım geridedir; arayüz bunu "Tahmin yok" diye gösterir. Model `OCCUPANCY_ENABLED=0` ile kapatılırsa `headcount` hep `null` gelir.
- **Simülasyon kontrolleri:** Tohum, sensör arızaları ve ofis yerleşimi senaryo dosyalarındadır (`data/fixtures/mock-w46/`); arayüzden seçilmez. İleri sarma seçilen süreyi anında atlar; o sürede ikiz devre dışıdır (cihazlar sabit mesai takvimiyle çalışır), atlanan dakikalar geçmiş ve enerji görünümlerinde yer almaz ve karşılaştırmaya girmez.
- **Senaryo listesi:** Senaryoları listeleyen bir uç olmadığı için bilinen senaryolar ve süreleri `config/scenarios.ts` içinde yazılı; yeni senaryo eklenince oraya da eklenir.
