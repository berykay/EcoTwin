# Simülatör sözleşmesi v1

Bu belge `SIM_MODE=v1` simülatörünün EcoTwin ile MQTT üzerinden nasıl konuştuğunu ve hangi dosyaları okuyup yazdığını tanımlar. Kaynak SDD'dir (EcoTwin.SDD/1, Bölüm 4.1, 4.4, 5.1–5.3); SDD'den ayrılan yerler gerekçesiyle Bölüm 10'da listelenir. Senaryo dosyalarının biçimi (Bölüm 9) öneridir ve senaryo sahibiyle kesinleşir. Tek oda demosu (`ecotwin/demo/...`, [demo-v1](demo-v1.md)) bundan ayrıdır ve değişmez.

Durum: simülatör tarafı uygulandı. Backend tarafı `backend/app/twin/` altındadır (DataAcquisition, StepSynchronizer, ilk kontrol kuralı ve CommandDispatcher); bkz. [backend/README.md](../../backend/README.md#twin-runs-simulator-v1).

## 1. Kat ve kimlikler

| Oda (`room_id`) | Tür | Hacim | Kapasite | Cihazlar |
| --- | --- | --- | --- | --- |
| `head-office` | Bölüm başkanı odası | 75 m³ | 5 | `.ac`, `.purifier` |
| `office-1` … `office-N` | Öğretim üyesi ofisi (N = 1–20, varsayılan 6) | 45 m³ | 3 | `.ac`, `.purifier` |
| `classroom-1`, `classroom-2` | Derslik | 210 m³ | 40 | `.ac`, `.vent`, `.purifier` |

- Cihaz kimliği `<room_id>.<tür>`: `classroom-1.ac` (klima), `classroom-1.vent` (havalandırma ünitesi), `classroom-1.purifier` (hava temizleyici).
- Sensör kimliği: `<room_id>.th` (sıcaklık ve nem), `<room_id>.aq` (CO₂ ve PM2.5), `<room_id>.window` (pencere kontağı). Enerji sayacı cihaz başınadır ve cihaz mesajında (IF-02) raporlanır.
- Cihaz parametreleri SDD Tablo 12'deki gibidir: klima ısıl kapasitesi 2,5 / 3,5 / 7 kW, COP ≈ 3; havalandırma 1200 m³/h, ~300 W; temizleyici CADR 300 m³/h, 40 W.

## 2. Zaman ve adım

- Bir adım 60 simüle saniyedir. Koşunun başlangıcı `t0` senaryodan gelir (mock senaryo: `2026-11-09T00:00:00+03:00`, pazartesi).
- Adım `k`, `[t0 + 60k, t0 + 60(k+1))` aralığıdır. Bir hafta 10.080 adımdır (0 … 10.079).
- Telemetri, cihaz ve clock mesajlarında `simulated_at` adımın **sonudur**: `t0 + 60(k+1)`. Pencere ve kart olayları kendi anlarını taşır ve düştükleri adımın numarasını alır; tam adım sınırındaki olay yeni adıma aittir.
- Zamanlar saat dilimli ISO 8601'dir (`+03:00`; Türkiye'de yaz saati yoktur).
- Speed-up `s` (1–600) bir adımın en kısa duvar saati süresini belirler: `60 / s` saniye. Simülatör EcoTwin'i beklediği için adım daha uzun sürebilir (lockstep, Bölüm 6).

## 3. Ortak kurallar (SDD 5.3)

- Gövde UTF-8 JSON'dur; alan adları `snake_case`, birim adın parçasıdır (`temperature_c`, `co2_ppm`). Boş olabilen alan eksik değil `null`'dır; sabit değerler küçük harflidir.
- Her mesajda `schema_version` (1), `run_id` ve koşu içinde benzersiz `message_id` bulunur; katın her mesajı ayrıca `step` taşır.
- Simülatörün `message_id`'si koşu içinde sıralı bir sayaçtır (`m-0000001`, `m-0000002` …); aynı senaryo her koşuda aynı kimlikleri üretir. Durum mesajları `s-` önekli ayrı bir sayaç kullanır. EcoTwin kendi mesajları için istediği biçimi seçebilir (ör. `a-0001442`, `c-0001207`), yeter ki koşu içinde benzersiz olsun.
- MQTT 3.1.1, QoS 1, `retain=false`, clean session. Mesaj iki kez gelebilir: alıcı tekrar eden `(run_id, message_id)` çiftini yok sayar. Başka bir koşunun ya da geçmiş bir adımın mesajı reddedilir.
- Biçimi bozuk mesaj loglanır ve atılır; karşı tarafa hata mesajı gönderilmez.

