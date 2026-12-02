# Dashboard API sözleşmesi (IF-09)

Bu belge arayüzün backend'den okuduğu ve backend'e yazdığı REST uç noktalarını tanımlar. Kaynak SDD Bölüm 5.3 ve Tablo 19'dur. Buradaki bütün uç noktalar main'de çalışıyor ve testli.

## 1. Ortak kurallar

- JSON, UTF-8. Alan adları `snake_case`; birim adın parçasıdır (`temperature_c`, `co2_ppm`, `energy_wh`).
- Bilinmeyen ya da henüz olmayan değer **`null`'dır**; alan hiçbir zaman eksik bırakılmaz.
- Zamanlar **simüle zamandır**, katın saat dilimiyle ISO 8601 (`2026-11-09T09:02:00+03:00`). Duvar saati yalnızca `requested_at`, `started_at`, `ended_at` alanlarındadır.
- `run_id` verilmezse en yeni ikiz koşusu kullanılır (verisi olan önce gelir). Her cevap hangi koşuyu gösterdiğini `run_id`, `scenario_id` ve `state` alanlarıyla söyler.
- Arayüz canlı verileri **2 saniyede bir** sorgular (SDD 4.4).
- Hata kodları: `404` koşu ya da oda yok; `409` çakışma (ör. koşu zaten çalışıyor); `422` geçersiz istek; `503` veritabanı ya da broker yok. Hata gövdesi FastAPI biçimindedir: `{"detail": "..."}`.
- Gösterilen değerler sensör okumalarıdır. Simülatörün gerçek değerleri ve gerçek kişi sayısı EcoTwin'e hiçbir zaman gelmez.

## 2. Uygulanan uç noktalar

### `GET /api/floor?run_id=` — katın anlık durumu

Her oda için son geçerli ölçümler, cihazlar, pencere, doluluk tahmini ve Data Age. Kat planı ve oda kartları bunu okur.

```json
{ "run_id": "twin-mock-w46-20261110-144228", "scenario_id": "mock-w46", "state": "running",
  "step": 933, "simulated_at": "2026-11-09T15:34:00+03:00", "live": true, "degraded": false, "paused": false,
  "rooms": [
    { "room_id": "classroom-1", "kind": "classroom", "name_tr": "Derslik", "name_en": "Classroom", "capacity": 40,
      "step": 933, "simulated_at": "2026-11-09T15:34:00+03:00",
      "temperature_c": 18.4, "relative_humidity_pct": 38.6, "co2_ppm": 454.0, "pm25_ugm3": 3.1,
      "data_age_s": 0.0, "stale": false,
      "quantity_age_s": { "temperature_c": 0.0, "relative_humidity_pct": 0.0, "co2_ppm": 0.0, "pm25_ugm3": 0.0 },
      "stale_quantities": [],
      "window_state": "open",
      "ac_state": "standby", "ac_setpoint_c": 22.0, "vent_state": "standby", "purifier_state": "standby",
      "energy_wh": 0.0,
      "headcount": 0, "occupancy_state": "unoccupied", "occupancy_low_confidence": false, "co2_headcount": null,
      "occupancy_at": "2026-11-09T15:34:00+03:00" } ] }
```

- `paused`: ikiz koşusu duraklatıldı; değerler günceldir ve `live` `true` kalır.
- `live`: koşu izleniyor, son 10 saniyede bir adım onaylandı (ya da koşu duraklatıldı) ve EcoTwin Degraded değil. `false` ise (koşu bitti, simülatör durdu, bağlantı yok) arayüz değerleri "güncel değil" diye göstermeli. `degraded: true` ayrıca "simülatörle bağlantı yok, cihazlar son ayarında" uyarısıdır (UR-CN-07).
- `kind`: `head`, `office`, `classroom`. Ofislerde `vent_state` her zaman `null`'dır (havalandırma ünitesi yok).
- `data_age_s`: odanın son ölçümünün katın en son ölçümünden kaç simüle saniye eski olduğu; tek bir odanın sensörü sustuğunda büyür. `quantity_age_s` her Room Quantity'nin kendi yaşıdır; tek bir sensör sustuğunda yalnız onun büyüklükleri `stale_quantities`'e girer (SDD: veri yaşı değer bazında; kullanım senaryosu I-4B). `stale`, odanın son ölçümü ya da herhangi bir büyüklük 60 saniyeyi aşınca `true` olur (UR-DA-01). Veri hiç yoksa `stale: true`, değerler `null`. Bütün katın verisi durduğunda bunu `data_age_s` değil `live` gösterir.
- `energy_wh`: odadaki cihazların **son adımda** harcadığı enerji (toplam değil).
- `headcount`, `occupancy_state`: doluluk tahmini. Koşunun ilk ~30 simüle dakikasında ve model yüklü değilken `null`'dır; arayüz bunu "tahmin yok" diye göstermeli, "boş" diye değil. `occupancy_at` tahminin zamanıdır (birkaç adım geride olabilir).

