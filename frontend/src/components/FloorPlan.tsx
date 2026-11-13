import { useState, type CSSProperties } from 'react'
import { roomHref } from '../app/router'
import { FLOOR, type FloorRoom } from '../config/floor'
import { t, type TextKey } from '../i18n'
import { formatNumber } from '../lib/format'
import { deviceText } from '../lib/labels'
import { LAYERS, occupancyColour, scaleLegend, tint, type Layer, type Tint } from '../lib/readings'
import { roomName } from '../lib/rooms'
import { readSetting, writeSetting } from '../lib/storage'
import type { DeviceState, FloorRoomReading } from '../types/floor'

// Plan units are centimetres so strokes stay crisp; the margin holds the scale bar.
const M = 100
const MARGIN = 60
const VIEW = { x: -MARGIN, y: -MARGIN, width: FLOOR.width * M + MARGIN * 2, height: FLOOR.depth * M + MARGIN * 2 + 80 }
/** Room cards sit inside the walls. */
const WALL = 0.12

const VIEWS = ['plan', 'cards'] as const
type View = (typeof VIEWS)[number]

const LAYER_LABEL: Record<Layer, TextKey> = { temp: 'layer.temp', co2: 'layer.co2', pm25: 'layer.pm25', occupancy: 'layer.occupancy' }

function at(x: number, y: number): CSSProperties {
  return { left: `${((x * M - VIEW.x) / VIEW.width) * 100}%`, top: `${((y * M - VIEW.y) / VIEW.height) * 100}%` }
}

/** A room's inner rectangle as a share of the canvas. */
function box(room: FloorRoom): CSSProperties {
  return {
    ...at(room.x + WALL, room.y + WALL),
    width: `${(((room.width - 2 * WALL) * M) / VIEW.width) * 100}%`,
    height: `${(((room.depth - 2 * WALL) * M) / VIEW.height) * 100}%`,
  }
}

/** Class and colour of a tinted room; null: the room has no reading yet. */
function tinted(value: Tint | null): { className: string; style?: CSSProperties } {
  if (value === null) return { className: 'pending' }
  if (value.kind === 'colour') return { className: 'tinted', style: { '--room': value.colour } as CSSProperties }
  return { className: value.kind }
}

function stored<T extends string>(name: string, options: readonly T[], fallback: T): T {
  const value = readSetting(name)
  return options.find((option) => option === value) ?? fallback
}

/** readings: the latest sensor reading per room id (rooms without one are drawn as not connected). */
type Props = { readings: Record<string, FloorRoomReading> }

/**
 * The floor as a plan or as room cards, tinted by temperature, CO₂, PM2.5 or
 * occupancy (prototype "colour rooms by"). Values are sensor readings and the
 * occupancy estimate, never the Simulator's true values.
 */
export function FloorPlan({ readings }: Props) {
  const [layer, setLayer] = useState<Layer>(() => stored('floorLayer', LAYERS, 'temp'))
  const [view, setView] = useState<View>(() => stored('floorView', VIEWS, 'plan'))
  const pickLayer = (next: Layer) => { setLayer(next); writeSetting('floorLayer', next) }
  const pickView = (next: View) => { setView(next); writeSetting('floorView', next) }

  return (
    <figure className="floor">
      <div className="plan-toolbar">
        <div className="plan-control">
          <span>{t('plan.colorBy')}</span>
          <div className="segmented" role="group" aria-label={t('plan.colorBy')}>
            {LAYERS.map((item) => (
              <button key={item} type="button" aria-pressed={layer === item} onClick={() => pickLayer(item)}>{t(LAYER_LABEL[item])}</button>
            ))}
          </div>
        </div>
        <div className="segmented" role="group" aria-label={t('plan.view')}>
          {VIEWS.map((item) => (
            <button key={item} type="button" aria-pressed={view === item} onClick={() => pickView(item)}>
              {t(item === 'plan' ? 'plan.viewPlan' : 'plan.viewCards')}
            </button>
          ))}
        </div>
      </div>
      {view === 'plan' ? <Plan readings={readings} layer={layer} /> : <RoomCards readings={readings} layer={layer} />}
      <ul className="plan-legend">
        <ScaleLegend layer={layer} />
        <li><span className="chip on" aria-hidden="true">AC</span>{t('plan.legendDevices')}</li>
        <li><span className="legend-window" aria-hidden="true" />{t('plan.windowOpen')}</li>
        <li><span className="legend-pending" aria-hidden="true" />{t('plan.legendPending')}</li>
      </ul>
      {view === 'plan' && <p className="floor-note">{t('plan.note')}</p>}
    </figure>
  )
}