## 4. Topic'ler (SDD Tablo 17)

| Topic | Yayınlayan → Dinleyen | IF | Ne zaman |
| --- | --- | --- | --- |
| `ecotwin/v1/{run_id}/telemetry/{room_id}` | Simülatör → EcoTwin | IF-01 | Her adım, oda başına bir |
| `ecotwin/v1/{run_id}/actuators/{room_id}` | Simülatör → EcoTwin | IF-02 | Her adım, oda başına bir |
| `ecotwin/v1/{run_id}/events/window/{room_id}` | Simülatör → EcoTwin | IF-03 | Değişiklikte ve 5 simüle saniyede bir |
| `ecotwin/v1/{run_id}/events/card` | Simülatör → EcoTwin | IF-03 | Kart okunduğu anda |
| `ecotwin/v1/{run_id}/clock` | Simülatör → EcoTwin | IF-04 | Her adım, en son |
| `ecotwin/v1/{run_id}/clock/ack` | EcoTwin → Simülatör | IF-04 | Her adım |
| `ecotwin/v1/{run_id}/commands/{room_id}/{actuator_id}` | EcoTwin → Simülatör | IF-05 | Karar verildiğinde |
| `ecotwin/v1/control` | EcoTwin → Simülatör | IF-06 | Koşu başlatma, durdurma, duraklatma, ileri sarma |
| `ecotwin/v1/status` | Simülatör → EcoTwin | IF-06 | Koşu durumu değişince |

`run_id`, `room_id` ve `actuator_id` topic parçası olduğu için `/`, `+`, `#` içeremez; `run_id` için `[A-Za-z0-9._-]`, en çok 64 karakter önerilir. Simülatör komutları `ecotwin/v1/{run_id}/commands/+/+` aboneliğiyle dinler.

## 5. Mesajlar

### IF-01 Telemetri

Bir odanın bir adımdaki bütün ölçümleri. Değerler SDD Tablo 11'deki sensörlerin ölçüm aralığına kırpılır ve çözünürlüğüne yuvarlanır: sıcaklık 0,1 °C, nem 0,1 %RH, CO₂ 1 ppm (tam sayı), PM2.5 0,1 µg/m³.

```json
{ "schema_version": 1, "run_id": "twin-w46-a", "message_id": "m-0068745",
  "room_id": "classroom-1", "step": 541, "simulated_at": "2026-11-09T09:02:00+03:00",
  "samples": [
    { "sensor_id": "classroom-1.th", "quantity": "temperature_c", "value": 21.4 },
    { "sensor_id": "classroom-1.th", "quantity": "relative_humidity_pct", "value": 41.8 },
    { "sensor_id": "classroom-1.aq", "quantity": "co2_ppm", "value": 812 },
    { "sensor_id": "classroom-1.aq", "quantity": "pm25_ugm3", "value": 7.3 } ] }
```

### IF-02 Cihazlar

Adım boyunca her cihazın durumu, enerjisi ve uygulanan son komut. Klimanın `setpoint_c` değeri beklemedeyken de (son ayar) raporlanır; ayarı olmayan cihazlarda `null`'dır. `energy_wh` adım boyunca harcanan enerjidir (sayacın bu adımdaki farkı, 1 Wh çözünürlük, tam sayı), toplam değildir ve adımın **başladığı** simüle güne sayılır. `last_command_id` ilk komuttan önce `null`'dır. `window_state` adımın sonundaki durumdur.