### `GET /api/floor/rooms/{room_id}/history?minutes=60&run_id=` — oda geçmişi

Son `minutes` simüle dakika (1–1440), adım başına bir satır, eskiden yeniye. Grafikler bunu okur (UR-UX-04).

```json
{ "run_id": "twin-mock-w46-20261110-144228", "scenario_id": "mock-w46", "state": "running",
  "room_id": "classroom-1",
  "readings": [
    { "step": 932, "simulated_at": "2026-11-09T15:33:00+03:00",
      "temperature_c": 18.4, "relative_humidity_pct": 38.0, "co2_ppm": 448.0, "pm25_ugm3": 2.1,
      "window_state": "open", "ac_state": "standby", "ac_setpoint_c": 22.0,
      "vent_state": "on", "purifier_state": "standby", "headcount": null } ] }
```

Geçersiz ölçümler (Plausible Range dışı, UR-DA-06; ya da aynı adımda saçma değer gönderen sensörün diğer ölçümleri) gösterilmez, o alan `null` olur. Oda sayfasının canlı grafiği bu ucu okur; sınır dışı dönemleri işaretleyen geçmiş görünümü aşağıdaki uçtur.

### `GET /api/rooms/{room_id}/history?quantity=&from=&to=&minutes=&run_id=` — ölçüm geçmişi ve sınır dışı dönemler

UR-UX-04 ve kullanım senaryosu II: bir odanın bir ölçümü, seçilen zaman aralığında, konfor bandı ya da hava kalitesi sınırı dışında kalan dönemleriyle. Yol ve parametreler SDD Tablo 19'daki gibidir; `minutes` bizim eklememizdir.

