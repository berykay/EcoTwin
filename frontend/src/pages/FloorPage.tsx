import { useTwin } from '../app/contexts'
import { roomHref } from '../app/router'
import { FloorPlan } from '../components/FloorPlan'
import { FLOOR } from '../config/floor'
import type { FeedState } from '../hooks/useDemoTwin'
import { formatNumber } from '../lib/format'
import { roomName } from '../lib/rooms'

/** UR-UX-07 and use case I: every room on the floor plan with a status summary. */
const FEED_LABELS: Record<FeedState, string> = {
  live: 'Canlı', stale: 'Veri eski', offline: 'Bağlantı yok', empty: 'Ölçüm bekleniyor', loading: 'Bağlanıyor',
}

export function FloorPage() {
  const { latest, feed } = useTwin()
  const live = feed === 'live' && latest !== null

  return (
    <div className="page">
      <h1 className="page-title">Kat planı</h1>
      <section className="card floor-card" aria-label="Bilgisayar Mühendisliği katı">
        <FloorPlan latest={latest} feed={feed} />
      </section>

      <section className="card" aria-labelledby="rooms-title">
        <h2 id="rooms-title" className="panel-title">Odalar</h2>
        <div className="table-wrap">
          <table className="rooms-table">
            <thead>
              <tr>
                <th scope="col">Oda</th>
                <th scope="col">Durum</th>
                <th scope="col">CO₂</th>
                <th scope="col">Sıcaklık</th>
                <th scope="col">Havalandırma</th>
                <th scope="col">Doluluk</th>
              </tr>
            </thead>
            <tbody>
              {FLOOR.rooms.map((room) => {
                const data = room.demoRoomId ? latest : null
                const status = !room.demoRoomId ? 'Bağlı değil' : live ? 'Canlı' : FEED_LABELS[feed]
                return (
                  <tr key={room.id} className={room.demoRoomId ? '' : 'pending'}>
                    <th scope="row"><a href={roomHref(room.id)}>{roomName(room)}</a></th>
                    <td><span className={`status-dot ${room.demoRoomId ? `feed-${feed}` : 'off'}`} aria-hidden="true" />{status}</td>
                    <td>{data ? `${formatNumber(data.co2_ppm)} ppm` : '—'}</td>
                    <td>{data ? `${formatNumber(data.temperature_c, 1)} °C` : '—'}</td>
                    <td>{data && live ? (data.ventilation_on ? 'Açık' : 'Kapalı') : '—'}</td>
                    <td>{room.demoRoomId ? 'tahmin yok' : '—'}</td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  )
}
