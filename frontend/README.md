# EcoTwin arayüzü

React ve Vite arayüzü, dijital ikizin kat panosudur: canlı kat, oda ayrıntısı (üstten görünüm dahil), geçmiş, enerji, alarmlar, ikiz–referans karşılaştırması, ya-olursa tahmini, ayarlar ve Demo / Değerlendirme. Bütün veriler backend'in REST API'sinden gelir (`docs/contracts/dashboard-api.md`); arayüz kontrol, alarm veya enerji hesaplamaz, yalnız gösterir.

## Veri davranışı

- `/api/floor`, `/api/recommendations`, `/api/alerts` ve `/api/runs` 2 saniyede bir sorgulanır. Öneri ve alarm listeleri sözleşmedeki `since`/`next` imleciyle okunur, böylece iki sorgu arasında kayıt kaçmaz.
- Gösterilen değerler sensör okumalarıdır. Kişi tahmini yoksa (`headcount: null`) "Tahmin yok" yazılır, "Boş" değil. Veri eskiyse "son bilinen" etiketi çıkar; `degraded: true` iken UR-CN-07 uyarısı gösterilir.
- Öneri metinleri `reason_code`'dan, alarm metinleri alarm türünden üretilir (TR/EN, UR-CN-08).
- Bir değişiklik ancak simülatör onaylayınca (`confirmed: true`) "uygulandı" olarak gösterilir.
- Bir uç nokta 404/405/501 döndürürse (örneğin henüz koşu yoksa) ilgili ekran bunu söyler ve değer üretmez.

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

- `src/app/`: uygulama kabuğu (`Shell.tsx`: üst bar, menü), hash yönlendirme (`router.ts`), sağlayıcılar ve oturum/veri bağlamları.
- `src/pages/`: her ekran için bir sayfa; tablo `src/pages/README.md` içinde.
- `src/components/`: kat planı, odanın üstten görünümü, grafik, karar kaydı, alarm listesi, giriş penceresi.
- `src/hooks/`: `useFloor` (kat), `useTwinFeed` (öneriler, alarmlar, koşular), `useRoomHistory`, `usePolling`.
- `src/i18n/`: Türkçe (varsayılan) ve İngilizce metinler.
- `src/config/`: kat yerleşimi (`floor.ts`) ve URD limitleri (`limits.ts`).
- `src/types/`, `src/services/`, `src/lib/`: API tipleri, HTTP erişimi (`lib/api.ts`), biçimlendirme ve etiket yardımcıları.

Ek kütüphane yoktur; plan ve grafikler SVG ile çizilir. Açık/koyu tema, TR/EN arayüz ve `prefers-reduced-motion` desteklenir. Giriş şifresi `POST /api/session` ile sunucuda doğrulanır; bu uç noktası olmayan eski bir backend'de (404/405/501) seçilen rol "önizleme" olarak işaretlenir ve yalnız arayüzü değiştirir; backend'e ulaşılamazsa giriş başarısız olur. Ekran → URD eşlemesi: `docs/FRONTEND-ROADMAP.md`.