```json
{ "schema_version": 1, "run_id": "twin-w46-a", "message_id": "m-0068746",
  "room_id": "classroom-1", "step": 541, "simulated_at": "2026-11-09T09:02:00+03:00",
  "window_state": "closed",
  "actuators": [
    { "actuator_id": "classroom-1.ac", "operating_state": "on", "setpoint_c": 22.0,
      "energy_wh": 31, "last_command_id": "6f1c2d0e-8a41-4c2b-9d0e-3b7a5c9e1f20" },
    { "actuator_id": "classroom-1.vent", "operating_state": "standby", "setpoint_c": null,
      "energy_wh": 0, "last_command_id": null },
    { "actuator_id": "classroom-1.purifier", "operating_state": "standby", "setpoint_c": null,
      "energy_wh": 0, "last_command_id": null } ] }
```

### IF-03 Pencere ve kart olayları

Pencere durumu her odada her adımın 0., 5., …, 55. saniyesinde yayınlanır (adım başına 12 mesaj); böylece EcoTwin onu en çok 5 saniyelik veriyle tutar (UR-WN-01, SDD O2). İlk adımın 0. saniyesindeki mesajlar koşu başındaki durumdur. Durum bunların arasında değişirse değişiklik anında ayrıca yayınlanır; değişiklik bir 5 saniye anına denk gelirse tek mesaj gider.

```json
{ "schema_version": 1, "run_id": "twin-w46-a", "message_id": "m-0068640",
  "room_id": "classroom-1", "step": 541, "simulated_at": "2026-11-09T09:01:35+03:00",
  "window_state": "open" }
```

Kart okuması bina girişindedir; oda bilgisi taşımaz. Yalnızca rol (`student`, `professor`), takma ad ve zaman vardır (UR-CN-03).

```json
{ "schema_version": 1, "run_id": "twin-w46-a", "message_id": "m-0068610",
  "step": 540, "simulated_at": "2026-11-09T09:00:47+03:00",
  "role": "student", "pseudonym": "p-7f3a91" }
```

### IF-04 Clock ve ack

Clock bir adımın son mesajıdır. `data_messages`, o adımda yayınlanan veri mesajlarının sayısıdır: oda başına bir telemetri, bir cihaz ve 12 pencere mesajı, artı pencere değişiklikleri ve kart olayları. 9 odalı katta değişiklik ve kart yoksa 9 + 9 + 108 = 126'dır. MQTT sırayı yalnızca aynı topic içinde koruduğu için adımın tamamlanmasına varış sırası değil bu sayı karar verir.

```json
{ "schema_version": 1, "run_id": "twin-w46-a", "message_id": "m-0068763",
  "step": 541, "simulated_at": "2026-11-09T09:02:00+03:00",
  "speed_up": 600, "data_messages": 126 }
```

EcoTwin adımı işleyip komutlarını gönderdikten sonra kaç farklı komut gönderdiğini bildirir (yoksa 0):

```json
{ "schema_version": 1, "run_id": "twin-w46-a", "message_id": "a-0000541",
  "step": 541, "commands_sent": 1 }
```

### IF-05 Komut

Bir komut tek bir cihazı hedefler. Topic'teki `room_id` ve `actuator_id` gövdedekiyle aynı olmalıdır. `setpoint_c` yalnızca klimada kullanılır; değişmiyorsa `null`'dır. `source`: `twin`, `override` ya da `schedule`. `issued_at` simüle zamandır.

```json
{ "schema_version": 1, "run_id": "twin-w46-a", "message_id": "c-0001207",
  "command_id": "6f1c2d0e-8a41-4c2b-9d0e-3b7a5c9e1f20", "step": 541,
  "actuator_id": "classroom-1.ac", "operating_state": "on", "setpoint_c": 22.0,
  "source": "twin", "issued_at": "2026-11-09T09:02:00+03:00" }
```

Simülatör bir komutu şu durumlarda uygulamaz ve loglar: cihaz yoksa ya da topic gövdeyle uyuşmuyorsa, `step` beklenen adım değilse (geç kalan komut), alan değerleri geçersizse ya da `setpoint_c` cihazın kabul ettiği 16–30 °C aralığının dışındaysa. Uygulanmayan komut sonraki IF-02 mesajında `last_command_id` olarak görünmez; CommandDispatcher bunu onay gelmemesi olarak görür. Bir komutun içeriği `actuator_id`, `operating_state`, `setpoint_c` ve `source`'tur; `step`, `message_id` ve `issued_at` içerik değildir. Uygulanmamış bir komut sonraki bir adımda aynı `command_id` ile yeniden gönderilebilir (SDD 5.3) ve o zaman uygulanır. Zaten uygulanmış bir `command_id` aynı içerikle tekrar gelirse yok sayılır, farklı içerikle gelirse reddedilir. Uygulanmayan ya da reddedilen komutlar da `commands_sent` sayısına girer.

