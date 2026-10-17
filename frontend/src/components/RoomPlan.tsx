import type { CSSProperties } from 'react'
import { FanBlades } from './FanBlades'
import type { CommandStatus, FeedState } from '../hooks/useDemoTwin'
import { formatClock, formatNumber } from '../lib/format'
import { co2Band, co2Hue } from '../lib/readings'
import type { Telemetry } from '../types/demo'

// Plan coordinates are centimetres: the room is 10 m x 8 m (inner faces at
// 20..980 and 20..780). The view box leaves room around the walls for labels.
const VIEW = { x: -70, y: -90, width: 1160, height: 990 }

const DESK_COLUMNS = [330, 490, 650, 810]
const DESK_ROWS = [110, 335, 560]
const DIFFUSERS = [{ x: 255, y: 230 }, { x: 255, y: 570 }]
const SENSOR = { x: 600, y: 772 }
const AIRFLOW = [
  'M 292 214 C 470 120, 760 210, 960 372',
  'M 292 244 C 520 300, 760 330, 960 392',
  'M 292 556 C 520 500, 760 470, 960 408',
  'M 292 586 C 470 680, 760 590, 960 428',
  'M 255 268 C 330 400, 640 400, 960 400',
]

/** Percent position of a plan point, for HTML labels that must stay readable. */
function at(x: number, y: number): CSSProperties {
  return { left: `${((x - VIEW.x) / VIEW.width) * 100}%`, top: `${((y - VIEW.y) / VIEW.height) * 100}%` }
}

type Props = { latest: Telemetry | null; feed: FeedState; command: CommandStatus }

