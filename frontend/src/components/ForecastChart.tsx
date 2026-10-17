import { useState, type KeyboardEvent, type PointerEvent } from 'react'
import { LIMITS } from '../config/limits'
import { useElementWidth } from '../hooks/useElementWidth'
import { formatNumber } from '../lib/format'
import type { ForecastResponse, ForecastScenario } from '../types/simulation'

const MARGIN = { left: 52, right: 16 }

type Props = { result: ForecastResponse; hasChanges: boolean }

export function ForecastChart({ result, hasChanges }: Props) {
  const [ref, width] = useElementWidth<HTMLDivElement>()
  const [cursor, setCursor] = useState<number | null>(null)
  const { minutes, baseline, variant } = result
  const narrow = width < 520
  const co2Panel = { top: 30, bottom: narrow ? 176 : 216 }
  const tempPanel = { top: co2Panel.bottom + 42, bottom: co2Panel.bottom + (narrow ? 112 : 128) }
  const height = tempPanel.bottom + 30
  const left = MARGIN.left
  const right = Math.max(left + 40, width - MARGIN.right)
  const x = (minute: number) => left + (minute / minutes) * (right - left)

  const scenarios = hasChanges ? [baseline, variant] : [baseline]
  const co2Values = scenarios.flatMap((s) => s.points.map((p) => p.co2_ppm))
  const co2Max = Math.max(...co2Values, LIMITS.co2Ppm.alert + 100)
  const co2Min = Math.min(...co2Values, 400)
  const co2Step = niceStep((co2Max - co2Min) / 4)
  const co2Low = Math.floor(co2Min / co2Step) * co2Step
  const co2High = Math.ceil(co2Max / co2Step) * co2Step
  const yCo2 = (v: number) => co2Panel.bottom - ((v - co2Low) / (co2High - co2Low)) * (co2Panel.bottom - co2Panel.top)

  const temps = scenarios.flatMap((s) => s.points.map((p) => p.temperature_c))
  const { min: comfortMin, max: comfortMax } = LIMITS.comfortBandC
  const tMin = Math.min(...temps, comfortMin) - 0.5
  const tMax = Math.max(...temps, comfortMax) + 0.5
  // Keep at least ~18 px between temperature labels.
  const tStep = [1, 2, 5, 10].find((step) => (tMax - tMin) / step <= (tempPanel.bottom - tempPanel.top) / 18) ?? 10
  const tLow = Math.floor(tMin / tStep) * tStep
  const tHigh = Math.ceil(tMax / tStep) * tStep
  const yTemp = (v: number) => tempPanel.bottom - ((v - tLow) / (tHigh - tLow)) * (tempPanel.bottom - tempPanel.top)

  const path = (scenario: ForecastScenario, pick: 'co2_ppm' | 'temperature_c', y: (v: number) => number) =>
    scenario.points.map((p, i) => `${i === 0 ? 'M' : 'L'}${x(p.minute).toFixed(1)} ${y(p[pick]).toFixed(1)}`).join(' ')

  const maxTicks = Math.max(3, Math.floor((right - left) / 64))
  const tickStep = [5, 10, 15, 20, 30, 60].find((step) => minutes / step <= maxTicks) ?? 60
  const timeTicks: number[] = []
  for (let m = 0; m <= minutes; m += tickStep) timeTicks.push(m)

  const active = cursor === null ? minutes : Math.min(cursor, minutes)
  const base = baseline.points[active]
  const alt = variant.points[active]

  const pick = (clientX: number, element: Element) => {
    const box = element.getBoundingClientRect()
    const px = ((clientX - box.left) / box.width) * width
    setCursor(Math.max(0, Math.min(minutes, Math.round(((px - left) / (right - left)) * minutes))))
  }
  const onPointer = (event: PointerEvent<SVGSVGElement>) => pick(event.clientX, event.currentTarget)
  const onKey = (event: KeyboardEvent<HTMLDivElement>) => {
    const keys: Record<string, number> = {
      ArrowLeft: active - 1, ArrowRight: active + 1, PageDown: active - 5, PageUp: active + 5, Home: 0, End: minutes,
    }
    if (event.key === 'Escape') { setCursor(null); return }
    if (!(event.key in keys)) return
    event.preventDefault()
    setCursor(Math.max(0, Math.min(minutes, keys[event.key])))
  }

  const tickLabel = (m: number) => (m === 0 ? '0' : `${m} dk`)

  return (
    <section className="history forecast" aria-labelledby="forecast-title">
      <div className="history-head">
        <h2 id="forecast-title" className="panel-title">Tahmin · {minutes} dakika</h2>
        <span className="history-note">model tahmini, ölçüm değil</span>
      </div>
      <p className="history-readout" aria-live={cursor === null ? 'off' : 'polite'}>
        <span className="readout-time">{active === 0 ? 'Başlangıç' : `${active}. dk`}</span>
        <span><i className="key co2" />{formatNumber(base.co2_ppm)} ppm{hasChanges && ` → ${formatNumber(alt.co2_ppm)} ppm`}</span>
        <span><i className="key temp" />{formatNumber(base.temperature_c, 1)} °C{hasChanges && ` → ${formatNumber(alt.temperature_c, 1)} °C`}</span>
        {cursor !== null && <button type="button" className="readout-reset" onClick={() => setCursor(null)}>Süre sonu</button>}
      </p>
      <div ref={ref} className="history-plot" tabIndex={0} role="group" onKeyDown={onKey}
        aria-label={`${minutes} dakikalık tahmin grafiği. Sol ve sağ ok tuşlarıyla dakikalar arasında gezinin; Page Up ve Page Down beşer dakika atlar.`}>
        <svg width={width} height={height} viewBox={`0 0 ${width} ${height}`} aria-hidden="true"
          onPointerMove={onPointer} onPointerDown={onPointer} onPointerLeave={() => setCursor(null)}>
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
          <path d={path(baseline, 'co2_ppm', yCo2)} className="line co2" />
          {hasChanges && <path d={path(variant, 'co2_ppm', yCo2)} className="line co2 variant" />}

          <rect x={left} width={right - left} y={yTemp(comfortMax)} height={yTemp(comfortMin) - yTemp(comfortMax)} className="comfort-band" />
          {ticks(tLow, tHigh, tStep).map((v) => (
            <g key={`t${v}`}>
              <line x1={left} x2={right} y1={yTemp(v)} y2={yTemp(v)} className="grid" />
              <text x={left - 8} y={yTemp(v) + 4} textAnchor="end" className="axis">{formatNumber(v)}</text>
            </g>
          ))}
          <text x={4} y={tempPanel.top - 12} className="panel-unit">Sıcaklık · °C</text>
          <path d={path(baseline, 'temperature_c', yTemp)} className="line temp" />
          {hasChanges && <path d={path(variant, 'temperature_c', yTemp)} className="line temp variant" />}

          {timeTicks.map((m) => (
            <text key={m} x={x(m)} y={height - 8} textAnchor={m === 0 ? 'start' : m === minutes ? 'end' : 'middle'} className="axis">{tickLabel(m)}</text>
          ))}

          <g className="cursor" transform={`translate(${x(active)} 0)`}>
            <line y1={co2Panel.top} y2={tempPanel.bottom} />
            <circle cy={yCo2(base.co2_ppm)} r="5" className="co2" />
            <circle cy={yTemp(base.temperature_c)} r="4.5" className="temp" />
            {hasChanges && <circle cy={yCo2(alt.co2_ppm)} r="4" className="co2 variant" />}
            {hasChanges && <circle cy={yTemp(alt.temperature_c)} r="4" className="temp variant" />}
          </g>
        </svg>
      </div>
      <ul className="history-legend">
        <li><i className="key solid" />Değişiklik yok</li>
        {hasChanges && <li><i className="key dash" />Senaryo</li>}
        <li><i className="key ref" />{LIMITS.co2Ppm.compliance} ppm uyum / {LIMITS.co2Ppm.alert} ppm alarm eşiği</li>
        <li><i className="key band" />Konfor bandı {comfortMin}–{comfortMax} °C</li>
      </ul>
      {!hasChanges && <p className="sim-hint">Senaryoda değişiklik seçilmedi; yalnız "Değişiklik yok" çizgisi gösteriliyor.</p>}
    </section>
  )
}

function niceStep(raw: number) {
  const steps = [50, 100, 200, 250, 500, 1000, 2000]
  return steps.find((step) => step >= raw) ?? 2000
}

function ticks(low: number, high: number, step: number) {
  const values: number[] = []
  for (let v = low; v <= high + step / 1000; v += step) values.push(Number(v.toFixed(2)))
  return values
}