Simülatör güvenlik kurallarını uygulamaz: 18–26 °C ayar aralığı (UR-CT-08), 10 dakika kuralı (UR-CN-06) ve override önceliği EcoTwin'in işidir. Simülatör, gerçek bir cihaz gibi, aldığı geçerli komutu uygular.

### IF-06 Koşu kontrolü ve durum

Aynı anda tek koşu çalışır. `run_id`'yi EcoTwin seçer.

```json
{ "schema_version": 1, "request_id": "r-0003", "action": "start", "run_id": "twin-w46-a",
  "scenario_id": "mock-w46", "run_type": "twin", "speed_up": 600 }

{ "schema_version": 1, "request_id": "r-0004", "action": "stop", "run_id": "twin-w46-a" }

{ "schema_version": 1, "request_id": "r-0005", "action": "pause", "run_id": "twin-w46-a" }

{ "schema_version": 1, "request_id": "r-0006", "action": "resume", "run_id": "twin-w46-a" }

{ "schema_version": 1, "request_id": "r-0007", "action": "fast_forward", "run_id": "twin-w46-a", "until_step": 1440 }
```

Duraklatma (`pause`), sürdürme (`resume`) ve ileri sarma (`fast_forward`) yalnız çalışan ikiz koşusuna uygulanır; Bölüm 6 ne yaptıklarını anlatır. `until_step` en az 1 olan bir adım numarasıdır.

Durum mesajı (`ecotwin/v1/status`):

```json
{ "schema_version": 1, "run_id": "twin-w46-a", "message_id": "s-0000001",
  "request_id": "r-0003", "state": "running", "reason": null }
```

| `state` | Ne zaman | `reason` |
| --- | --- | --- |
| `running` | Başlatma kabul edildi; duraklatılmış koşu sürdü; ileri sarma kabul edildi | `null`, `resumed`, `fast_forward` |
| `paused` | Duraklatma kabul edildi | `null` |
| `finished` | Senaryo bitti ya da durduruldu | `null` ya da `stopped` |
| `rejected` | İstek kabul edilmedi | `run_active`, `duplicate_request`, `unknown_scenario`, `unknown_run`, `invalid_request` (ör. baseline koşusunu duraklatma) |
| `failed` | Koşu başlayamadı ya da yarıda kaldı | `scenario_error`, `internal_error` |

Bilinen bir `request_id` aynı içerikle tekrar gelirse önceki durum yeniden gönderilir ve hiçbir şey başlatılmaz; aynı `request_id` farklı içerikle gelirse `duplicate_request` ile reddedilir. Koşu sürerken gelen başlatma isteği `run_active` ile reddedilir. Koşunun sonunda gönderilen `finished` mesajı başlatma isteğinin `request_id`'sini taşır.

## 6. Lockstep (ikiz koşusu)

Koşunun başında bütün cihazlar beklemededir, klimaların ayarı 22 °C'dir. Her adım `k` için:

1. Simülatör adım `k`'yı hesaplar. Adım `k − 1`'in komutları adımın başında uygulanmıştır.
2. Adımın pencere ve kart mesajlarını, oda başına telemetri ve cihaz mesajını, en son clock mesajını yayınlar.
3. Clock'u yayınladıktan sonra ack'i bekler: T + 5 s duvar saati, T = 60 / hız bir adımın süresi (SDD 5.3: zaman aşımları hıza göre türetilir; pay `SIM_ACK_TIMEOUT_S`).
4. Ack gelirse `commands_sent` kadar farklı komutu bekler (T + 2 s, pay `SIM_COMMAND_TIMEOUT_S`). EcoTwin de clock'u T + 3 s, clock'tan sonra eksik veri mesajlarını T + 1 s bekler (`TWIN_CLOCK_MARGIN_S`, `TWIN_DATA_TIMEOUT_S`). Hepsi gelirse `issued_at`, sonra `message_id` sırasıyla uygular; aynı cihaza iki komut gelirse sonraki geçerlidir. Eksik komut varsa o adımın hiçbir komutunu uygulamaz (SDD 5.3). Bildirilenden fazla komut gelirse geçerli olanların hepsi uygulanır ve durum loglanır.
5. Adımın başından beri en az `60 / s` saniye geçmişse adım `k + 1`'e geçer.

