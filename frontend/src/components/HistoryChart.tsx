import { useState, type KeyboardEvent, type PointerEvent } from 'react'
import { LIMITS } from '../config/limits'
import { useElementWidth } from '../hooks/useElementWidth'
import { formatClock, formatNumber } from '../lib/format'
import type { Telemetry } from '../types/demo'

const WINDOW_MS = 60 * 60 * 1000
const STEP_MS = 60 * 1000
const MARGIN = { left: 52, right: 16 }

type Props = { samples: Telemetry[]; live: boolean }

export function HistoryChart({ samples, live }: Props) {
  const [ref, width] = useElementWidth<HTMLDivElement>()
  const [cursor, setCursor] = useState<number | null>(null)
  const narrow = width < 520
  const co2Panel = { top: 30, bottom: narrow ? 176 : 216 }
  const tempPanel = { top: co2Panel.bottom + 42, bottom: co2Panel.bottom + (narrow ? 112 : 128) }
  const height = tempPanel.bottom + 30
  const left = MARGIN.left
  const right = Math.max(left + 40, width - MARGIN.right)

  if (samples.length === 0) {
    return (
      <section className="history" aria-labelledby="history-title">
        <HistoryHeader />
        <div ref={ref} className="history-empty">Bu simülasyon oturumunda henüz ölçüm yok.</div>
      </section>
    )
  }

  const times = samples.map((s) => Date.parse(s.simulated_at))
  const end = times[times.length - 1]
  const start = end - WINDOW_MS
  const x = (t: number) => left + ((t - start) / WINDOW_MS) * (right - left)

  const co2Values = samples.map((s) => s.co2_ppm)
  const co2Step = niceStep((Math.max(...co2Values, LIMITS.co2Ppm.alert + 100) - Math.min(...co2Values, LIMITS.co2Ppm.ventilationOff)) / 4)
  const co2Low = Math.floor(Math.min(...co2Values, LIMITS.co2Ppm.ventilationOff) / co2Step) * co2Step
  const co2High = Math.ceil(Math.max(...co2Values, LIMITS.co2Ppm.alert + 100) / co2Step) * co2Step
  const yCo2 = (v: number) => co2Panel.bottom - ((v - co2Low) / (co2High - co2Low)) * (co2Panel.bottom - co2Panel.top)

  const temps = samples.map((s) => s.temperature_c)
  const tMid = (Math.max(...temps) + Math.min(...temps)) / 2
  const tHalf = Math.max(1, (Math.max(...temps) - Math.min(...temps)) / 2 + 0.3)
  const tStep = tHalf * 2 > 3 ? 1 : 0.5
  const tLow = Math.floor((tMid - tHalf) / tStep) * tStep
  const tHigh = Math.ceil((tMid + tHalf) / tStep) * tStep
  const yTemp = (v: number) => tempPanel.bottom - ((v - tLow) / (tHigh - tLow)) * (tempPanel.bottom - tempPanel.top)

  // A missing sequence number means samples were lost; the line is broken there.
  const linePath = (pick: (s: Telemetry) => number, y: (v: number) => number) => samples.map((s, i) => {
    const move = i === 0 || s.sequence !== samples[i - 1].sequence + 1
    return `${move ? 'M' : 'L'}${x(times[i]).toFixed(1)} ${y(pick(s)).toFixed(1)}`
  }).join(' ')

  // Telemetry reports the fan state over the minute that ends at the sample.
  const bands: Array<[number, number]> = []
  samples.forEach((s, i) => {
    if (!s.ventilation_on) return
    const from = i > 0 && s.sequence === samples[i - 1].sequence + 1 ? times[i - 1] : times[i] - STEP_MS
    const last = bands[bands.length - 1]
    if (last && last[1] === from) last[1] = times[i]
    else bands.push([Math.max(from, start), times[i]])
  })
  const commands = samples
    .map((s, i) => ({ s, i }))
    .filter(({ s, i }) => i > 0 && s.last_command_id !== null && s.last_command_id !== samples[i - 1].last_command_id)

  const timeTicks: number[] = []
  const tickEvery = (narrow ? 20 : 10) * 60 * 1000
  for (let t = Math.ceil(start / tickEvery) * tickEvery; t <= end; t += tickEvery) timeTicks.push(t)

  const active = cursor === null ? samples.length - 1 : Math.min(cursor, samples.length - 1)
  const current = samples[active]

  const pick = (clientX: number, element: Element) => {
    const box = element.getBoundingClientRect()
    const px = ((clientX - box.left) / box.width) * width
    let best = 0
    for (let i = 1; i < samples.length; i++) {
      if (Math.abs(x(times[i]) - px) < Math.abs(x(times[best]) - px)) best = i
    }
    setCursor(best)
  }
  const onPointer = (event: PointerEvent<SVGSVGElement>) => pick(event.clientX, event.currentTarget)
  const onKey = (event: KeyboardEvent<HTMLDivElement>) => {
    const keys: Record<string, number> = { ArrowLeft: active - 1, ArrowRight: active + 1, Home: 0, End: samples.length - 1 }
    if (event.key === 'Escape') { setCursor(null); return }
    if (!(event.key in keys)) return
    event.preventDefault()
    setCursor(Math.max(0, Math.min(samples.length - 1, keys[event.key])))
  }

  return (
    <section className={`history ${live ? '' : 'dim'}`} aria-labelledby="history-title">
      <HistoryHeader />
      <p className="history-readout" aria-live={cursor === null ? 'off' : 'polite'}>
        <span className="readout-time">{formatClock(current.simulated_at)}</span>
        <span><i className="key co2" />{formatNumber(current.co2_ppm)} ppm</span>
        <span><i className="key temp" />{formatNumber(current.temperature_c, 1)} °C</span>
        <span><i className={`key vent ${current.ventilation_on ? '' : 'off'}`} />{current.ventilation_on ? 'Havalandırma açık' : 'Havalandırma kapalı'}</span>
        {cursor !== null && <button type="button" className="readout-reset" onClick={() => setCursor(null)}>Son ölçüm</button>}
      </p>
      <div ref={ref} className="history-plot" tabIndex={0} role="group" onKeyDown={onKey}
        aria-label={`Son ${samples.length} ölçümün grafiği. Sol ve sağ ok tuşlarıyla ölçümler arasında gezinin.`}>
        <svg width={width} height={height} viewBox={`0 0 ${width} ${height}`} aria-hidden="true"
          onPointerMove={onPointer} onPointerDown={onPointer} onPointerLeave={() => setCursor(null)}>
          {bands.map(([from, to]) => (
            <rect key={from} x={x(from)} width={Math.max(1, x(to) - x(from))} y={co2Panel.top} height={tempPanel.bottom - co2Panel.top} className="vent-band" />
          ))}

          {ticks(co2Low, co2High, co2Step).map((v) => (
            <g key={`c${v}`}>
              <line x1={left} x2={right} y1={yCo2(v)} y2={yCo2(v)} className="grid" />
              <text x={left - 8} y={yCo2(v) + 4} textAnchor="end" className="axis">{formatNumber(v)}</text>
            </g>
          ))}
          {[LIMITS.co2Ppm.compliance, LIMITS.co2Ppm.alert].filter((v) => v > co2Low && v < co2High).map((v) => (
            <line key={`r${v}`} x1={left} x2={right} y1={yCo2(v)} y2={yCo2(v)} className="ref-line" />
          ))}
          <text x={4} y={co2Panel.top - 16} className="panel-unit">CO₂ · ppm</text>
          <path d={linePath((s) => s.co2_ppm, yCo2)} className="line co2" />

          {ticks(tLow, tHigh, tStep).map((v) => (
            <g key={`t${v}`}>
              <line x1={left} x2={right} y1={yTemp(v)} y2={yTemp(v)} className="grid" />
              <text x={left - 8} y={yTemp(v) + 4} textAnchor="end" className="axis">{formatNumber(v, tStep < 1 ? 1 : 0)}</text>
            </g>
          ))}
          <text x={4} y={tempPanel.top - 12} className="panel-unit">Sıcaklık · °C</text>
          <path d={linePath((s) => s.temperature_c, yTemp)} className="line temp" />

          {commands.map(({ s, i }) => (
            <g key={s.last_command_id} transform={`translate(${x(times[i])} ${co2Panel.top})`} className="command-mark">
              <line y1="0" y2={tempPanel.bottom - co2Panel.top} />
              <path d="M-5 -1 5 -1 0 7z" />
            </g>
          ))}

          {timeTicks.map((t) => (
            <text key={t} x={x(t)} y={height - 8} textAnchor="middle" className="axis">{formatClock(t)}</text>
          ))}

          <g className="cursor" transform={`translate(${x(times[active])} 0)`}>
            <line y1={co2Panel.top} y2={tempPanel.bottom} />
            <circle cy={yCo2(current.co2_ppm)} r="5" className="co2" />
            <circle cy={yTemp(current.temperature_c)} r="4.5" className="temp" />
          </g>
        </svg>
      </div>
      <ul className="history-legend">
        <li><i className="key co2" />CO₂</li>
        <li><i className="key temp" />Sıcaklık</li>
        <li><i className="key vent" />Havalandırma açık</li>
        <li><i className="key mark" />Komut onaylandı</li>
        <li><i className="key ref" />{LIMITS.co2Ppm.compliance} ppm uyum / {LIMITS.co2Ppm.alert} ppm alarm eşiği</li>
      </ul>
      <details className="history-table">
        <summary>Son ölçümleri tablo olarak göster</summary>
        <table>
          <thead><tr><th scope="col">Simülasyon saati</th><th scope="col">CO₂ (ppm)</th><th scope="col">Sıcaklık (°C)</th><th scope="col">Havalandırma</th></tr></thead>
          <tbody>
            {samples.slice(-10).reverse().map((s) => (
              <tr key={s.sequence}>
                <td>{formatClock(s.simulated_at)}</td><td>{formatNumber(s.co2_ppm)}</td>
                <td>{formatNumber(s.temperature_c, 1)}</td><td>{s.ventilation_on ? 'Açık' : 'Kapalı'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>
    </section>
  )
}

function HistoryHeader() {
  return (
    <div className="history-head">
      <h2 id="history-title" className="panel-title">Son 60 dakika</h2>
      <span className="history-note">simülasyon saati · bu oturum</span>
    </div>
  )
}

function niceStep(raw: number) {
  const steps = [50, 100, 200, 250, 500, 1000]
  return steps.find((step) => step >= raw) ?? 1000
}

function ticks(low: number, high: number, step: number) {
  const values: number[] = []
  for (let v = low; v <= high + step / 1000; v += step) values.push(Number(v.toFixed(2)))
  return values
}
