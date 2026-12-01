# Komut ve zaman alanları (eski taslak)

Bu dosya ilk iskeletteki tartışma taslağıydı. Komutlar ve simülasyon saati artık [simulator-v1.md](simulator-v1.md) ile tanımlı ve uygulanıyor:

- Simüle zaman, adım ve hız (Speed-up): Bölüm 2.
- Komut mesajı (`command_id`, hedef cihaz, durum ve ayar değeri): Bölüm 5, "IF-05 Komut"; cihaz onayı "IF-02 Cihazlar"daki `last_command_id` ile gelir.
- Clock ve ack, adım adım ilerleme (lockstep): Bölüm 5 "IF-04" ve Bölüm 6.
- Koşu başlatma, durdurma, duraklatma ve ileri sarma: Bölüm 5, "IF-06".

Backend tarafı: `backend/app/twin/control.py` (karar), `service.py` (CommandDispatcher ve lockstep), `commands` tablosu. Komutların gerekçeleri ve URD yorumları: [control-interpretations.md](control-interpretations.md).
