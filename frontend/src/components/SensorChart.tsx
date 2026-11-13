import { useElementWidth } from '../hooks/useElementWidth'
import { t, type TextKey } from '../i18n'
import { formatClock, formatNumber } from '../lib/format'
import type { RoomHistoryReading } from '../types/floor'

// The last `minutes` simulated minutes of one room's sensor readings, one panel per quantity.
// The strips on top show the device and window states the readings depend on.

const STEP_MS = 60 * 1000
const LEFT = 56
const RIGHT = 12
const PANEL_HEIGHT = 84
const PANEL_GAP = 34
const STRIP_HEIGHT = 10
const STRIP_GAP = 6

type Quantity = 'co2_ppm' | 'temperature_c' | 'relative_humidity_pct' | 'pm25_ugm3'

// minSpan keeps the y axis at a realistic scale: a flat line is not stretched
// until its sensor noise fills the panel.
const PANELS: Array<{ key: Quantity; label: TextKey | null; text?: string; digits: number; minSpan: number; className: string }> = [
  { key: 'co2_ppm', label: null, text: 'CO₂ · ppm', digits: 0, minSpan: 200, className: 'co2' },
  { key: 'temperature_c', label: 'chart.temp', digits: 1, minSpan: 2, className: 'temp' },
  { key: 'relative_humidity_pct', label: 'chart.rh', digits: 0, minSpan: 10, className: 'humidity' },
  { key: 'pm25_ugm3', label: null, text: 'PM2.5 · µg/m³', digits: 0, minSpan: 15, className: 'pm25' },
]

const STRIPS: Array<{ label: TextKey; on: (r: RoomHistoryReading) => boolean }> = [
  { label: 'chart.ac', on: (r) => r.ac_state === 'on' },
  { label: 'chart.window', on: (r) => r.window_state === 'open' },
]

export function SensorChart({ readings, minutes = 60 }: { readings: RoomHistoryReading[]; minutes?: number }) {
  const WINDOW_MS = minutes * 60 * 1000
  const [ref, width] = useElementWidth<HTMLDivElement>()

  if (readings.length === 0) {
    return <div ref={ref} className="history-empty">{t('chart.empty')}</div>
  }

  const times = readings.map((r) => Date.parse(r.simulated_at))
  const end = times[times.length - 1]
  const start = end - WINDOW_MS
  const right = Math.max(LEFT + 40, width - RIGHT)
  const x = (time: number) => LEFT + ((Math.max(time, start) - start) / WINDOW_MS) * (right - LEFT)
  const panelsTop = STRIPS.length * (STRIP_HEIGHT + STRIP_GAP) + 28
  const height = panelsTop + PANELS.length * (PANEL_HEIGHT + PANEL_GAP)

  const ticks: number[] = []
  const tickMinutes = minutes <= 60 ? 10 : minutes <= 360 ? 60 : 180
  const tickEvery = (width < 520 ? tickMinutes * 2 : tickMinutes) * 60 * 1000
  for (let t = Math.ceil(start / tickEvery) * tickEvery; t <= end; t += tickEvery) ticks.push(t)

  return (
    <div ref={ref} className="history-plot">
      <svg width={width} height={height} role="img" aria-label={t('chart.aria', { minutes })}>
        {STRIPS.map((strip, i) => {
          const y = 4 + i * (STRIP_HEIGHT + STRIP_GAP)
          return (
            <g key={strip.label}>
              <text x={4} y={y + STRIP_HEIGHT} className="axis">{t(strip.label)}</text>
              <rect x={LEFT} y={y} width={right - LEFT} height={STRIP_HEIGHT} className="state-off" />
              {readings.map((r, j) => strip.on(r) && (
                <rect key={r.step} x={x(times[j] - STEP_MS)} y={y} height={STRIP_HEIGHT}
                  width={Math.max(1, x(times[j]) - x(times[j] - STEP_MS))} className="state-on" />
              ))}
            </g>
          )
        })}

        {PANELS.map((panel, i) => (
          <Panel key={panel.key} panel={panel} readings={readings} times={times} x={x} right={right}
            top={panelsTop + i * (PANEL_HEIGHT + PANEL_GAP)} />
        ))}

        {ticks.map((t) => (
          <text key={t} x={x(t)} y={height - 6} textAnchor="middle" className="axis">{formatClock(t)}</text>
        ))}
      </svg>
    </div>
  )
}

type PanelProps = {
  panel: (typeof PANELS)[number]
  readings: RoomHistoryReading[]
  times: number[]
  x: (t: number) => number
  right: number
  top: number
}

function Panel({ panel, readings, times, x, right, top }: PanelProps) {
  const values = readings.map((r) => r[panel.key]).filter((v): v is number => v !== null)
  if (values.length === 0) return null
  const middle = (Math.max(...values) + Math.min(...values)) / 2
  const half = Math.max(panel.minSpan, (Math.max(...values) - Math.min(...values)) * 1.2) / 2
  // Every quantity is non-negative: shift the band up rather than show negative values.
  const low = Math.max(0, middle - half)
  const high = low + 2 * half
  const y = (v: number) => top + PANEL_HEIGHT - ((v - low) / (high - low)) * PANEL_HEIGHT

  // A missing step breaks the line.
  const path = readings.map((r, i) => {
    const value = r[panel.key]
    if (value === null) return ''
    const move = i === 0 || readings[i - 1].step !== r.step - 1 || readings[i - 1][panel.key] === null
    return `${move ? 'M' : 'L'}${x(times[i]).toFixed(1)} ${y(value).toFixed(1)}`
  }).join(' ')

  return (
    <g>
      <text x={4} y={top - 10} className="panel-unit">{panel.label ? t(panel.label) : panel.text}</text>
      {[low, middle, high].map((v) => (
        <g key={v}>
          <line x1={LEFT} x2={right} y1={y(v)} y2={y(v)} className="grid" />
          <text x={LEFT - 8} y={y(v) + 4} textAnchor="end" className="axis">{formatNumber(v, panel.digits)}</text>
        </g>
      ))}
      <path d={path} className={`line ${panel.className}`} />
    </g>
  )
}
