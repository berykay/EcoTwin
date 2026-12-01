# Demo rehberi

Ekrandaki bütün değerler simülatörden gelir (MOCK senaryo); gerçek bir bina ölçümü değildir.

## Başlatma

Docker Desktop çalışırken proje kökünde `start.cmd` açın veya:

```sh
docker compose up --build -d --wait
```

Arayüz: http://localhost:5173 . Ücretli servis veya ek indirme gerekmez; eğitilmiş doluluk modeli depoyla gelir. Önceki kurulumdan kalan PostgreSQL volume'ü korunur, backend açılışta migration'ları uygular.

## Tam kat demosu (önerilen akış)

1. Sağ üstten **Operatör** olarak girin (şifre `123`).
2. **Ayarlar**: kontrol modunu seçin (Manuel, Kural tabanlı, Öngörülü) ve kaydedin.
3. **Demo / Değerlendirme**: senaryo `mock-w46`, koşu türü **Referans koşusu** → Başlat. Sabit mesai takvimiyle çalışır, birkaç saniyede biter.
4. Aynı sayfada **İkiz koşusu**, hız 600× → Başlat. Simüle saat, hafta çizelgesi, gerçek hız ve kalan süre görünür; bir hafta 600× hızda yaklaşık 18–20 dakika sürer. Koşu sürerken duraklatabilir, sürdürebilir ve ileri sarabilirsiniz (duraklatılmışken ileri sarma kapalıdır; atlanan dakikalar karşılaştırmaya girmez).
5. **Canlı kat** ve **Oda** sayfaları: ölçümler, doluluk tahmini, cihazlar, ikizin kararları ve gerekçeleri, alarmlar. Oda kullanıcısı olarak girip (ör. `office-3`, şifre `oda 3`) kendi odasının cihazına süreli müdahale yapılabilir; başka odada müdahale formu görünmez.
6. **Geçmiş**, **Enerji**, **Alarmlar**: koşunun zaman serileri, günlük kWh ve alarm kaydı.
7. İkiz koşusu bitince **Raporlar**: ikiz ve referans koşusunu seçin; enerji, tasarruf ve oda bazında konfor ve hava kalitesi uyumu yan yana gelir.

Komut ancak simülatör onaylayınca "uygulandı" olarak gösterilir. Veri eskirse veya backend'e ulaşılamazsa değerler canlı gibi sunulmaz. Aynı akış API ile de yapılabilir: [backend/README.md](../backend/README.md) "Twin runs".

## Eski tek odalı demo

İlk iskeletin tek odalı demosu (`demo-simulator` servisi, [demo-v1 sözleşmesi](contracts/demo-v1.md)) hâlâ çalışır, ama arayüzde sayfası yoktur; `GET /api/demo/room` ve `POST /api/demo/ventilation` (Operatör oturumu ister) ile kullanılır. Model tek hacimli basit bir CO₂/ısı dengesidir: havalandırma açıkken CO₂ yaklaşık 730 ppm'e, kapalıyken yaklaşık 4160 ppm'e yaklaşır (parametreler [simulator/README.md](../simulator/README.md)).

Otomatik bağlantı kontrolü, sistem çalışırken proje kökünde:

```sh
py -3 scripts/verify_demo.py
```

Yalnız standart Python kütüphanesi kullanır. Operatör olarak giriş yapar, havalandırmayı önce kapatır, sonra açar; komut kimliğinin geri dönüşünü, kapalıyken CO₂ artışını, açıkken düşüşünü, geçmişin sırasını ve tekrar içermediğini kontrol eder, sonunda önceki havalandırma durumuna döner. `--base-url http://127.0.0.1:8000` ile doğrudan backend de kullanılabilir.