/** The colour scale with the URD limits as ticks, or the words of the occupancy layer. */
function ScaleLegend({ layer }: { layer: Layer }) {
  const scale = scaleLegend(layer)
  if (!scale) {
    return (
      <>
        <li><span className="legend-tone empty" aria-hidden="true" />{t('occ.unoccupied')}</li>
        <li>
          <span className="legend-tone" style={{ '--room': occupancyColour(0.15) } as CSSProperties} aria-hidden="true" />
          <span className="legend-tone" style={{ '--room': occupancyColour(1) } as CSSProperties} aria-hidden="true" />
          {t('plan.legendOccupied')}
        </li>
        <li><span className="legend-tone unknown" aria-hidden="true" />{t('occ.unknown')}</li>
      </>
    )
  }
  return (
    <li className="legend-scale-item">
      <span className="legend-bar" style={{ background: scale.gradient }} aria-hidden="true">
        {scale.ticks.map((tick) => (
          <span key={tick.value} className="legend-tick" style={{ left: `${tick.at}%` }}>{formatNumber(tick.value)}</span>
        ))}
      </span>
      {scale.unit}
    </li>
  )
}

function Plan({ readings, layer }: { readings: Record<string, FloorRoomReading>; layer: Layer }) {
  const connected = FLOOR.rooms.filter((room) => readings[room.id]).length
  return (
    <div className="floor-scroll">
      <div className="floor-canvas">
        <svg viewBox={`${VIEW.x} ${VIEW.y} ${VIEW.width} ${VIEW.height}`} className="floor-svg" role="img"
          aria-label={t('plan.aria', { live: connected, pending: FLOOR.rooms.length - connected })}>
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
            const fill = tinted(reading ? tint(layer, reading, reading.capacity) : null)
            const doorY = (room.y === 0 ? room.depth : room.y) * M
            return (
              <g key={room.id}>
                <rect x={room.x * M} y={room.y * M} width={room.width * M} height={room.depth * M}
                  className={`floor-room ${fill.className}${reading?.stale ? ' stale' : ''}`} style={fill.style} />
                {/* A door on the corridor side of every room. */}
                <line className="floor-door" x1={(room.x + room.width / 2 - 0.5) * M} x2={(room.x + room.width / 2 + 0.5) * M} y1={doorY} y2={doorY} />
              </g>
            )
          })}
          <rect x="0" y="0" width={FLOOR.width * M} height={FLOOR.depth * M} className="floor-outline" />
          {/* Windows on the outer wall; an open one is dashed. */}
          {FLOOR.rooms.map((room) => {
            const wallY = (room.y === 0 ? 0 : FLOOR.depth) * M
            const open = readings[room.id]?.window_state === 'open'
            return <line key={room.id} className={`floor-window${open ? ' open' : ''}`}
              x1={(room.x + 0.7) * M} x2={(room.x + room.width - 0.7) * M} y1={wallY} y2={wallY} />
          })}
          <g className="scale" transform={`translate(0 ${FLOOR.depth * M + 70})`}>
            <path d="M0 0H500M0-14V14M250-8V8M500-14V14" />
          </g>
        </svg>

        <span className="plan-label quiet" style={at(FLOOR.corridor.x + FLOOR.corridor.width / 2, FLOOR.corridor.y + FLOOR.corridor.depth / 2)}>{t('plan.corridor')}</span>
        {FLOOR.outOfScope.map((area) => (
          <span key={`${area.x}`} className="plan-label quiet" style={at(area.x + area.width / 2, area.y + area.depth / 2)}>{t('plan.outOfScope')}</span>
        ))}
        <span className="plan-label scale-label" style={at(2.5, FLOOR.depth + 1.15)}>5 m</span>

        {FLOOR.rooms.map((room) => {
          const reading = readings[room.id]
          if (!reading) {
            return (
              <div key={room.id} className={`plan-room ${room.kind} pending`} style={box(room)} aria-hidden="true">
                <strong>{roomName(room, room.kind !== 'classroom')}</strong>
                <span className="plan-room-state">{t('plan.notConnected')}</span>
              </div>
            )
          }
          return (
            <a key={room.id} href={roomHref(room.id)} className={`plan-room ${room.kind}${reading.stale ? ' stale' : ''}`} style={box(room)}
              aria-label={t('plan.details', { room: roomName(room) })}>
              <span className="plan-room-head"><strong>{roomName(room, room.kind !== 'classroom')}</strong><People reading={reading} /></span>
              <span className="plan-room-state">{occupancyWord(reading)}</span>
              <Value layer={layer} reading={reading} />
              <span className="plan-room-foot">
                <Chips room={room} reading={reading} />
                {reading.stale && <span className="plan-room-stale">{t('plan.lastKnown')}</span>}
              </span>
            </a>
          )
        })}
      </div>
    </div>
  )
}

