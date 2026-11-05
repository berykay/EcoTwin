import { useTwin } from '../app/contexts'
import { roomHref } from '../app/router'
import { FloorPlan } from '../components/FloorPlan'
import { FLOOR } from '../config/floor'
import { useFloor } from '../hooks/useFloor'
import type { FeedState } from '../hooks/useDemoTwin'
import { formatNumber } from '../lib/format'
import { roomName } from '../lib/rooms'
import type { DeviceState } from '../types/floor'

/** UR-UX-07 and use case I: every room on the floor plan with a status summary. */
const FEED_LABELS: Record<FeedState, string> = {
  live: 'Canlı', stale: 'Veri eski', offline: 'Bağlantı yok', empty: 'Ölçüm bekleniyor', loading: 'Bağlanıyor',
}

function value(number: number | null, unit: string, digits = 0) {
  return number === null ? '—' : `${formatNumber(number, digits)} ${unit}`
}

function device(state: DeviceState | null) {
  if (state === null) return '—'
  return state === 'on' ? 'Açık' : 'Beklemede'
}

export function FloorPage() {
  const { latest, feed } = useTwin()
  const floor = useFloor()
  const demoLive = feed === 'live' && latest !== null

  return (
    <div className="page">
      <h1 className="page-title">Kat planı</h1>
      <section className="card floor-card" aria-label="Bilgisayar Mühendisliği katı">
        <FloorPlan latest={latest} feed={feed} readings={floor.rooms} />
      </section>

      <section className="card" aria-labelledby="rooms-title">
        <h2 id="rooms-title" className="panel-title">Odalar</h2>
        {floor.runId && <p className="muted">Simülatör koşusu: {floor.runId} · sensör okumaları</p>}
        <div className="table-wrap">
          <table className="rooms-table">
            <thead>
              <tr>
                <th scope="col">Oda</th>
                <th scope="col">Durum</th>
                <th scope="col">Sıcaklık</th>
                <th scope="col">Nem</th>
                <th scope="col">CO₂</th>
                <th scope="col">PM2.5</th>
                <th scope="col">Klima</th>
                <th scope="col">Pencere</th>
              </tr>
            </thead>
            <tbody>
              {FLOOR.rooms.map((room) => {
                const reading = floor.rooms[room.id]
                if (reading) {
                  const dot = reading.stale ? 'feed-stale' : 'feed-live'
                  return (
                    <tr key={room.id}>
                      <th scope="row"><a href={roomHref(room.id)}>{roomName(room)}</a></th>
                      <td><span className={`status-dot ${dot}`} aria-hidden="true" />{reading.stale ? 'Veri eski' : 'Canlı'}</td>
                      <td>{value(reading.temperature_c, '°C', 1)}</td>
                      <td>{value(reading.relative_humidity_pct, '%', 1)}</td>
                      <td>{value(reading.co2_ppm, 'ppm')}</td>
                      <td>{value(reading.pm25_ugm3, 'µg/m³', 1)}</td>
                      <td>{device(reading.ac_state)}</td>
                      <td>{reading.window_state === null ? '—' : reading.window_state === 'open' ? 'Açık' : 'Kapalı'}</td>
                    </tr>
                  )
                }
                // No full-floor simulator data: the single-room demo still feeds Classroom 1.
                const data = room.demoRoomId ? latest : null
                const status = !room.demoRoomId ? 'Bağlı değil' : demoLive ? 'Canlı' : FEED_LABELS[feed]
                return (
                  <tr key={room.id} className={room.demoRoomId ? '' : 'pending'}>
                    <th scope="row"><a href={roomHref(room.id)}>{roomName(room)}</a></th>
                    <td><span className={`status-dot ${room.demoRoomId ? `feed-${feed}` : 'off'}`} aria-hidden="true" />{status}</td>
                    <td>{data ? value(data.temperature_c, '°C', 1) : '—'}</td>
                    <td>—</td>
                    <td>{data ? value(data.co2_ppm, 'ppm') : '—'}</td>
                    <td>—</td>
                    <td>—</td>
                    <td>—</td>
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
