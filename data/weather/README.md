# Hava girdileri

mock-w46 senaryosu kendi sentetik `weather.csv`'sini kullanır (`data/fixtures/mock-w46/`). Gerçek hava verisi eklenirse burada tutulur ve her kayıt için kaynak/URL, indirme tarihi, lisans, konum, zaman aralığı, zaman dilimi ve birimler belgelenir. Senaryoya bağlanacak dosya `time, outdoor_temperature_c, relative_humidity_pct[, outdoor_pm25_ugm3]` biçiminde, en çok bir saat aralıklı olmalıdır (simulator-v1 Bölüm 9).
