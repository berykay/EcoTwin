import type { ReactNode } from 'react'
import type { FloorRoom } from '../config/floor'
import { t } from '../i18n'
import { formatNumber } from '../lib/format'
import { deviceText, windowText } from '../lib/labels'
import { roomName } from '../lib/rooms'
import type { FloorRoomReading } from '../types/floor'

// Top view of one room (ported from the prototype): furniture, seats filled by
// the occupancy estimate, and where each device and sensor sits. Device colours
// follow the latest reported states; nothing is computed here.

type AcMode = 'off' | 'idle' | 'heat' | 'cool'
type Wall = Array<[number, number]>

function acMode(reading: FloorRoomReading): AcMode {
  if (reading.ac_state !== 'on') return 'off'
  const sp = reading.ac_setpoint_c
  const temp = reading.temperature_c
  if (sp === null || temp === null) return 'idle'
  return sp > temp + 0.25 ? 'heat' : sp < temp - 0.25 ? 'cool' : 'idle'
}

function Device({ on, x, y, w, h, label }: { on: boolean; x: number; y: number; w: number; h: number; label: string }) {
  return (
    <g className={`dv ${on ? 'on' : 'off'}`}>
      <rect x={x} y={y} width={w} height={h} rx={4} />
      {label && <text x={x + w / 2} y={y + h / 2 + 3.5} textAnchor="middle">{label}</text>}
    </g>
  )
}

function Arrow({ x1, y1, x2, y2, kind }: { x1: number; y1: number; x2: number; y2: number; kind: 'heat' | 'cool' | 'vent' }) {
  return <line className={`flow ${kind}`} x1={x1} y1={y1} x2={x2} y2={y2} markerEnd={`url(#ah-${kind})`} />
}

/** A straight wall with openings (doors, windows). */
function WallLine({ y, x0, x1, gaps }: { y: number; x0: number; x1: number; gaps: Wall }) {
  let d = ''
  let p = x0
  for (const [a, b] of [...gaps].sort((left, right) => left[0] - right[0])) {
    d += `M${p} ${y} H${a} `
    p = b
  }
  d += `M${p} ${y} H${x1}`
  return <path className="wall" d={d} />
}

function Windows({ spans, y, open }: { spans: Wall; y: number; open: boolean }) {
  return (
    <>
      {spans.map(([a, b]) => (
        <g key={a}>
          <line className={`winl ${open ? 'open' : ''}`} x1={a} y1={y} x2={b} y2={y} />
          <rect className="wc" x={b - 9} y={y - 4} width={8} height={8} />
        </g>
      ))}
    </>
  )
}

function Defs() {
  return (
    <defs>
      {(['heat', 'cool', 'vent'] as const).map((kind) => (
        <marker key={kind} id={`ah-${kind}`} viewBox="0 0 10 10" refX={8} refY={5} markerWidth={6} markerHeight={6} orient="auto-start-reverse">
          <path d="M0 0 L10 5 L0 10 z" className={`ah ${kind}`} />
        </marker>
      ))}
    </defs>
  )
}

function Sensor({ x, y }: { x: number; y: number }) {
  return (
    <>
      <rect className="sens" x={x} y={y} width={40} height={12} rx={3} />
      <text className="senst" x={x + 20} y={y + 9} textAnchor="middle">S</text>
    </>
  )
}

function Purifier({ on, cx, cy }: { on: boolean; cx: number; cy: number }) {
  return (
    <g className={`dv ${on ? 'on' : 'off'}`}>
      <circle cx={cx} cy={cy} r={15} />
      <text x={cx} y={cy + 4} textAnchor="middle">PU</text>
    </g>
  )
}

