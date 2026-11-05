import type { CSSProperties } from 'react'
import { roomHref } from '../app/router'
import { FLOOR, type FloorRoom } from '../config/floor'
import type { FeedState } from '../hooks/useDemoTwin'
import { formatNumber } from '../lib/format'
import { co2Hue } from '../lib/readings'
import { roomName } from '../lib/rooms'
import type { Telemetry } from '../types/demo'
import type { FloorRoomReading } from '../types/floor'

// Plan units are centimetres so strokes stay crisp; the margin holds the scale bar.
const M = 100
const MARGIN = 60
const VIEW = { x: -MARGIN, y: -MARGIN, width: FLOOR.width * M + MARGIN * 2, height: FLOOR.depth * M + MARGIN * 2 + 80 }

function at(x: number, y: number): CSSProperties {
  return { left: `${((x * M - VIEW.x) / VIEW.width) * 100}%`, top: `${((y * M - VIEW.y) / VIEW.height) * 100}%` }
}

/** readings: full-floor simulator readings per room id; the demo feed is used where a room has none. */
type Props = { latest: Telemetry | null; feed: FeedState; readings?: Record<string, FloorRoomReading> }

export function FloorPlan({ latest, feed, readings = {} }: Props) {
  const live = feed === 'live' && latest !== null
  const connected = FLOOR.rooms.filter((room) => room.demoRoomId || readings[room.id]).length

  return (
    <figure className="floor">
      <div className="floor-canvas">
        <svg viewBox={`${VIEW.x} ${VIEW.y} ${VIEW.width} ${VIEW.height}`} className="floor-svg" role="img"
          aria-label={`${connected} oda canlı veriye bağlı, ${FLOOR.rooms.length - connected} oda henüz bağlı değil.`}>
          <defs>
            <pattern id="floor-hatch" width="40" height="40" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
              <line x1="0" y1="0" x2="0" y2="40" className="hatch-line" />
            </pattern>
          </defs>
          <rect x={FLOOR.corridor.x * M} y={FLOOR.corridor.y * M} width={FLOOR.corridor.width * M} height={FLOOR.corridor.depth * M} className="floor-corridor" />
          {FLOOR.outOfScope.map((area) => (
            <rect key={`${area.x}-${area.y}`} x={area.x * M} y={area.y * M} width={area.width * M} height={area.depth * M} className="floor-out" />
          ))}
          {FLOOR.rooms.map((room) => {
            const reading = readings[room.id]
            const isConnected = Boolean(reading) || Boolean(room.demoRoomId)
            const isLive = reading ? !reading.stale : Boolean(room.demoRoomId) && live
            const co2 = reading ? reading.co2_ppm : latest?.co2_ppm ?? null
            const style = isLive && co2 !== null ? ({ '--co2-hue': co2Hue(co2) } as CSSProperties) : undefined
            return (
              <a key={room.id} href={roomHref(room.id)} className={`floor-room ${isConnected ? 'connected' : 'pending'} ${isLive ? 'is-live' : ''}`}
                aria-label={`${roomName(room)} ayrıntısı`}>
                <rect x={room.x * M} y={room.y * M} width={room.width * M} height={room.depth * M} style={style} />
                {/* A door on the corridor side of every room. */}
                <line className="floor-door" x1={(room.x + room.width / 2 - 0.5) * M} x2={(room.x + room.width / 2 + 0.5) * M}
                  y1={(room.y === 0 ? room.depth : room.y) * M} y2={(room.y === 0 ? room.depth : room.y) * M} />
              </a>
            )
          })}
          <rect x="0" y="0" width={FLOOR.width * M} height={FLOOR.depth * M} className="floor-outline" />
          <g className="scale" transform={`translate(0 ${FLOOR.depth * M + 70})`}>
            <path d="M0 0H500M0-14V14M250-8V8M500-14V14" />
          </g>
        </svg>

        <span className="plan-label quiet" style={at(FLOOR.corridor.x + FLOOR.corridor.width / 2, FLOOR.corridor.y + FLOOR.corridor.depth / 2)}>Koridor</span>
        {FLOOR.outOfScope.map((area) => (
          <span key={`${area.x}`} className="plan-label quiet" style={at(area.x + area.width / 2, area.y + area.depth / 2)}>Kapsam dışı alan</span>
        ))}
        <span className="plan-label scale-label" style={at(2.5, FLOOR.depth + 1.15)}>5 m</span>

        {FLOOR.rooms.map((room) => {
          const reading = readings[room.id]
          return reading
            ? <FloorRoomTag key={room.id} room={room} reading={reading} />
            : <RoomTag key={room.id} room={room} latest={room.demoRoomId ? latest : null} live={Boolean(room.demoRoomId) && live} />
        })}
      </div>
      <ul className="plan-legend">
        <li><span className="legend-scale" aria-hidden="true" />Canlı veri; renk ortalama CO₂</li>
        <li><span className="legend-pending" aria-hidden="true" />Henüz bağlı değil</li>
      </ul>
      <p className="floor-note">Oda ölçüleri URD Şekil 1 varsayımıdır ve yapılandırmadan değiştirilebilir.</p>
    </figure>
  )
}

function RoomTag({ room, latest, live }: { room: FloorRoom; latest: Telemetry | null; live: boolean }) {
  return (
    <div className={`room-tag ${room.kind} ${room.demoRoomId ? '' : 'pending'}`} style={at(room.x + room.width / 2, room.y + room.depth / 2)} aria-hidden="true">
      <strong>{roomName(room, room.kind !== 'classroom')}</strong>
      {room.demoRoomId && latest ? (
        <span className={`room-tag-values ${live ? '' : 'dim'}`}>
          <span>{formatNumber(latest.co2_ppm)} ppm</span>
          <span>{formatNumber(latest.temperature_c, 1)} °C</span>
          {live && latest.ventilation_on && <span className="room-tag-vent">Havalandırma: Açık</span>}
          {!live && <span>son bilinen</span>}
        </span>
      ) : !room.demoRoomId && <span className="room-tag-off">Bağlı değil</span>}
    </div>
  )
}

function FloorRoomTag({ room, reading }: { room: FloorRoom; reading: FloorRoomReading }) {
  return (
    <div className={`room-tag ${room.kind}`} style={at(room.x + room.width / 2, room.y + room.depth / 2)} aria-hidden="true">
      <strong>{roomName(room, room.kind !== 'classroom')}</strong>
      <span className={`room-tag-values ${reading.stale ? 'dim' : ''}`}>
        {reading.co2_ppm !== null && <span>{formatNumber(reading.co2_ppm)} ppm</span>}
        {reading.temperature_c !== null && <span>{formatNumber(reading.temperature_c, 1)} °C</span>}
        {reading.window_state === 'open' && <span>Pencere açık</span>}
        {reading.stale && <span>son bilinen</span>}
      </span>
    </div>
  )
}