**Duraklatma ve ileri sarma.** Duraklatılan koşu, adım `k`'nın komutları uygulandıktan sonra, adım `k + 1`'i hesaplamadan bekler; bu sırada hiçbir mesaj yayınlanmaz ve EcoTwin clock beklemez. Sürdürülünce adım `k + 1` ile devam eder. Duraklatma isteği geldiği an `paused` durumuyla yanıtlanır; etkisi o anki adımın sonundadır (adımın `60 / s` en kısa süresi beklenmez). İleri sarmada `until_step`'ten küçük adımlar hemen hesaplanır: mesaj yayınlanmaz, ack ve komut beklenmez, cihazları Manuel Davranış Modeli (Bölüm 7) çalıştırır ve Evaluation Log bu adımları da yazar. Atlama o anki adımın sonunda başlar. EcoTwin sonraki clock'u `until_step` adımıyla alır; cihazlar takvimin bıraktığı durumdadır ve son komut kimlikleri değişmez. Clock'taki `speed_up` değişmez.

Ack süresinde gelmezse simülatör EcoTwin'i bağlantısız sayar: cihazlar son komut edilen durumda kalır (UR-CN-07) ve koşu devam eder. Bağlantısızken her adımda ack'i yalnızca `60 / s` saniye bekler; böylece EcoTwin kapalıyken koşu adım başına 5 saniyeye yavaşlamaz. O adımın ack'i gelirse bağlantı yeniden kurulmuş sayılır. EcoTwin kendi tarafında Degraded durumundayken her adımı 0 komutla onaylar (SDD 3.4).

## 7. Baseline koşusu

- EcoTwin bağlı değildir. Simülatör yalnızca IF-06 durum mesajlarını yayınlar (`running`, `finished`). Telemetri, cihaz, olay ve clock mesajı yayınlamaz; ack ve komut beklemez.
- `speed_up` yok sayılır; koşu olabildiğince hızlı biter.
- Cihazlar Manuel Davranış Modeliyle çalışır: hafta içi 08:00'de bütün cihazlar açılır, 18:00'de beklemeye geçer; klimalar sabit 22 °C'de çalışır. Rastgelelik yoktur.
- Koşunun sonucu Evaluation Log'dur (Bölüm 8). Aynı senaryonun iki baseline koşusu, `run_id` satırı dışında aynı dosyayı üretir (UR-SM-09, TS-03).

## 8. Evaluation Log (IF-12)

Simülatör her koşuda `data/generated/evaluation-logs/{run_id}.csv` dosyasını yazar. Bu dosya gerçek değerleri (sensör hatası eklenmemiş) ve gerçek kişi sayısını taşır; EcoTwin koşu sırasında okumaz, ReportingEvaluation koşudan sonra içe aktarır.

```
# schema_version: 1
# run_id: base-w46
# scenario_id: mock-w46
# seed: 4319
# run_type: baseline
step,simulated_at,room_id,temperature_c,relative_humidity_pct,co2_ppm,pm25_ugm3,window_state,ground_truth_headcount,ac_state,ac_setpoint_c,ac_energy_wh,vent_state,vent_energy_wh,purifier_state,purifier_energy_wh
0,2026-11-09T00:01:00+03:00,head-office,18.512,44.31,421.4,9.87,closed,0,standby,22.0,0.000,,,standby,0.000
```