export function RoomPlan({ latest, feed, command }: Props) {
  const live = feed === 'live' && latest !== null
  const flowing = live && latest.ventilation_on
  const awaiting = command.phase === 'awaiting' || command.phase === 'sending'
  const band = latest ? co2Band(latest.co2_ppm) : null
  const style = { '--co2-hue': latest ? co2Hue(latest.co2_ppm) : 172 } as CSSProperties

  const deviceLabel = !live ? 'Durum bilinmiyor' : latest.ventilation_on ? 'Açık' : 'Kapalı'
  const deviceNote = awaiting
    ? (command.enabled ? 'açma komutu bekleniyor' : 'kapama komutu bekleniyor')
    : live && latest.ventilation_on ? 'dış hava veriliyor' : null

  const summary = live && band
    ? `Derslik planı. Ortalama CO₂ ${formatNumber(latest.co2_ppm)} ppm (${band.label}), sıcaklık ${formatNumber(latest.temperature_c, 1)} °C, havalandırma ${latest.ventilation_on ? 'Açık' : 'Kapalı'}.`
    : 'Derslik planı. Canlı ölçüm yok; oda durumu gösterilmiyor.'

  return (
    <figure className={`plan ${live ? 'is-live' : 'is-dim'} ${flowing ? 'is-flowing' : ''} band-${band?.key ?? 'none'}`} style={style}>
      <div className="plan-canvas">
        <svg viewBox={`${VIEW.x} ${VIEW.y} ${VIEW.width} ${VIEW.height}`} role="img" aria-labelledby="plan-summary" className="plan-svg">
          <defs>
            <pattern id="plan-grid" width="50" height="50" patternUnits="userSpaceOnUse" x="20" y="20">
              <path d="M50 0H0V50" className="plan-grid-line" />
            </pattern>
            <marker id="flow-head" viewBox="0 0 10 10" refX="7" refY="5" markerWidth="5" markerHeight="5" orient="auto-start-reverse">
              <path d="M0 0 10 5 0 10z" className="flow-head" />
            </marker>
          </defs>

          {/* Floor: one colour because the model treats the room as one mixed volume. */}
          <rect x="20" y="20" width="960" height="760" className="floor" />
          <rect x="20" y="20" width="960" height="760" fill="url(#plan-grid)" />

          {/* Ceiling duct from the ventilation unit to the supply diffusers. */}
          <path d="M 1010 340 H 950 V 70 H 175 V 570 H 220 M 175 230 H 220" className="duct" />

          <g className="furniture">
            <rect x="24" y="220" width="10" height="360" className="board" />
            <rect x="75" y="320" width="60" height="160" rx="6" className="desk teacher" />
            {DESK_COLUMNS.flatMap((x) => DESK_ROWS.map((y) => (
              <g key={`${x}-${y}`}>
                <rect x={x} y={y} width="55" height="130" rx="5" className="desk" />
                <rect x={x + 64} y={y + 14} width="32" height="40" rx="9" className="chair" />
                <rect x={x + 64} y={y + 76} width="32" height="40" rx="9" className="chair" />
              </g>
            )))}
          </g>

          {DIFFUSERS.map(({ x, y }) => (
            <g key={y} className="diffuser" transform={`translate(${x} ${y})`}>
              <rect x="-35" y="-35" width="70" height="70" rx="4" />
              <path d="M-35-35 35 35M35-35-35 35" />
            </g>
          ))}

          <g className="airflow" aria-hidden="true">
            {AIRFLOW.map((d) => <path key={d} d={d} markerEnd="url(#flow-head)" />)}
          </g>

          {/* Walls with window and door openings. */}
          <rect x="10" y="10" width="980" height="780" className="wall" />
          {[120, 400, 680].map((x) => (
            <g key={x} className="window">
              <rect x={x} y="2" width="200" height="16" />
              <line x1={x} x2={x + 200} y1="10" y2="10" />
            </g>
          ))}
          <rect x="840" y="779" width="92" height="22" className="door-gap" />
          <path d="M 930 790 L 930 700" className="door-leaf" />
          <path d="M 930 700 A 90 90 0 0 0 840 790" className="door-swing" />

          <g className="exhaust" transform="translate(968 340)">
            <rect width="14" height="120" rx="2" />
            {[20, 40, 60, 80, 100].map((y) => <line key={y} x1="2" x2="12" y1={y} y2={y} />)}
          </g>
          <g className={`unit ${flowing ? 'on' : ''} ${awaiting ? 'pending' : ''}`}>
            <rect x="1010" y="300" width="62" height="200" rx="10" />
            <g transform="translate(1041 400)">
              <circle r="24" className="unit-ring" />
              <g transform="scale(1.1)"><FanBlades className="unit-fan" /></g>
            </g>
          </g>

          <g className={`sensor ${live ? 'on' : ''}`} transform={`translate(${SENSOR.x} ${SENSOR.y})`}>
            <circle r="26" className="sensor-halo" />
            <circle r="11" />
          </g>

          <g className="scale" transform="translate(20 850)">
            <path d="M0 0H200M0-10V10M100-6V6M200-10V10" />
          </g>
        </svg>

        <span className="plan-label quiet" style={at(500, -45)}>Dış cephe · pencereler</span>
        <span className="plan-label quiet vertical" style={at(-30, 400)}>Tahta</span>
        <span className="plan-label quiet" style={at(885, 840)}>Kapı · koridor</span>
        <span className="plan-label quiet hide-narrow" style={at(255, 160)}>Besleme</span>
        <span className="plan-label quiet hide-narrow" style={at(920, 490)}>Egzoz</span>
        <span className="plan-label scale-label" style={at(120, 880)}>2 m</span>

        {/* Without live telemetry the device state is unknown; the notice says so. */}
        {live && (
          <div className={`device-tag ${flowing ? 'on' : ''} ${awaiting ? 'pending' : ''}`} style={at(1072, 290)}>
            <span className="tag-title">Havalandırma</span>
            <strong>{deviceLabel}</strong>
            {deviceNote && <span className="tag-note">{deviceNote}</span>}
          </div>
        )}

        {latest && (
          <div className={`sensor-tag ${live ? '' : 'dim'}`} style={at(SENSOR.x, SENSOR.y - 40)}>
            <span className="tag-title">Sensör</span>
            <span className="sensor-values">
              <strong>{formatNumber(latest.co2_ppm)}<small> ppm</small></strong>
              <strong>{formatNumber(latest.temperature_c, 1)}<small> °C</small></strong>
            </span>
            {!live && <span className="tag-note">son bilinen · {formatClock(latest.simulated_at)}</span>}
          </div>
        )}

        {!live && <PlanNotice feed={feed} latest={latest} />}
      </div>
      <figcaption id="plan-summary" className="sr-only">{summary}</figcaption>
    </figure>
  )
}

function PlanNotice({ feed, latest }: { feed: FeedState; latest: Telemetry | null }) {
  const text = feed === 'loading' ? 'Bağlanıyor…'
    : feed === 'empty' ? 'Henüz ölçüm gelmedi'
    : feed === 'offline' ? 'Sunucuya ulaşılamıyor'
    : 'Yeni ölçüm gelmiyor'
  const note = latest && feed !== 'loading'
    ? `Son ölçüm ${formatClock(latest.simulated_at)} (simülasyon saati). Değerler canlı değil.`
    : 'Simülatör veri gönderdiğinde oda durumu burada görünür.'
  return (
    <div className="plan-notice" role="status">
      <strong>{text}</strong>
      <span>{note}</span>
    </div>
  )
}
