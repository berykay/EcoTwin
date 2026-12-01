# API erişimi

Backend HTTP çağrıları burada toplanır; hepsi `lib/api.ts`'teki `apiFetch` üzerinden gider (JSON, oturum varsa `Authorization: Bearer`, 2xx dışı yanıt `ApiError`). Frontend PostgreSQL veya MQTT broker'a doğrudan erişmez.

- `floorApi.ts`: `GET /api/floor`, `GET /api/floor/rooms/{id}/history`, `GET /api/rooms/{id}/history` (ölçüm geçmişi ve sınır dışı dönemler)
- `dashboardApi.ts`: giriş (`session`), öneriler, alarmlar, enerji, koşular ve koşu kontrolü, karşılaştırma (`runs/compare`), ayarlar, müdahaleler, ikiz durumu
- `simulationApi.ts`: ya-olursa tahmini (`/api/simulation/*`)

Sözleşme: `docs/contracts/dashboard-api.md`; tipler `src/types/floor.ts` ve `dashboard.ts`.