- Her satır bir odanın bir adımıdır (9 oda × 10.080 adım = 90.720 satır). `simulated_at` adımın sonudur.
- Oda değerleri, pencere durumu ve kişi sayısı adımın sonundaki değerdir. Enerji, adım boyunca harcanan gerçek enerjidir (Wh). Cihaz durumu ve ayarı adım boyunca sabittir (komutlar adım sınırında uygulanır).
- Odada olmayan cihazın sütunları boştur (ofislerde `vent_*`).
- Sayılar sabit ondalıkla yazılır (sıcaklık 3, nem 2, CO₂ 1, PM2.5 2, enerji 3 basamak); duvar saati ya da makineye bağlı bir değer yazılmaz.

## 9. Senaryo dosyaları (IF-07, öneri)

Simülatör senaryoyu `data/scenarios/{scenario_id}/` klasöründe, yoksa `data/fixtures/{scenario_id}/` klasöründe (mock senaryolar) arar. `#` ile başlayan satırlar yorumdur; mock dosyaların ilk satırı `# MOCK – gerçek veri değil` olur. Eksik ya da hatalı dosyada simülatör dosya ve satır numarasıyla anlaşılır bir hata verir; tahmin yürütüp devam etmez.

| Dosya | Okuyan | İçerik |
| --- | --- | --- |
| `config.yaml` | EcoTwin, simülatör | Başlangıç, süre, tohum, katılım oranı, ofis sayısı, oda kapasiteleri, ofis eşlemesi |
| `timetable.csv` | EcoTwin, simülatör | Ders programı |
| `weather.csv` | EcoTwin, simülatör | Dış hava |
| `occupancy.csv` | Yalnızca simülatör | Gelişler, gidişler, pencere olayları, kart okumaları |
| `faults.yaml` (isteğe bağlı) | Yalnızca simülatör | Arızalar |

`occupancy.csv` ve `faults.yaml` gerçek kişi sayısını ve arızaları ele verdiği için EcoTwin bunları okumaz.

**`config.yaml`**

```yaml
# MOCK – gerçek veri değil
scenario_id: mock-w46
start: "2026-11-09T00:00:00+03:00"
days: 7
seed: 4319
attendance_rate: 0.8
faculty_offices: 6
room_capacity: {head-office: 5, office-1: 3, office-2: 3, office-3: 3, office-4: 3, office-5: 3, office-6: 3, classroom-1: 40, classroom-2: 40}
office_assignment:            # takma ad → öğretim üyesi ofisi
  p-3f9a1c: office-1
  p-b21e07: office-2
```

**`timetable.csv`** — `classroom, class_start, class_end, enrolment` (SDD Tablo 18). Fazladan sütunlar (ör. ders kodu) yok sayılır.

```
classroom,class_start,class_end,enrolment
classroom-1,2026-11-09T09:30:00+03:00,2026-11-09T11:20:00+03:00,38
```

**`weather.csv`** — `time, outdoor_temperature_c, relative_humidity_pct`, isteğe bağlı `outdoor_pm25_ugm3`. Satırlar artan zamanlıdır, en çok bir saat aralıklıdır ve koşunun tamamını kapsar. Simülatör her adım için doğrusal ara değer alır (UR-SM-20). Dış PM2.5 sütunu yoksa simülatörün varsayılan günlük profili kullanılır.

**`occupancy.csv`** — `time, room_id, event, role, pseudonym, count`. Satırlar zamana göre azalmayan sıradadır.

| `event` | Dolu alanlar |
| --- | --- |
| `arrive`, `leave` | `room_id`, `count` (≥ 1); kişi sayısı hiçbir zaman negatife düşemez |
| `window_open`, `window_close` | `room_id` |
| `card_read` | `role` (`student`, `professor`), `pseudonym`; oda yok (bina girişi) |

```
time,room_id,event,role,pseudonym,count
2026-11-09T08:52:10+03:00,,card_read,professor,p-3f9a1c,
2026-11-09T08:55:00+03:00,office-1,arrive,,,1
2026-11-09T12:10:00+03:00,office-1,window_open,,,
```

**`faults.yaml`** (Could Have, UR-SM-21) — her arıza için `type` (`stuck_sensor`, `ac_failure`, `message_loss`, `filter_clogging`, `fan_bearing_wear`, `refrigerant_loss`), `target` (sensör, cihaz ya da oda kimliği; `message_loss` için boş), `start`, `end`.

