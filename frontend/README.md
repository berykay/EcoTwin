# EcoTwin frontend

React ve Vite ile hazırlanmış temel EcoTwin arayüzü. Sayfa backend servis durumunu `/api/health` ve `/api/health/ready` uçlarından okur.

## Yerel çalıştırma

```sh
npm ci
npm run dev
```

Geliştirme sunucusu `http://localhost:5173` adresinde açılır ve `/api` isteklerini varsayılan olarak `http://127.0.0.1:8000` adresine yönlendirir. Farklı bir backend adresi için `API_PROXY_TARGET` ortam değişkenini ayarlayın.

## Docker

Compose kullanırken `API_PROXY_TARGET=http://backend:8000` ayarlayın. Uygulama 5173 portunu dinler.

```sh
npm run build
npm run lint
```

## Geliştirme alanları

`src/components/` tekrar kullanılabilir bileşenler, `src/pages/` ekranlar, `src/services/` API erişimi, `src/types/` TypeScript veri tipleri içindir. Her klasörde kapsamı açıklayan README var; mevcut App.tsx bağlantı ekranı yerinde korunur. Henüz kat planı veya yeni ürün ekranı yoktur.
