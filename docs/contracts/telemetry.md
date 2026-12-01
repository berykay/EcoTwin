# Telemetri sözleşmesi (eski taslak)

Bu dosya ilk iskeletteki tartışma taslağıydı. Telemetri artık [simulator-v1.md](simulator-v1.md) ile tanımlı ve uygulanıyor:

- Mesaj biçimi, alanlar ve birimler: Bölüm 5, "IF-01 Telemetri".
- Topic'ler ve QoS: Bölüm 4.
- Tekrar eden mesajlar (`run_id`, `message_id`), sıra ve makul aralık dışı değerler (`valid = false`): Bölüm 3.
- Backend tarafı: `backend/app/twin/messages.py` (doğrulama), `ingest.py` (alma), `telemetry` tablosu.

`received_at`'i backend atar; simülatörden gelen değere güvenilmez. Gerçek kişi sayısı telemetride yoktur, yalnız Evaluation Log'dadır (Bölüm 8).

Tek odalı eski demonun dar telemetri biçimi: [demo-v1.md](demo-v1.md).
