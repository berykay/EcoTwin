# EcoTwin demo arayüzü

React ve Vite arayüzü, tek bir örnek dersliği gösterir. Sıcaklık, CO₂ ve havalandırma durumu yalnızca backend'in `/api/demo/room` telemetrisinden gelir. Ekrandaki görünür uyarı, verinin demo simülasyonu olduğunu ve kalibre edilmiş fizik modeli veya ML tahmini olmadığını belirtir. Arayüz kişi sayısı üretmez veya göstermez.

## Veri ve komut davranışı

- `/api/demo/room` hemen ve her 2 saniyede bir sorgulanır. Önceki sorgu bitmeden yenisi başlamaz; istek 5 saniyede zaman aşımına uğrar. Ekran kapanırken etkin sorgu iptal edilir.
- HTTP hatası veya zaman aşımında son örnek bağlam için görünür kalabilir, ancak durum açıkça çevrimdışı olur ve havalandırma kontrolü devre dışı kalır. API `stale: true` ya da `latest: null` döndürdüğünde de kontrol kullanılamaz.
- Havalandırma isteği `/api/demo/ventilation` adresine `{ "enabled": boolean }` gövdesiyle gönderilir. `202 published` yanıtı komutun yayımlandığını gösterir; gerçek fan durumu telemetry'den okunur.
- Komut, aynı `run_id` içindeki bir ölçüm `last_command_id` değerini komut kimliğiyle ve `ventilation_on` değerini istenen durumla eşleştirdiğinde doğrulanır. Oturum değişirse önceki komut doğrulanmaz. 12 saniye içinde eşleşme gelmezse zaman aşımı bildirilir.
- Geçmiş grafik geçerli `run_id` içindeki son 60 simülasyon dakikasını gösterir: CO₂, sıcaklık, havalandırmanın açık olduğu aralıklar ve onaylanan komutlar. Eksik sıra numarasında çizgi kesilir. Simülasyon zamanı ile sunucuya ulaşma zamanı ayrı etiketlenir (ayrıntılar alttaki açılır bölümdedir).
- Plan, hava akışını yalnız canlı telemetri havalandırmayı açık gösterdiğinde çizer. Veri eski/çevrimdışıyken zemin rengi ve akış kapanır, son değer "son bilinen" olarak etiketlenir. Simülatör yeniden başlarsa ekranda bildirim çıkar.
- CO₂ bantları ve grafik çizgileri `src/config/limits.ts` içindeki URD limitlerinden gelir (1000 ppm uyum, 1200 ppm alarm eşiği). Alarm kararı backend işidir; arayüz yalnız eşiği gösterir.

## Yerel çalıştırma

```sh
npm ci
npm run dev
```

Geliştirme sunucusu `http://localhost:5173` adresinde açılır ve `/api` isteklerini varsayılan olarak `http://127.0.0.1:8000` adresine yönlendirir. Farklı bir backend adresi için `API_PROXY_TARGET` ortam değişkenini ayarlayın. Compose kullanırken `API_PROXY_TARGET=http://backend:8000` ayarlayın.

```sh
npm run build
npm run lint
```

## Yapı

- `src/app/`: uygulama kabuğu (`Shell.tsx`), hash yönlendirme (`router.ts`), sağlayıcılar ve rol/veri bağlamları.
- `src/pages/`: her URD ekranı için bir sayfa; tablo `src/pages/README.md` içinde.
- `src/components/`: plan, kat planı, ölçüm paneli, komut kontrolü, grafik, yer tutucu çerçeve.
- `src/hooks/useDemoTwin.ts`: demo API sorgusu ve komut onay durum makinesi (uygulama genelinde tek sorgu).
- `src/config/`: kat yerleşimi (`floor.ts`) ve URD limitleri (`limits.ts`).
- `src/types/`: `demo.ts` (çalışan demo sözleşmesi) ve `domain.ts` (URD terimleri).
- `src/lib/`, `src/services/`: biçimlendirme/CO₂ yardımcıları ve HTTP erişimi.

Ek kütüphane yoktur; plan ve grafikler SVG ile çizilir. Açık/koyu tema, yalnız Türkçe arayüz, klavye ile grafikte gezinme ve `prefers-reduced-motion` desteklenir. Rol seçici yalnız arayüz önizlemesidir. Ekran → URD eşlemesi: `docs/FRONTEND-ROADMAP.md`.
