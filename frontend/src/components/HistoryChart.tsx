import { useId, useState, type PointerEvent } from 'react'
import { useElementWidth } from '../hooks/useElementWidth'
import { t, type TextKey } from '../i18n'
import { formatClock, formatDayClock, formatNumber, formatWeekday } from '../lib/format'
import { QUANTITY_INFO, type Device } from '../lib/history'
import type { QuantityHistory, TimeSpan } from '../types/floor'

// One Room Quantity over the chosen time frame (UR-UX-04, use case II): the
// Comfort Band or the air-quality limit, the periods outside it shaded and the
// line drawn red there, and strips for the devices that move this quantity.
// A long frame comes thinned into buckets: the line is their mean and the light
// area their min-max; the periods are still minute by minute (backend).

const DEVICE_LABEL: Record<Device, TextKey> = { ac: 'chart.ac', vent: 'chart.vent', purifier: 'chart.purifier', window: 'chart.window' }

const MINUTE = 60_000
const FLOOR_OFFSET = 3 * 3_600_000          // Simulated Times are +03:00 (Türkiye, no DST)
const DAY = 1440 * MINUTE
const LEFT = 92
const RIGHT = 14
const STRIP = 10
const STRIP_GAP = 6
const TICK_MINUTES = [10, 30, 60, 120, 180, 360, 720, 1440, 2880]

const span = (s: TimeSpan) => [Date.parse(s.from), Date.parse(s.to)] as const

/** Round steps (1, 2, 2.5, 5 x 10^n) for about `count` ticks between low and high. */
function valueTicks(low: number, high: number, count = 4) {
  const raw = (high - low) / count
  const power = 10 ** Math.floor(Math.log10(raw))
  const step = [1, 2, 2.5, 5, 10].map((m) => m * power).find((s) => s >= raw) ?? raw
  const ticks: number[] = []
  for (let v = Math.ceil(low / step) * step; v <= high + 1e-9; v += step) ticks.push(Number(v.toFixed(6)))
  return ticks
}