- `quantity` (zorunlu): `temperature_c`, `co2_ppm`, `pm25_ugm3`, `relative_humidity_pct`.
- `from`, `to`: simüle zaman, ISO 8601. Saat dilimi yazılmazsa katın saatidir (+03:00). Verilmezse koşunun ilk ve son verili dakikası alınır.
- `minutes`: `from` yerine "son N dakika" (`to`'ya ya da son veriye kadar). `from` ile birlikte verilemez.
- Hatalar: bilinmeyen oda ya da koşu `404`; geçersiz ölçüm, `from` ≥ `to` ya da `from` ile `minutes` birlikte `422`.

```json
{ "run_id": "twin-mock-w46-20261112-220531", "scenario_id": "mock-w46", "state": "finished",
  "room_id": "office-1", "quantity": "temperature_c",
  "limits": { "kind": "comfort_band", "low": 20.0, "high": 24.0 },
  "available": { "from": "2026-11-09T00:00:00+03:00", "to": "2026-11-16T00:00:00+03:00" },
  "from": "2026-11-09T00:00:00+03:00", "to": "2026-11-16T00:00:00+03:00",
  "bucket_minutes": 10,
  "points": [ { "simulated_at": "2026-11-09T00:10:00+03:00", "value": 17.56, "min": 17.3, "max": 17.9 } ],
  "outside": [ { "from": "2026-11-09T00:00:00+03:00", "to": "2026-11-10T10:37:00+03:00", "minutes": 2077,
                 "side": "below", "extreme": 12.3 } ],
  "outside_minutes": 8677, "minutes_with_data": 10080,
  "states": { "ac": [ { "from": "2026-11-10T10:24:00+03:00", "to": "2026-11-10T18:08:00+03:00" } ],
              "purifier": [], "window": [] } }
```

- Bir okuma kendi adımının sonundaki zamanı taşır, yani `(t − 1 dk, t]` dakikasını temsil eder. Dönem ve aralıklarda `from` ilk dakikanın başı, `to` son dakikanın sonudur.
- `limits`: koşunun başladığı ayarlardaki oda sınırları (`runs.settings_snapshot`; karşılaştırma ucuyla aynı kaynak). Sıcaklıkta konfor bandı (`low`–`high`), CO₂ ve PM2.5'te üst sınır (`low: null`). Nemin URD'de sınırı yoktur: `limits: null`, `outside: []`.
- Karşılaştırmalar karşılaştırma sayfasıyla aynıdır: sıcaklık `low ≤ T ≤ high` ise içeride, CO₂ ve PM2.5 `değer < sınır` ise içeridedir.
- `outside`: art arda sınırın aynı tarafında kalan dakikalar; `extreme` o dönemin en yüksek (`above`) ya da en düşük (`below`) okumasıdır. Dönemler her zaman dakika çözünürlüğünde hesaplanır. Verisi olmayan ya da geçersiz bir dakika dönemi böler (veri yokken "sınır dışı" sayılmaz). Dönemler oda boşken de işaretlenir: URD sınır dışı dönemleri dolulukla sınırlamaz.
- `points`: en fazla 1440 nokta. Aralık bir günden uzunsa okumalar `bucket_minutes` dakikalık kovalara toplanır (bir hafta için 10 dk); `value` kovanın ortalaması, `min`/`max` en düşük ve en yüksek okumasıdır. `simulated_at` kovanın sonudur. Verisi olmayan kovanın noktası yoktur.
- `states`: cihazın açık (`on`), pencerenin açık (`open`) olduğu aralıklar. Odada olmayan cihazın anahtarı yoktur (ofislerde `vent`).
- Seçilen aralıkta veri yoksa `points: []` döner (senaryo II, 4B); `available` koşunun verili aralığını söyler.

### `GET /api/recommendations?since=&run_id=` — komutlar ve önerileri

EcoTwin'in gönderdiği her komut, gerekçesiyle birlikte (UR-RC-01/02). `since` imleçtir: cevaptaki `next` bir sonraki sorguda `since` olarak gönderilir, böylece iki sorgu arasında hiçbir öneri kaçmaz.

```json
{ "run_id": "twin-mock-w46-20261110-144228", "scenario_id": "mock-w46", "state": "running",
  "items": [
    { "recommendation_id": 6, "command_id": "9adfbcc1-5f26-4f96-9a2c-5c4bfd18d927", "step": 575,
      "issued_at": "2026-11-09T09:36:00+03:00", "room_id": "classroom-1", "actuator_id": "classroom-1.vent",
      "operating_state": "on", "setpoint_c": null, "source": "twin",
      "reason": "CO2 918 ppm above 900 ppm in an occupied room", "reason_code": "co2_high",
      "confirmed": true, "confirmed_at": "2026-11-09T09:37:00+03:00" } ],
  "next": 11 }
```

- `confirmed`: simülatör cihaza uyguladığını bildirdi mi. Arayüz bir değişikliği **ancak `confirmed: true` olunca** "uygulandı" diye göstermeli.
- `source`: `twin` (otomatik), `override` (kullanıcı), `schedule`.
- `reason` İngilizce açıklamadır. Arayüz Türkçe/İngilizce metni `reason_code`'dan üretmelidir (UR-CN-08): `occupied_comfort` (oda dolu, konfor aralığında tut), `class_precondition` (ders 30 dk içinde, ön koşullandırma), `unoccupied_standby` (oda boş), `window_open_ac_off` (pencere 5 dk açık, klima kapatıldı), `co2_high`, `co2_low`, `pm25_high`, `pm25_low`, `override` (kullanıcı müdahalesi), `manual_schedule_on`, `manual_schedule_off` (manuel mod çalışma saatleri). Yalnız öngörülü modda: `predictive_precondition` (hesaplı ön koşullandırma; `reason` dersin saatini ve kaç dakika önce açıldığını yazar, ör. "Class at 09:30: AC on 12 min ahead to reach 21.0 C"), `class_setpoint` (ders 30 dk içinde, beklemedeki klimanın ayar değeri banda getirildi), `arrival_precondition` (ofis sahibinin olağan gelişinden önce), `card_arrival` (ofis sahibinin kartı okundu), `co2_forecast` (CO₂ eğilimi 10 dk içinde 900 ppm'i aşıyor), `pm25_near_limit` (dolu odada PM2.5 10'u geçti; sensör hata payı). Kararların yorumu: `control-interpretations.md`, madde 10–13.

### `GET /api/energy?run_id=` — günlük enerji

Simüle gün, oda ve cihaz başına Wh (UR-UX-05). Bir adım, başladığı güne sayılır.

```json
{ "run_id": "...", "scenario_id": "mock-w46", "state": "finished",
  "days": [
    { "day": "2026-11-09", "total_wh": 1716.0,
      "rooms": [ { "room_id": "classroom-1", "total_wh": 1167.0,
                   "actuators": { "classroom-1.ac": 0.0, "classroom-1.vent": 1167.0, "classroom-1.purifier": 0.0 } } ] } ] }
```

### Koşular (IF-06)

| Uç nokta | Ne yapar |
| --- | --- |
| `POST /api/runs` `{"scenario_id": "mock-w46", "run_type": "twin", "speed_up": 600}` | Koşu başlatır. `202` ve `{"run_id", "request_id", "state": "requested"}`. Senaryo yoksa `404`, ikiz koşusu çalışıyorsa `409`. `run_type`: `twin` ya da `baseline`; `speed_up` 1–600. |
| `POST /api/runs/{run_id}/stop` | Koşuyu durdurur. `202`; koşu yoksa `404`, çalışmıyorsa `409`. |
| `POST /api/runs/{run_id}/pause` | İkiz koşusunu iki adım arasında bekletir (simulator-v1 Bölüm 6). `202` ve `{"run_id", "request_id", "paused": true}`. Bekleme süresinde EcoTwin Degraded olmaz; `GET /api/floor` `live: true, paused: true` döner. |
| `POST /api/runs/{run_id}/resume` | Duraklatılmış ikiz koşusunu sürdürür. `202` ve `{"run_id", "request_id", "paused": false}`. |
| `POST /api/runs/{run_id}/fast-forward` `{"minutes": 60}` | Sonraki `minutes` simüle dakikayı (1–10080) anında atlar: simülatör onları EcoTwin'e göstermeden, cihazları sabit mesai takvimiyle çalıştırarak hesaplar (simulator-v1 Bölüm 6); ikiz `until_step` adımından devam eder. `202` ve `{"run_id", "request_id", "until_step"}`. Atlanan dakikalar geçmiş ve enerji görünümlerinde yoktur, karşılaştırmaya girmez. |
| `GET /api/runs` | `{"runs": [{"run_id", "scenario_id", "run_type", "state", "speed_up", "requested_at", "started_at", "ended_at"}]}`, en yeni önce. `state`: `requested`, `running`, `finished`, `rejected`, `failed`. |
| `GET /api/twin/status` | Teknik durum: `active_run`, `last_step`, `degraded`, `paused`, `fast_forward_until_step` (ileri sarma bitince `null`), `pending_commands`, adım süreleri. Demo/Değerlendirme sayfası için. `degraded: true` iken arayüz "simülatörle bağlantı yok, cihazlar son ayarında" uyarısı göstermeli (UR-CN-07). |

### `GET /api/alerts?since=&run_id=` — alarmlar

`since` bir simüle zamandır (ISO 8601). `items`: bu zamandan sonra **açılan ya da temizlenen** alarmlar; cevaptaki `next` bir sonraki sorguda `since` olarak gönderilir. `active`: henüz temizlenmemiş bütün alarmlar (arayüz bunları göstermeli). Bir alarm, koşulu 5 dakika ortadan kalkınca `cleared_at` alır (UR-AL-05).

```json
{ "run_id": "...", "scenario_id": "mock-w46", "state": "running",
  "items": [ { "alert_id": 3, "kind": "co2", "code": "co2", "severity": "warning", "room_id": "classroom-1",
               "sensor_id": null, "actuator_id": null, "message": "CO2 1240 ppm above 1200 ppm",
               "raised_at": "2026-11-09T10:12:00+03:00", "cleared_at": null } ],
  "active": [ { "alert_id": 3, "...": "..." } ],
  "next": "2026-11-09T10:12:00+03:00" }
```

| `kind` | `code` | Ne zaman açılır |
| --- | --- | --- |
| `comfort` | `comfort` | Dolu odada sıcaklık konfor aralığı dışında, 15 dk (UR-AL-01) |
| `co2` | `co2` | Dolu odada CO₂ > 1200 ppm, 10 dk (UR-AL-02) |
| `pm25` | `pm25` | Dolu odada PM2.5 > 35 µg/m³, 10 dk (UR-AL-03) |
| `window` | `window` | Pencere açık ve klima çalışıyor, 60 sn (UR-WN-02) |
| `sensor` | `sensor_silent` | Bir sensörden 180 sn ölçüm yok (UR-DA-07); `sensor_id` dolu |
| `sensor` | `sensor_stuck` | Dolu odada bir sensörün bütün ölçümleri 30 dk hiç değişmedi (UR-PM-08); `sensor_id` o sensör |
| `anomaly` | `anomaly` | Boş odada bir cihaz 20 dk "açık" bildiriyor ve bunu EcoTwin istemedi (UR-PM-07); `actuator_id` dolu |
| `connection` | `connection` | EcoTwin Degraded (simülatörle bağlantı yok); `room_id` boş, `severity: critical` |

- URD sessiz sensöre de takılı sensöre de "Sensor Alert" der; ikisi de `kind: sensor` olarak saklanır. Arayüz metni `code`'dan üretir (UR-CN-08). `message` İngilizcedir.
- `anomaly`: ön koşullandırma ve manuel modun mesai takvimi gibi EcoTwin'in kendisinin açık tuttuğu cihazlar sayılmaz. Kullanıcı müdahalesinin boş odada açık bıraktığı ya da "bekleme" komutuna uymayan cihaz sayılır (`control-interpretations.md`, madde 14).
- `sensor_stuck`: süre yalnız oda doluyken ve sensör ölçüm gönderirken sayılır; oda boşalınca ya da sensörün bir değeri değişince baştan başlar (madde 15).

### Giriş ve roller (UR-CN-05)

```
POST /api/session        { "username": "operator", "password": "123" }
200 { "token": "...", "role": "operator", "room_id": null, "expires_at": "2026-11-13T10:00:00+00:00" }
```

- Demo hesapları sabittir (prototipteki şifreler; büyük/küçük harf ve boşluk fark etmez):

  | `username` | Rol | Şifre |
  | --- | --- | --- |
  | `operator` | `operator` | `123` |
  | `head-office` | `occupant` | `başkan` |
  | `office-1` … `office-6` | `occupant` | `oda 1` … `oda 6` |
  | `classroom-1`, `classroom-2` | `occupant` | `derslik 1`, `derslik 2` |
  | `viewer` | `viewer` | şifre yok |

  `DEMO_PASSWORDS='{"operator": "..."}'` ortam değişkeni şifreleri değiştirir. Sunucu şifreleri yalnız PBKDF2 özeti olarak tutar.
- `token` imzalı bir oturum belirtecidir (HMAC-SHA256; kullanıcı, rol, oda ve bitiş zamanı). Değişiklik yapan her istekte `Authorization: Bearer <token>` gönderilir. `expires_at` duvar saatidir (varsayılan 12 saat, `SESSION_HOURS`). İmza anahtarı `SESSION_SECRET`; verilmezse backend her açılışta yenisini üretir ve eski oturumlar geçersiz olur.
- Okuma uçları (`GET`) açıktır: İzleyici şifresiz okur. Değişiklik yapan uçlar rol ister: belirteç yok ya da geçersizse `401`, rol uygun değilse `403`. Koşu kontrolü (`POST /api/runs`, `/stop`, `/pause`, `/resume`, `/fast-forward`) yalnız `operator`'dır.
- Yanlış kullanıcı adı ya da şifre `401` döner.

### Karşılaştırma (UR-UX-06, IF-12)

```
GET  /api/runs/compare?twin=<run_id>&baseline=<run_id>
200 { "scenario_id": "mock-w46", "twin_run_id": "...", "baseline_run_id": "...",
      "steps_compared": 10080, "steps_skipped": 0,
      "simulated_from": "2026-11-09T00:00:00+03:00", "simulated_to": "2026-11-16T00:00:00+03:00",
      "energy_kwh": { "twin": 412.6, "baseline": 489.3, "saving_pct": 15.7 },
      "rooms": [ { "room_id": "classroom-1", "occupied_minutes": 1840,
                   "comfort_compliance_pct": { "twin": 86.1, "baseline": 71.4 },
                   "air_quality_compliance_pct": { "twin": 93.0, "baseline": 88.2 },
                   "co2_compliance_pct": { "twin": 95.2, "baseline": 90.1 },
                   "pm25_compliance_pct": { "twin": 97.0, "baseline": 96.3 } } ] }
```

- Kaynak simülatörün Evaluation Log'larıdır (gerçek değerler ve gerçek kişi sayısı; simulator-v1 sözleşmesi Bölüm 8). Backend onları `SCENARIO_DATA_DIR/generated/evaluation-logs/{run_id}.csv` altından okur (Docker'da `data/` salt okunur bağlı). `POST /api/runs/{run_id}/evaluation-log` (Operatör) aynı dosyayı IF-12 olarak içe aktarır ve günlük enerji ile haftalık uyumu `run_metrics`'e `source: "evaluation_log"` olarak yazar; dosya yüklemez, diskte olanı okur.

