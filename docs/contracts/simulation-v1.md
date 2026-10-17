# Simülasyon ("ne olur") sözleşmesi v1

Bu API, dijital ikizin **kendi modeliyle** kısa süreli tahmin üretir. Canlı simülasyonu, veritabanını ve MQTT'yi değiştirmez. Mevcut demo telemetri/komut sözleşmesine dokunmaz; yalnız yeni uç noktalar ekler.

## Neden simülatör değil, backend?

Bu projede simülatör "gerçek kat"ın yerine geçer. Dijital ikiz gerçeğin iç modelini bilemez; kendi modeliyle tahmin yapar. Bu yüzden tahmin `backend/app/services/twin_model.py` içinde çalışır. Başlangıçta simülatördeki denklemlerin ayrı bir kopyasıdır ve kendi parametrelerini tutar; ileride ölçümlere göre ayarlanarak simülatörden ayrışabilir. Sonuçlar her zaman "model tahmini, ölçüm değil" olarak gösterilmelidir.

## Model

Tek hacimli, tam karışımlı oda. Girdiler bir dakika boyunca sabit kabul edilir ve her dakika kesin üstel çözümle ilerlenir:

```
CO2   V · dC/dt   = Q · (C_out − C) + G · 10⁶
Isı   Cth · dT/dt = H · (T_out − T) + P
```

- `Q`: sızıntı + havalandırma (açıksa) + pencere (açıksa) dış hava debisi.
- `G`: kişi sayısı × kişi başı CO₂ üretimi.
- `H`: kabuk iletkenliği + sızıntı havası + ısı geri kazanımından sonraki fan havası + pencere havası (geri kazanımsız).
- `P`: ısıtma + kişi başı duyulur ısı.

Varsayılan parametreler `GET /api/simulation/defaults` yanıtında döner. Model kalibre değildir.

## `GET /api/simulation/defaults`

```json
{
  "model": "twin-single-zone-v1",
  "rooms": ["classroom-1"],
  "inputs": {
    "people": 24,
    "ventilation_on": false,
    "window_open": false,
    "outdoor_temperature_c": 12.0,
    "heating_w": 2460.0
  },
  "bounds": {
    "minutes": [5, 240],
    "people": [0, 40],
    "outdoor_temperature_c": [-20, 45],
    "heating_w": [0, 10000],
    "start_co2_ppm": [350, 5000],
    "start_temperature_c": [-20, 60]
  },
  "parameters": {
    "volume_m3": 240.0,
    "outdoor_co2_ppm": 420.0,
    "infiltration_ach": 0.5,
    "fan_ach": 5.5,
    "fan_heat_recovery": 0.7,
    "window_ach": 3.0,
    "co2_per_person_l_s": 0.0052,
    "sensible_heat_per_person_w": 75.0,
    "envelope_ua_w_k": 300.0,
    "thermal_capacity_j_k": 2000000.0
  },
  "limits": { "co2_compliance_ppm": 1000, "co2_alert_ppm": 1200, "comfort_min_c": 20, "comfort_max_c": 24 }
}
```

## `POST /api/simulation/forecast`

İstek:

```json
{
  "room_id": "classroom-1",
  "minutes": 60,
  "start": { "co2_ppm": 1100.0, "temperature_c": 22.0 },
  "baseline": {
    "people": 24, "ventilation_on": false, "window_open": false,
    "outdoor_temperature_c": 12.0, "heating_w": 2460.0
  },
  "changes": [
    { "from_minute": 0, "to_minute": 30, "window_open": true },
    { "from_minute": 10, "to_minute": 60, "people": 12 }
  ]
}
```

- `baseline`: "hiçbir şey değiştirmezsem" senaryosunun sabit girdileri. Beş alan da zorunludur.
- `changes`: varyant senaryo. Varyant, baseline'dan başlar; her değişiklik `[from_minute, to_minute)` aralığında verdiği alanları değiştirir. `0 ≤ from_minute < to_minute ≤ minutes` olmalı ve en az bir girdi alanı verilmelidir. Çakışmada listede sonra gelen kazanır. Liste boşsa varyant baseline ile aynıdır. En fazla 20 değişiklik verilebilir.
- Bilinmeyen alan, aralık dışı değer veya bilinmeyen oda: **HTTP 422**. Şimdilik yalnız `classroom-1` desteklenir.

Yanıt (HTTP 200):

```json
{
  "model": "twin-single-zone-v1",
  "room_id": "classroom-1",
  "minutes": 60,
  "baseline": {
    "points": [ { "minute": 0, "co2_ppm": 1100.0, "temperature_c": 22.0 } ],
    "summary": {
      "max_co2_ppm": 2510.3,
      "end_co2_ppm": 2510.3,
      "minutes_above_co2_compliance": 60,
      "minutes_above_co2_alert": 58,
      "min_temperature_c": 22.0,
      "max_temperature_c": 23.2,
      "end_temperature_c": 23.2,
      "minutes_outside_comfort": 0
    }
  },
  "variant": { "points": [], "summary": {} }
}
```

- `points`: `minute = 0 … minutes` arası `minutes + 1` nokta. 0. dakika başlangıç değeridir. CO₂ 1 ondalık, sıcaklık 2 ondalık yuvarlanır.
- Özet sayaçları 1…`minutes` dakikalarını sayar:
  - CO₂ sayaçları sınırın kesin üstünü sayar (`> 1000`, `> 1200`).
  - Konfor dışı: sıcaklık `< 20` veya `> 24`.
- Örnekteki sayılar biçimi göstermek içindir; gerçek model çıktısı değildir.
- Aynı istek her zaman aynı yanıtı verir.