function RoomCards({ readings, layer }: { readings: Record<string, FloorRoomReading>; layer: Layer }) {
  return (
    <ul className="room-cards">
      {FLOOR.rooms.map((room) => {
        const reading = readings[room.id]
        if (!reading) {
          return (
            <li key={room.id} className="room-card pending">
              <span className="room-card-head"><strong>{roomName(room)}</strong></span>
              <span className="plan-room-state">{t('plan.notConnected')}</span>
            </li>
          )
        }
        const fill = tinted(tint(layer, reading, reading.capacity))
        const others = LAYERS.filter((item) => item !== layer && item !== 'occupancy')
        return (
          <li key={room.id}>
            <a href={roomHref(room.id)} className={`room-card ${fill.className}${reading.stale ? ' stale' : ''}`} style={fill.style}>
              <span className="room-card-head"><strong>{roomName(room)}</strong><People reading={reading} /></span>
              <span className="plan-room-state">{t(`kind.${room.kind}` as TextKey)} · {occupancyWord(reading)}</span>
              <span className="room-card-main">
                <span className="room-card-label">{t(LAYER_LABEL[layer])}</span>
                <Value layer={layer} reading={reading} />
              </span>
              <dl className="room-card-values">
                {others.map((item) => (
                  <div key={item}><dt>{t(LAYER_LABEL[item])}</dt><dd>{valueText(item, reading).join(' ')}</dd></div>
                ))}
                <div><dt>{t('q.rh')}</dt><dd>{reading.relative_humidity_pct === null ? '—' : `${formatNumber(reading.relative_humidity_pct)} %`}</dd></div>
              </dl>
              <span className="plan-room-foot">
                <Chips room={room} reading={reading} />
                {reading.window_state === 'open' && <span className="window-badge">{t('plan.windowOpen')}</span>}
                {reading.stale && <span className="plan-room-stale">{t('plan.lastKnown')}</span>}
              </span>
            </a>
          </li>
        )
      })}
    </ul>
  )
}

/** The value of a layer and its unit. */
function valueText(layer: Layer, reading: FloorRoomReading): [string, string] {
  if (layer === 'temp') return reading.temperature_c === null ? ['—', ''] : [formatNumber(reading.temperature_c, 1), '°C']
  if (layer === 'co2') return reading.co2_ppm === null ? ['—', ''] : [formatNumber(reading.co2_ppm), 'ppm']
  if (layer === 'pm25') return reading.pm25_ugm3 === null ? ['—', ''] : [formatNumber(reading.pm25_ugm3, 1), 'µg/m³']
  return reading.headcount === null ? ['—', ''] : [formatNumber(reading.headcount), `/ ${reading.capacity}`]
}

function Value({ layer, reading }: { layer: Layer; reading: FloorRoomReading }) {
  const [value, unit] = valueText(layer, reading)
  return <span className="plan-room-value">{value}{unit && <small>{unit}</small>}</span>
}

/** Occupied / empty / no estimate (UR-OC-01; null is not "empty"). */
function occupancyWord(reading: FloorRoomReading) {
  if (reading.headcount === null || reading.occupancy_state === null) return t('occ.unknown')
  return t(reading.occupancy_state === 'occupied' ? 'occ.occupied' : 'occ.unoccupied')
}

function People({ reading }: { reading: FloorRoomReading }) {
  const count = reading.headcount
  return (
    <span className="people" title={count === null ? t('occ.unknown') : t('plan.people', { n: count })}>
      <svg viewBox="0 0 10 13" aria-hidden="true"><circle cx="5" cy="3" r="3" /><path d="M0 13C0 7 10 7 10 13Z" /></svg>
      {count === null ? '—' : count}
    </span>
  )
}

/** AC = air conditioner, VU = ventilation unit (classrooms only), PU = air purifier; filled when on. */
function Chips({ room, reading }: { room: FloorRoom; reading: FloorRoomReading }) {
  const items: Array<[string, DeviceState | null, TextKey]> = [
    ['AC', reading.ac_state, 'dev.ac'],
    ...(room.kind === 'classroom' ? [['VU', reading.vent_state, 'dev.vent'] as [string, DeviceState | null, TextKey]] : []),
    ['PU', reading.purifier_state, 'dev.purifier'],
  ]
  return (
    <span className="chips">
      {items.map(([label, state, name]) => (
        <span key={label} className={`chip${state === 'on' ? ' on' : ''}`} title={`${t(name)}: ${deviceText(state)}`}>{label}</span>
      ))}
    </span>
  )
}
