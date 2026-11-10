import { useFloorData } from '../app/contexts'
import { pageHref } from '../app/router'
import { NotConnectedGrid, type PendingItem } from '../components/NotConnectedGrid'
import { SensorChart } from '../components/SensorChart'
import { findRoom, type FloorRoom } from '../config/floor'
import { useRoomHistory } from '../hooks/useRoomHistory'
import { formatDateTime, formatNumber } from '../lib/format'
import { roomName } from '../lib/rooms'
import type { DeviceState, FloorRoomReading } from '../types/floor'

const KIND_LABELS: Record<FloorRoom['kind'], string> = { head: 'Yönetim', office: 'Öğretim üyesi odası', classroom: 'Derslik' }

// URD items the full-floor simulator does not provide yet.
const PENDING: PendingItem[] = [
  { label: 'Doluluk (tahmini kişi)', urd: 'UR-OC-01' },
  { label: 'Öneri ve gerekçe', urd: 'UR-RC-02' },
  { label: 'Kullanıcı müdahalesi', urd: 'UR-RC-03' },
]

export function RoomPage({ roomId }: { roomId: string }) {
  const room = findRoom(roomId)
  const floor = useFloorData()

  if (!room) {
    return (
      <div className="page">
        <BackLink />
        <h1 className="page-title">Sayfa bulunamadı</h1>
        <p className="card muted">Bu kimlikte bir oda yapılandırılmamış.</p>
      </div>
    )
  }

  const reading = floor.rooms[room.id]
  return (
    <div className="page">
      <BackLink />
      <h1 className="page-title">{roomName(room)} <span className="page-kind">{KIND_LABELS[room.kind]}</span></h1>
      {reading
        ? <ConnectedRoom room={room} reading={reading} runId={floor.runId} />
        : (
          <section className="card pending-room">
            <h2 className="panel-title">Bu odadan okuma yok</h2>
            <p className="muted">Tam kat simülatörü çalışmıyor ya da bu odanın ilk okuması henüz gelmedi.</p>
          </section>
        )}
    </div>
  )
}

function ConnectedRoom({ room, reading, runId }: { room: FloorRoom; reading: FloorRoomReading; runId: string | null }) {
  const history = useRoomHistory(room.id)

  return (
    <>
      <section className={`card readings ${reading.stale ? 'dim' : ''}`} aria-labelledby="readings-title">
        <h2 id="readings-title" className="panel-title">
          Sensör okumaları {reading.stale && <span className="muted-tag">son bilinen</span>}
        </h2>
        <dl className="room-readings">
          <div><dt>Sıcaklık</dt><dd>{show(reading.temperature_c, '°C', 1)}</dd></div>
          <div><dt>Bağıl nem</dt><dd>{show(reading.relative_humidity_pct, '%', 1)}</dd></div>
          <div><dt>CO₂</dt><dd>{show(reading.co2_ppm, 'ppm')}</dd></div>
          <div><dt>PM2.5</dt><dd>{show(reading.pm25_ugm3, 'µg/m³', 1)}</dd></div>
          <div><dt>Klima</dt><dd>{device(reading.ac_state)}{reading.ac_state === 'on' && reading.ac_setpoint_c !== null && ` · ${formatNumber(reading.ac_setpoint_c, 1)} °C`}</dd></div>
          {room.kind === 'classroom' && <div><dt>Havalandırma</dt><dd>{device(reading.vent_state)}</dd></div>}
          <div><dt>Hava temizleyici</dt><dd>{device(reading.purifier_state)}</dd></div>
          <div><dt>Pencere</dt><dd>{reading.window_state === null ? '—' : reading.window_state === 'open' ? 'Açık' : 'Kapalı'}</dd></div>
        </dl>
      </section>

      <section className="history" aria-labelledby="history-title">
        <h2 id="history-title" className="panel-title">Son 60 simülasyon dakikası</h2>
        <SensorChart readings={history} />
      </section>

      <section className="card" aria-labelledby="pending-title">
        <h2 id="pending-title" className="panel-title">URD'de olup henüz bağlı olmayanlar</h2>
        <NotConnectedGrid items={PENDING} />
      </section>

      <details className="card details">
        <summary>Bağlantı ayrıntıları</summary>
        <dl>
          <div><dt>Oda</dt><dd>{room.id}</dd></div>
          <div><dt>Koşu (run)</dt><dd className="mono">{runId ?? '—'}</dd></div>
          <div><dt>Adım</dt><dd>{reading.step}</dd></div>
          <div><dt>Simülasyon zamanı</dt><dd>{formatDateTime(reading.simulated_at)}</dd></div>
        </dl>
        <p className="muted">Değerler sensör okumalarıdır: simülatörün fiziksel modeli gerçek değeri hesaplar, sensör katmanı her odaya kendi gürültüsünü ekler. Ekran 2 sn'de bir yenilenir.</p>
      </details>
    </>
  )
}

function show(value: number | null, unit: string, digits = 0) {
  return value === null ? '—' : `${formatNumber(value, digits)} ${unit}`
}

function device(state: DeviceState | null) {
  if (state === null) return '—'
  return state === 'on' ? 'Açık' : 'Beklemede'
}

function BackLink() {
  return <a className="back-link" href={pageHref('floor')}>← Kat planı</a>
}
