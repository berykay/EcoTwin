# Veri klasörü

Bu klasör gelecekteki statik girdiler ve örnek senaryolar içindir. Şimdilik gerçek veri seti içermez.

- `fixtures/`: statik mock girdiler; örneğin ders programı, oda ve cihaz tanımları.
- `scenarios/`: tekrarlanabilir senaryo tanımları ve baseline/twin eşleştirmesi.
- `weather/`: kaynağı, lisansı, zaman aralığı, konum kapsamı ve birimleri belgelenmiş hava girdileri.

Simülatörün üreteceği zaman damgalı telemetri bu kaynak dosyalarla aynı şey değildir. Çalışma verisi ileride uygulama tarafından üretilecek; PostgreSQL kalıcılığı yerel `postgres_data` Docker volume'ündedir. Bu klasöre sır veya kişisel veri koymayın. Gerçek veri kümeleri ve dosya biçimleri henüz belirlenmedi.