export function HistoryChart({ data }: { data: QuantityHistory }) {
  const info = QUANTITY_INFO[data.quantity]
  const [ref, width] = useElementWidth<HTMLDivElement>()
  const [hover, setHover] = useState<number | null>(null)
  const clipId = `clip-${useId().replace(/[^a-zA-Z0-9]/g, '')}`

  const start = Date.parse(data.from ?? '')
  const end = Date.parse(data.to ?? '')
  const devices = info.devices.filter((d) => data.states[d] !== undefined)
  const strips = devices.length + (data.limits ? 1 : 0)
  const plotTop = strips * (STRIP + STRIP_GAP) + 12
  const plotHeight = width < 560 ? 200 : 260
  const plotBottom = plotTop + plotHeight
  const height = plotBottom + 26
  const right = Math.max(LEFT + 60, width - RIGHT)
  const x = (ms: number) => LEFT + ((Math.min(Math.max(ms, start), end) - start) / (end - start)) * (right - LEFT)

  // y axis: the readings and the limits, with at least minSpan so sensor noise is not blown up.
  const limits = data.limits
  const extremes = [...data.points.flatMap((p) => [p.min, p.max]),
    ...(limits ? [limits.high, ...(limits.low === null ? [] : [limits.low])] : [])]
  const lo = Math.min(...extremes)
  const hi = Math.max(...extremes)
  const half = Math.max(info.minSpan, (hi - lo) * 1.12) / 2
  const low = Math.max(0, (hi + lo) / 2 - half)
  const high = low + 2 * half
  const y = (v: number) => plotBottom - ((v - low) / (high - low)) * plotHeight
  const limitValues = limits ? [limits.high, ...(limits.low === null ? [] : [limits.low])] : []

  // Each point is the mean of the bucket that ends at simulated_at; draw it at the bucket's middle.
  const bucket = data.bucket_minutes * MINUTE
  const times = data.points.map((p) => Date.parse(p.simulated_at) - bucket / 2)
  const segments: number[][] = []
  data.points.forEach((_, i) => {
    if (i === 0 || times[i] - times[i - 1] > bucket * 1.5) segments.push([i])   // a gap breaks the line
    else segments[segments.length - 1].push(i)
  })
  const line = segments.map((seg) => seg.map((i, k) => `${k ? 'L' : 'M'}${x(times[i]).toFixed(1)} ${y(data.points[i].value).toFixed(1)}`).join(' ')).join(' ')
  const envelope = data.bucket_minutes > 1 ? segments.map((seg) => {
    const top = seg.map((i, k) => `${k ? 'L' : 'M'}${x(times[i]).toFixed(1)} ${y(data.points[i].max).toFixed(1)}`)
    const bottom = [...seg].reverse().map((i) => `L${x(times[i]).toFixed(1)} ${y(data.points[i].min).toFixed(1)}`)
    return `${top.join(' ')} ${bottom.join(' ')} Z`
  }).join(' ') : ''

  // Time ticks: the finest step that leaves ~80 px per label, on the floor's clock.
  const room = Math.max(1, Math.floor((right - LEFT) / 80))
  const tickMinutes = TICK_MINUTES.find((m) => (end - start) / (m * MINUTE) <= room) ?? 2880
  const tickMs = tickMinutes * MINUTE
  const ticks: number[] = []
  for (let tick = Math.ceil((start + FLOOR_OFFSET) / tickMs) * tickMs - FLOOR_OFFSET; tick <= end; tick += tickMs) ticks.push(tick)
  const midnights: number[] = []
  if (end - start > DAY) {
    for (let m = Math.ceil((start + FLOOR_OFFSET) / DAY) * DAY - FLOOR_OFFSET; m < end; m += DAY) midnights.push(m)
  }
  const tickLabel = (tick: number) => ((tick + FLOOR_OFFSET) % DAY === 0 && end - start > DAY / 2 ? formatWeekday(tick) : formatClock(tick))

  const onMove = (event: PointerEvent<SVGSVGElement>) => {
    if (times.length === 0) return
    const box = event.currentTarget.getBoundingClientRect()
    const at = start + ((event.clientX - box.left - LEFT) / (right - LEFT)) * (end - start)
    let best = 0
    for (let i = 1; i < times.length; i += 1) if (Math.abs(times[i] - at) < Math.abs(times[best] - at)) best = i
    setHover(best)
  }

  const shown = hover !== null && hover < data.points.length ? hover : null
  const point = shown === null ? null : data.points[shown]
  const pointOutside = point !== null && data.outside.some((p) => {
    const [from, to] = span(p)
    return Date.parse(point.simulated_at) > from && Date.parse(point.simulated_at) - bucket < to
  })
  const value = (v: number) => `${formatNumber(v, info.digits)} ${info.unit}`

  return (
    <div className="history-chart">
      <p className="history-readout" aria-live="polite">
        {point ? (
          <>
            <span>{data.bucket_minutes > 1
              ? `${formatDayClock(new Date(Date.parse(point.simulated_at) - bucket).toISOString())}–${formatClock(point.simulated_at)}`
              : formatDayClock(point.simulated_at)}</span>
            <strong>{value(point.value)}</strong>
            {data.bucket_minutes > 1 && point.min !== point.max && (
              <span className="muted">{t('hc.range', { min: formatNumber(point.min, info.digits), max: formatNumber(point.max, info.digits) })}</span>
            )}
            {pointOutside && <span className="outside-tag">{t('hc.outside')}</span>}
          </>
        ) : <span className="muted">{t('hc.hoverHint')}</span>}
      </p>
      <div ref={ref} className="history-plot">
        <svg width={width} height={height} role="img" onPointerMove={onMove} onPointerLeave={() => setHover(null)}
          aria-label={t('hc.aria', { quantity: t(info.label), periods: data.outside.length })}>
          <defs>
            <clipPath id={clipId}>
              {limits && <rect x={LEFT} y={plotTop} width={right - LEFT} height={Math.max(0, y(limits.high) - plotTop)} />}
              {limits?.low != null && <rect x={LEFT} y={y(limits.low)} width={right - LEFT} height={Math.max(0, plotBottom - y(limits.low))} />}
            </clipPath>
          </defs>

          {devices.map((device, i) => {
            const top = 2 + i * (STRIP + STRIP_GAP)
            return (
              <g key={device}>
                <text x={4} y={top + STRIP - 1} className="axis">{t(DEVICE_LABEL[device])}</text>
                <rect x={LEFT} y={top} width={right - LEFT} height={STRIP} className="state-off" />
                {(data.states[device] ?? []).map((interval) => {
                  const [from, to] = span(interval)
                  return <rect key={interval.from} x={x(from)} y={top} height={STRIP}
                    width={Math.max(1, x(to) - x(from))} className={device === 'window' ? 'state-on window' : 'state-on'} />
                })}
              </g>
            )
          })}

          {limits?.kind === 'comfort_band' && limits.low !== null && (
            <rect x={LEFT} y={y(limits.high)} width={right - LEFT} height={y(limits.low) - y(limits.high)} className="band" />
          )}
          {limits && (() => {
            const top = 2 + devices.length * (STRIP + STRIP_GAP)
            return (
              <g>
                <text x={4} y={top + STRIP - 1} className="axis outside-label">{t('hc.outsideStrip')}</text>
                <rect x={LEFT} y={top} width={right - LEFT} height={STRIP} className="state-off" />
                {data.outside.map((period) => {
                  const [from, to] = span(period)
                  return <rect key={period.from} x={x(from)} y={top} height={STRIP} width={Math.max(1.5, x(to) - x(from))} className="outside-span" />
                })}
              </g>
            )
          })()}
          {limitValues.map((v) => (
            <line key={v} x1={LEFT} x2={right} y1={y(v)} y2={y(v)} className="limit-line" />
          ))}

          {valueTicks(low, high).filter((v) => !limitValues.some((l) => Math.abs(y(l) - y(v)) < 14)).map((v) => (
            <g key={v}>
              <line x1={LEFT} x2={right} y1={y(v)} y2={y(v)} className="grid" />
              <text x={LEFT - 8} y={y(v) + 4} textAnchor="end" className="axis">{formatNumber(v, v % 1 === 0 ? 0 : 1)}</text>
            </g>
          ))}
          {limitValues.map((v) => (
            <text key={v} x={LEFT - 8} y={y(v) + 4} textAnchor="end" className="axis limit-label">{formatNumber(v, v % 1 === 0 ? 0 : 1)}</text>
          ))}
          {midnights.map((m) => <line key={m} x1={x(m)} x2={x(m)} y1={plotTop} y2={plotBottom} className="day-line" />)}

          {envelope && <path d={envelope} className={`envelope ${info.className}`} />}
          <path d={line} className={`line ${info.className}`} />
          {limits && <path d={line} className="line outside" clipPath={`url(#${clipId})`} />}

          {point && shown !== null && (
            <g className="cursor">
              <line x1={x(times[shown])} x2={x(times[shown])} y1={plotTop} y2={plotBottom} />
              <circle cx={x(times[shown])} cy={y(point.value)} r={4} className={info.className} />
            </g>
          )}

          {ticks.map((tick) => {
            // Keep the first and last label inside the chart.
            const anchor = x(tick) > right - 24 ? 'end' : x(tick) < LEFT + 24 ? 'start' : 'middle'
            return <text key={tick} x={x(tick)} y={height - 6} textAnchor={anchor} className="axis">{tickLabel(tick)}</text>
          })}
        </svg>
      </div>
    </div>
  )
}