### Koşu ölçütleri (UR-PM-01..03)

```
GET  /api/runs/{run_id}/metrics
200 { "run_id": "...", "run_type": "twin", "state": "finished",
      "items": [ { "room_id": "classroom-1", "period_kind": "day", "period_start": "2026-11-09T00:00:00+03:00",
                   "source": "twin", "energy_kwh": 12.4, "occupied_minutes": null,
                   "comfort_compliance": null, "air_quality_compliance": null },
                 { "room_id": "classroom-1", "period_kind": "week", "period_start": "2026-11-09T00:00:00+03:00",
                   "source": "twin", "energy_kwh": null, "occupied_minutes": 1840,
                   "comfort_compliance": 0.861, "air_quality_compliance": 0.93 } ] }
```

- ReportingEvaluation (SDD Tablo 6) ikiz koşusu sırasında her simüle günün 24:00'ünde odanın o günkü enerjisini, her haftanın sonunda ve koşu bittiğinde haftanın konfor ve hava kalitesi uyumunu yazar (`source: "twin"`). Dolu dakika EcoTwin'in kendi doluluk durumudur (URD sözlüğü); sıcaklık, CO₂ ve PM2.5 o adımın geçerli ölçümleridir.
- `source: "evaluation_log"` satırları yukarıdaki içe aktarmadan gelir: aynı ölçütler, gerçek kişi sayısına göre dolu dakikalar üzerinden (SDD 3.1). Baseline koşusunun ölçütleri yalnız bu yoldan oluşur (EcoTwin o koşuda bağlı değildir).
- İki koşu da `finished` olmalı (değilse `409`), biri `twin` biri `baseline` ve aynı senaryodan olmalı (değilse `422`). Bilinmeyen koşu ya da bulunamayan log `404`.
- Karşılaştırma iki logun **ortak adımları** üzerinden yapılır (`steps_compared`, `simulated_from`–`simulated_to`); yarıda durdurulmuş bir ikiz koşusu referansın aynı kısmıyla karşılaştırılır. İkizin görmediği adımlar (ileri sarmayla atlananlar; EcoTwin'in o koşu için cihaz raporu almadığı adımlar) iki koşudan da çıkarılır ve sayısı `steps_skipped`'tir.
- Enerji bütün odaların bütün cihazlarıdır; `saving_pct = 100 × (1 − ikiz / referans)`, referans 0 ise `null`. Dolu dakika gerçek kişi sayısı 0'dan büyük olan adımdır (senaryodan gelir, iki koşuda aynıdır). Konfor uyumu: dolu dakikalarda gerçek sıcaklık odanın konfor bandında (UR-PF-02). Hava kalitesi uyumu: CO₂ ve PM2.5 ikisi birden sınırın altında; ayrıca ayrı ayrı `co2_compliance_pct` (UR-PF-03) ve `pm25_compliance_pct` (UR-PF-04). Sınırlar ikiz koşusunun başladığı andaki ayarlardır (`runs.settings_snapshot`). Dolu dakikası olmayan odada oranlar `null`'dır.

### Override (UR-RC-03..05)

```
POST /api/overrides      { "actuator_id": "office-3.ac", "operating_state": "on", "setpoint_c": 23.0 }
201 { "override_id": 42, "state": "pending", "starts_at": "2026-11-09T10:11:00+03:00",
      "ends_at": "2026-11-09T11:11:00+03:00", "command_id": null, "held_until": null }
DELETE /api/overrides/{override_id}      → 204
GET /api/overrides?room_id=&run_id=
200 { "run_id": "...", "items": [ { "override_id": 42, "actuator_id": "office-3.ac", "room_id": "office-3",
      "user_id": "office-3", "operating_state": "on", "setpoint_c": 23.0, "starts_at": "...", "ends_at": "...",
      "state": "active", "command_id": "6f1c...", "held_until": null, "ended_by": null, "ended_at": null } ] }
```

- Yalnızca `occupant` ve yalnızca kendi odasının cihazı (başka oda `403`). `operating_state` ve `setpoint_c`'den en az biri gerekir; `setpoint_c` yalnız klimada geçerlidir ve 18–26 °C'ye kırpılır (UR-CT-08). Aynı cihazda süren bir override ya da çalışan ikiz koşusu yoksa `409`; bilinmeyen cihaz `404`.
- Override, en son adımın simüle zamanında başlar ve Operatör'ün `override_minutes` süresi kadar sürer. ControlManager onu bir sonraki adımdan itibaren `source: "override"`, `reason_code: "override"` komutuyla gönderir; klimanın açık/kapalı değişikliği 10 dakika kuralına uyar (UR-CN-06). Süre bitince ya da `DELETE` ile kontrol ikize döner. Her override `overrides` tablosunda kalır (UR-RC-05); `DELETE` onu silmez, bitişini o ana çeker.
- `state`: `held` (10 dakika kuralı bekletiyor; `held_until` ne zaman uygulanacağını söyler), `pending` (komut gönderildi ya da gönderilecek, simülatör henüz onaylamadı), `active` (simülatör uyguladı ya da cihaz zaten istenen durumda), `ended`.
- `GET` okuma ucudur, oturum istemez; `run_id` verilmezse izlenen ikiz koşusu kullanılır, en yeni override önce gelir.

### Ayarlar (UR-CT-09, UR-CT-10, UR-RC-03)

```
GET /api/settings    (PUT aynı gövdeyi alır; yalnız operator)
200 { "control_mode": "rule_based", "override_minutes": 60,
      "rooms": [ { "room_id": "classroom-1", "comfort_min_c": 20.0, "comfort_max_c": 24.0,
                   "co2_limit_ppm": 1000.0, "pm25_limit_ugm3": 15.0 } ] }
```

- `control_mode`: `manual`, `rule_based`, `predictive`. Saklı bir değer yoksa URD varsayılanları döner (`rule_based`, 60 dk, 20–24 °C, 1000 ppm, 15 µg/m³). `rooms` katın bütün odalarını kat planı sırasıyla listeler.
- PUT doğrulaması: konfor bandı Setpoint Range içinde (18 ≤ alt < üst ≤ 26 °C, UR-CT-08), CO₂ sınırı 400 ppm’den büyük ve en çok 5000 ppm (400, dış hava düzeyidir), PM2.5 sınırı 0’dan büyük ve en çok 500 µg/m³, `override_minutes` 1–1440, her oda en çok bir kez. Geçersiz gövde ya da bilinmeyen oda `422`. PUT'ta yer almayan oda değişmez. Cevap kaydedilen ayarlardır.
- Çalışan bir ikiz koşusu yeni ayarları bir sonraki adımdan itibaren kullanır. Her değişiklik kimin yaptığıyla ve önceki/sonraki haliyle `settings_changes` tablosuna yazılır (UR-CN-05). Her koşu başladığı andaki ayarları `runs.settings_snapshot`'ta saklar; karşılaştırma konforu bunlara göre ölçer.

### Diğer

- `GET /api/occupancy?run_id=`: odaların son doluluk tahmini ve 60 dakikalık öngörü (Eren). `forecast_headcounts[i]`, `made_at`'ten `i + 1` dakika sonrası içindir. `co2_headcount` ders sırasındaki dersliğin CO₂ kütle dengesinden türetilen kişi sayısıdır (UR-OC-07; diğer odalarda ve ders dışında `null`); `low_confidence` CO₂ okuması eski/reddedilmiş ya da pencere açıkken `true` olur. `building_entries_today` o günün kart okuma sayısıdır (kullanım senaryosu IV; okuyucular çıkışı kaydetmediği için üst sınırdır). Oda kartındaki `co2_headcount` aynı değerdir.
- `GET /api/simulation/defaults`, `POST /api/simulation/forecast`: "what-if" tahmini (IF-11, mevcut).
