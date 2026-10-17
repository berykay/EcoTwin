import { can, useRole, useTwin } from '../app/contexts'
import { pageHref } from '../app/router'
import { HistoryChart } from '../components/HistoryChart'
import { NotConnectedGrid, type PendingItem } from '../components/NotConnectedGrid'
import { ReadingsPanel } from '../components/ReadingsPanel'
import { RoomPlan } from '../components/RoomPlan'
import { VentilationControl } from '../components/VentilationControl'
import { findRoom, type FloorRoom } from '../config/floor'
import { formatDateTime } from '../lib/format'
import { runSamples } from '../lib/readings'
import { roomName } from '../lib/rooms'

const KIND_LABELS: Record<FloorRoom['kind'], string> = { head: 'Yönetim', office: 'Öğretim üyesi odası', classroom: 'Derslik' }

// URD quantities and devices that no data source provides yet (UR-UX-01..03).
const PENDING_FOR_LIVE_ROOM: PendingItem[] = [
  { label: 'Bağıl nem', urd: 'UR-SM-15' },
  { label: 'PM2.5', urd: 'UR-SM-17' },
  { label: 'Masa düzeyi aydınlık', urd: 'UR-SM-12' },
  { label: 'Doluluk (tahmini kişi)', urd: 'UR-OC-01' },
  { label: 'Klima ve setpoint', urd: 'UR-CT-01' },
  { label: 'Hava temizleyici', urd: 'UR-CT-06' },
  { label: 'Armatür', urd: 'UR-LT-01' },
  { label: 'Pencere durumu', urd: 'UR-WN-01' },
  { label: 'Enerji tüketimi', urd: 'UR-DA-03' },
  { label: 'Öneri ve gerekçe', urd: 'UR-RC-02' },
]

const PENDING_FOR_OTHER_ROOMS: PendingItem[] = [
  { label: 'Sıcaklık', urd: 'UR-DA-01' },
  { label: 'CO₂', urd: 'UR-DA-01' },
  ...PENDING_FOR_LIVE_ROOM.slice(0, 4),
  { label: 'Havalandırma', urd: 'UR-CT-04' },
  ...PENDING_FOR_LIVE_ROOM.slice(4),
]

export function RoomPage({ roomId }: { roomId: string }) {
  const room = findRoom(roomId)

  if (!room) {
    return (
      <div className="page">
        <BackLink />
        <h1 className="page-title">Sayfa bulunamadı</h1>
        <p className="card muted">Bu kimlikte bir oda yapılandırılmamış.</p>
      </div>
    )
  }
  return room.demoRoomId ? <LiveRoom room={room} /> : <PendingRoom room={room} />
}

function LiveRoom({ room }: { room: FloorRoom }) {
  const { role } = useRole()
  const { room: data, latest, feed, command, canCommand, toggleVentilation } = useTwin()
  const samples = runSamples(data?.history ?? [], latest)
  const live = feed === 'live' && latest !== null

  return (
    <div className="page">
      <BackLink />
      <h1 className="page-title">{roomName(room)} <span className="page-kind">{KIND_LABELS[room.kind]}</span></h1>

      <div className="workspace">
        <section className="stage" aria-label={roomName(room)}>
          <div className="stage-head">
            <h2 className="panel-title">Plan · {room.width} × {room.depth} m</h2>
            <span className="stage-note">Oda tek hacim olarak modellenir; zemin rengi ortalama CO₂ düzeyidir.</span>
          </div>
          <RoomPlan latest={latest} feed={feed} command={command} />
          <ul className="plan-legend">
            <li><span className="legend-scale" aria-hidden="true" />CO₂: düşük → yüksek</li>
            <li><span className="legend-flow" aria-hidden="true" />Hava akışı (açık olduğu ölçümle doğrulanınca)</li>
            <li><span className="legend-sensor" aria-hidden="true" />Sensör konumu</li>
            <li><span className="legend-duct" aria-hidden="true" />Tavan kanalı</li>
          </ul>
        </section>

        <aside className="inspector" aria-label="Ölçümler">
          <ReadingsPanel latest={latest} samples={samples} feed={feed} />
          <VentilationControl latest={latest} feed={feed} command={command} canCommand={canCommand}
            onToggle={toggleVentilation} readOnly={!can.controlDevices(role)} />
          <a className="try-link" href={pageHref('simulation')}>Bu odada dene</a>
        </aside>

        <HistoryChart samples={samples} live={live} />
      </div>

      <section className="card" aria-labelledby="pending-title">
        <h2 id="pending-title" className="panel-title">URD'de olup henüz bağlı olmayanlar</h2>
        <p className="muted">Simülatör ve backend desteği eklenince dolacak. Şimdilik değer gösterilmez.</p>
        <NotConnectedGrid items={PENDING_FOR_LIVE_ROOM} />
      </section>

      <details className="card details">
        <summary>Bağlantı ayrıntıları</summary>
        <dl>
          <div><dt>Oda</dt><dd>{data?.room_id ?? '—'}</dd></div>
          <div><dt>Oturum (run)</dt><dd className="mono">{latest?.run_id ?? '—'}</dd></div>
          <div><dt>Sıra no</dt><dd>{latest?.sequence ?? '—'}</dd></div>
          <div><dt>Simülasyon zamanı</dt><dd>{latest ? formatDateTime(latest.simulated_at) : '—'}</dd></div>
          <div><dt>Sunucuya ulaşma</dt><dd>{latest ? formatDateTime(latest.received_at) : '—'}</dd></div>
          <div><dt>Son komut</dt><dd className="mono">{latest?.last_command_id ?? '—'}</dd></div>
        </dl>
        <p className="muted">Ekran 2 sn'de bir API'yi sorgular. 10 sn yeni ölçüm gelmezse veri eski sayılır ve kontrol kapanır. Simülatörde 1 ölçüm = 1 simülasyon dakikası.</p>
      </details>
    </div>
  )
}

function PendingRoom({ room }: { room: FloorRoom }) {
  return (
    <div className="page">
      <BackLink />
      <h1 className="page-title">{roomName(room)} <span className="page-kind">{KIND_LABELS[room.kind]}</span></h1>
      <section className="card pending-room">
        <h2 className="panel-title">Bu oda henüz bağlı değil</h2>
        <p className="muted">Simülatör şu an yalnız Derslik 1'i modelliyor. Bu odanın ölçümleri ve cihazları URD kapsamında eklenecek.</p>
        <p className="muted">Plan · {room.width} × {room.depth} m</p>
        <NotConnectedGrid items={PENDING_FOR_OTHER_ROOMS} />
      </section>
    </div>
  )
}

function BackLink() {
  return <a className="back-link" href={pageHref('floor')}>← Kat planı</a>
}