function Classroom({ room, reading, people, mode }: { room: FloorRoom; reading: FloorRoomReading; people: number; mode: AcMode }) {
  const L = 40, T = 36, R = 520, B = 376
  const windows: Wall = [[70, 190], [220, 340], [370, 490]]
  const door: [number, number] = [470, 510]
  const vent = reading.vent_state === 'on'
  const ac = reading.ac_state === 'on'
  const seats: ReactNode[] = []
  let k = 0
  for (let c = 0; c < 5; c++) {
    for (let r = 0; r < 8; r++) {
      const dx = 150 + c * 62, dy = 50 + r * 38
      k++
      seats.push(
        <g key={`${c}-${r}`}>
          <rect className="furn" x={dx} y={dy} width={20} height={28} rx={2} />
          <circle className={`seat ${k < people ? 'occ' : ''}`} cx={dx + 31} cy={dy + 14} r={8} />
        </g>,
      )
    }
  }
  return (
    <svg viewBox="0 0 560 420" role="img" aria-label={`${t('tv.title')} · ${roomName(room)}`}>
      <Defs />
      <text className="lbl2" x={280} y={20} textAnchor="middle">{t('tv.corridor')}</text>
      <text className="lbl2" x={280} y={408} textAnchor="middle">{t('tv.outside')}</text>
      <rect className="tv-floor" x={L} y={T} width={R - L} height={B - T} />
      <WallLine y={T} x0={L} x1={R} gaps={[door]} />
      <path className="wall" d={`M${L} ${T} V${B} M${R} ${T} V${B}`} />
      <WallLine y={B} x0={L} x1={R} gaps={windows} />
      <path className="swing" d={`M${door[0]} ${T} V${T + 40} A40 40 0 0 0 ${door[1]} ${T}`} />
      <text className="lbl2" x={door[0] + 20} y={T + 56} textAnchor="middle">{t('tv.door')}</text>
      <Windows spans={windows} y={B} open={reading.window_state === 'open'} />
      <line className="board" x1={L + 5} y1={110} x2={L + 5} y2={300} />
      <text className="lbl2" transform={`translate(${L + 18} 205) rotate(-90)`} textAnchor="middle">{t('tv.board')}</text>
      <rect className="furn" x={70} y={176} width={30} height={60} rx={3} />
      <circle className={`seat ${people > 0 ? 'occ' : ''}`} cx={112} cy={206} r={8} />
      <text className="lbl2" x={85} y={252} textAnchor="middle">{t('tv.lecturer')}</text>
      {seats}
      <path className="duct" d={`M262 ${T} V292`} />
      <path className="duct" d={`M459 ${T} V50`} />
      {[[250, 118], [250, 280]].map(([dx, dy]) => (
        <g key={dy}>
          <g className={`dv ${vent ? 'on' : 'off'}`}>
            <rect x={dx} y={dy} width={24} height={24} rx={2} />
            <path d={`M${dx} ${dy} L${dx + 24} ${dy + 24} M${dx + 24} ${dy} L${dx} ${dy + 24}`} className="x" />
          </g>
          {vent && <><Arrow x1={dx + 12} y1={dy + 12} x2={dx - 24} y2={dy + 12} kind="vent" /><Arrow x1={dx + 12} y1={dy + 12} x2={dx + 48} y2={dy + 12} kind="vent" /></>}
        </g>
      ))}
      <Device on={vent} x={448} y={50} w={22} h={18} label="EX" />
      <text className="lbl2" x={278} y={112}>{t('tv.supply')}</text>
      <Device on={ac} x={R - 16} y={166} w={14} h={84} label="" />
      <text className="devlbl" transform={`translate(${R - 24} 208) rotate(-90)`} textAnchor="middle">AC</text>
      {ac && (mode === 'heat' || mode === 'cool') && [184, 208, 232].map((y) => <Arrow key={y} x1={R - 20} y1={y} x2={R - 70} y2={y} kind={mode} />)}
      <Purifier on={reading.purifier_state === 'on'} cx={496} cy={350} />
      <Sensor x={200} y={T + 3} />
    </svg>
  )
}

