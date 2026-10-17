# API erişimi

Backend HTTP çağrıları burada toplanır. Bugün yalnız `demoApi.ts` vardır (`/api/demo/room`, `/api/demo/ventilation`); 2xx dışı yanıtlar `ApiError` olarak döner ve metne arayüzde çevrilir. Frontend PostgreSQL veya MQTT broker'a doğrudan erişmez.

Ürün API'si kesinleştiğinde (bkz. `docs/contracts/`) her alan için ayrı bir dosya ekleyin (ör. `roomsApi.ts`, `alertsApi.ts`) ve dönüş tiplerini `src/types/domain.ts` ile eşleyin.
