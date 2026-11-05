import { useState } from 'react'
import { PlannedPage } from '../components/PlannedPage'
import { SensorChart } from '../components/SensorChart'
import { FLOOR } from '../config/floor'
import { useRoomHistory } from '../hooks/useRoomHistory'
import { roomName } from '../lib/rooms'

export function HistoryPage() {
  const [roomId, setRoomId] = useState(FLOOR.rooms[0].id)
  const readings = useRoomHistory(roomId)

  return (
    <PlannedPage
      title="Konfor ve hava kalitesi geçmişi"
      description="Oda, ölçüm ve zaman aralığı seçilerek geçmiş çizilir; limit dışı dönemler işaretlenir."
      useCase="II"
      requirements={[
        { id: 'UR-UX-04', text: 'Seçilen oda, büyüklük ve zaman aralığı için geçmiş; konfor bandı ve hava kalitesi limitleri dışındaki dönemler işaretli.' },
        { id: 'UR-DA-08', text: 'Her telemetri örneği sensörüyle birlikte kaydedilir.' },
      ]}
      needs={[
        'Zaman aralığı seçimi (şimdilik son 60 simülasyon dakikası)',
        'Odanın doluluk dönemleri (limit dışı yalnız dolu dakikalarda sayılır)',
      ]}
      available={(
        <section className="history" aria-label="Sensör okumaları geçmişi">
          <label className="history-room-select">
            Oda
            <select value={roomId} onChange={(event) => setRoomId(event.target.value)}>
              {FLOOR.rooms.map((room) => <option key={room.id} value={room.id}>{roomName(room)}</option>)}
            </select>
          </label>
          <p className="muted">Son 60 simülasyon dakikasının sensör okumaları (gürültülü). Şeritler klimanın ve pencerenin açık olduğu dakikaları gösterir.</p>
          <SensorChart readings={readings} />
        </section>
      )}
    />
  )
}
