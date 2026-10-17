# Komut ve zaman alanları — taslak

Komut mesajı biçimi veya simülasyon saatinin davranışı henüz uygulanmadı. Ekiplerin değerlendirmesi için olası ortak bağlam alanları `schema_version`, `scenario_id`, `run_id` ve `room_id`'dir. Simülatör kaynaklı olaylarda `simulated_at` saat dilimi içermeli; backend'in aldığı zamanı temsil eden `received_at` backend tarafından atanmalıdır.

Henüz kararlaştırılması gerekenler: komut kimliği ve hedef cihaz, durum/sonuç mesajı, tekrar ve sıralama, MQTT topic/QoS, simülasyon zamanı ile duvar saati arasındaki hız/ilerleme ilişkisi ve eski mesajların ele alınması. Bu dosya bir API ya da MQTT sözleşmesi tanımlamaz; örnek payload veya çalışan doğrulama yoktur.