function Office({ room, reading, people, mode }: { room: FloorRoom; reading: FloorRoomReading; people: number; mode: AcMode }) {
  const head = room.kind === 'head'
  const W = head ? 360 : 280, L = (420 - W) / 2, T = 44, R = L + W, B = T + 240
  const windows: Wall = [[L + 40, R - 40]]
  const door: [number, number] = [R - 76, R - 36]
  const ac = reading.ac_state === 'on'
  const cx = head ? L + 110 : L + W / 2
  const mx = R - 90, my = T + 140
  return (
    <svg viewBox="0 0 420 330" role="img" aria-label={`${t('tv.title')} · ${roomName(room)}`}>
      <Defs />
      <text className="lbl2" x={210} y={24} textAnchor="middle">{t('tv.outside')}</text>
      <text className="lbl2" x={210} y={318} textAnchor="middle">{t('tv.corridor')}</text>
      <rect className="tv-floor" x={L} y={T} width={W} height={B - T} />
      <WallLine y={T} x0={L} x1={R} gaps={windows} />
      <path className="wall" d={`M${L} ${T} V${B} M${R} ${T} V${B}`} />
      <WallLine y={B} x0={L} x1={R} gaps={[door]} />
      <Windows spans={windows} y={T} open={reading.window_state === 'open'} />
      <path className="swing" d={`M${door[0]} ${B} V${B - 40} A40 40 0 0 1 ${door[1]} ${B}`} />
      <circle className={`seat ${people > 0 ? 'occ' : ''}`} cx={cx} cy={T + 34} r={9} />
      <rect className="furn" x={cx - 60} y={T + 50} width={120} height={46} rx={3} />
      <text className="lbl2" x={cx} y={T + 78} textAnchor="middle">{t('tv.desk')}</text>
      <circle className={`seat ${people > 1 ? 'occ' : ''}`} cx={cx - 28} cy={T + 116} r={9} />
      <circle className={`seat ${people > 2 ? 'occ' : ''}`} cx={cx + 28} cy={T + 116} r={9} />
      {head && (
        <>
          <rect className="furn" x={mx - 38} y={my - 24} width={76} height={48} rx={6} />
          <text className="lbl2" x={mx} y={my + 4} textAnchor="middle">{t('tv.table')}</text>
          {[[mx - 50, my], [mx + 50, my], [mx, my - 36]].map(([qx, qy], i) => (
            <circle key={i} className={`seat ${people > 3 + i ? 'occ' : ''}`} cx={qx} cy={qy} r={8} />
          ))}
        </>
      )}
      <rect className="furn" x={L + 6} y={T + 70} width={16} height={120} />
      <text className="lbl2" transform={`translate(${L + 32} ${T + 130}) rotate(-90)`} textAnchor="middle">{t('tv.shelf')}</text>
      <Device on={ac} x={R - 16} y={T + 60} w={14} h={70} label="" />
      <text className="devlbl" transform={`translate(${R - 24} ${T + 95}) rotate(-90)`} textAnchor="middle">AC</text>
      {ac && (mode === 'heat' || mode === 'cool') && [T + 78, T + 95, T + 112].map((y) => <Arrow key={y} x1={R - 20} y1={y} x2={R - 64} y2={y} kind={mode} />)}
      <Purifier on={reading.purifier_state === 'on'} cx={L + 30} cy={B - 30} />
      <Sensor x={R - 46} y={B - 48} />
    </svg>
  )
}

export function RoomTopView({ room, reading }: { room: FloorRoom; reading: FloorRoomReading }) {
  const people = reading.headcount ?? 0
  const mode = acMode(reading)
  const sp = reading.ac_setpoint_c === null ? '—' : formatNumber(reading.ac_setpoint_c, 1)
  const acText = reading.ac_state === 'on'
    ? `${deviceText('on')}${mode === 'heat' ? ` · ${t('tv.heat', { sp })}` : mode === 'cool' ? ` · ${t('tv.cool', { sp })}` : mode === 'idle' ? ` · ${t('tv.hold', { sp })}` : ''}`
    : deviceText(reading.ac_state)
  const open = reading.window_state === 'open'
  const key = (on: boolean, label: string, extra = '') => <i className={`k ${on ? 'on' : ''} ${extra}`}>{label}</i>

  return (
    <section className={`card topview ${reading.stale ? 'dim' : ''}`} aria-labelledby="tv-title">
      <h2 id="tv-title" className="panel-title">
        {t('tv.title')}
        <span className="panel-note">
          {reading.headcount === null ? t('tv.noEstimate') : t('tv.seats', { n: reading.headcount, cap: reading.capacity })}
        </span>
      </h2>
      <div className="tv">
        {room.kind === 'classroom'
          ? <Classroom room={room} reading={reading} people={people} mode={mode} />
          : <Office room={room} reading={reading} people={people} mode={mode} />}
      </div>
      <ul className="tvl">
        <li>{key(reading.ac_state === 'on', 'AC')}<span>{t('tv.ac')}: <b>{acText}</b></span></li>
        {room.kind === 'classroom' && <li>{key(reading.vent_state === 'on', 'VU')}<span>{t('tv.vent')}: <b>{deviceText(reading.vent_state)}</b></span></li>}
        <li>{key(reading.purifier_state === 'on', 'PU')}<span>{t('tv.purifier')}: <b>{deviceText(reading.purifier_state)}</b></span></li>
        <li>{key(false, 'S', 's')}<span>{t('tv.sensor')}</span></li>
        <li>{key(open, 'W', 'w')}<span>{t('tv.windows')}: <b>{windowText(reading.window_state)}</b></span></li>
      </ul>
    </section>
  )
}