Uygulanan türler (bu dal): `sensor_spike` (sensör, süre boyunca imkânsız değerler gönderir: −40 °C, %0 RH, 0 ppm CO₂, 1000 µg/m³ PM2.5) ve `sensor_dropout` (sensör hiçbir şey göndermez; örnekleri IF-01'de yoktur) ve URD'nin arıza listesindeki `stuck_sensor` (sensörün bütün ölçümleri arızanın ilk adımındaki okumada donar; çakışmada dropout > stuck_sensor > spike). `target` bir sensör kimliğidir (`office-3.aq`). Dosya `faults:` altında bir listedir:

```yaml
faults:
- type: sensor_spike
  target: office-6.aq
  start: '2026-11-09T00:33:56+03:00'
  end: '2026-11-09T00:36:56+03:00'
```

Mock senaryoda arızalar her sensör ve tür için bir Poisson sürecinden gelir (arızalar arası süre üsteldir): ortalama 6 saatte bir 1–3 dk süren spike, haftada yaklaşık bir 10 dk–3 sa süren dropout, iki haftada yaklaşık bir 45 dk–4 sa süren takılı sensör. Diğer türler henüz uygulanmadı; yükleyici onları reddeder.

## 10. SDD'den farklar ve yorumlar

1. **Takma adlar senaryoda sabittir.** SDD 5.3 takma adların her koşuda simülatörce yeniden üretildiğini söyler. Ama ofis eşlemesini EcoTwin koşudan önce `config.yaml`'dan (IF-07) okur; takma adlar koşu başında değişirse eşleme ona ulaşamaz. Bu yüzden `occupancy.csv` ve `config.yaml` aynı takma adları taşır ve bunlar aynı senaryonun her koşusunda aynıdır. Takma adlar kart numarasından türetilmez ve isim içermez (UR-CN-03).
2. **`data_messages` sayısı.** SDD'deki örnek clock mesajında `data_messages: 18` yazar; bu sayı O2'deki 5 saniyelik pencere tekrarını içermez. Burada kural metni esas alınır: 9 odada adım başına en az 126 mesaj.
3. **Adım numaraları.** SDD örneklerindeki adım numaraları açıklayıcıdır. Burada adım 0 senaryonun başlangıcıdır.
4. **Evaluation Log.** SDD Tablo 18'deki alanlara ek olarak cihaz durumu ve klima ayarı yazılır; koşu bilgisi (`run_id`, `scenario_id`, `seed`, `run_type`) `#` ile başlayan satırlardadır.
5. **Baseline koşusunda yayın.** SDD baseline'da yalnızca EcoTwin'in bağlı olmadığını ve simülatörün beklemediğini söyler. Burada simülatör yalnızca durum mesajı yayınlar (Bölüm 7).
6. **Bağlantısız durumda bekleme.** SDD 4.4 ack gelmezse simülatörün devam ettiğini söyler; sonraki adımlarda ne kadar bekleneceğini belirtmez. Bölüm 6'daki kural bu boşluğu doldurur.
7. **Cihaz kimlikleri.** SDD `.ac` ve `.vent` örneklerini verir; temizleyici için `.purifier` seçildi.
8. **Ayar aralığı.** EcoTwin ayarı 18–26 °C'de tutar (UR-CT-08). Simülatör cihazın kendi aralığını (16–30 °C) uygular; böylece EcoTwin'in sınırı aşan bir komutu Evaluation Log'da görülebilir.
9. **Duraklatma ve ileri sarma.** SDD'de yoktur; gösterim için eklendi (Bölüm 5 IF-06, Bölüm 6). Duraklatma lockstep'i bozmaz, adım sınırında bekler. İleri sarma seçilen süreyi anında atlar; o sürede EcoTwin devre dışıdır ve cihazları sabit mesai takvimi çalıştırır (kullanıcı kararı, 13 Kasım 2026). İkiz–referans karşılaştırması bu dakikaları iki koşudan da çıkarır; EcoTwin hangi adımları gördüğünü kendi kayıtlarından bilir (dashboard-api sözleşmesi, Karşılaştırma).
