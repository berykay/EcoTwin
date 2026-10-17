import type { CSSProperties } from 'react'
import type { FeedState } from '../hooks/useDemoTwin'
import { formatNumber, formatSigned } from '../lib/format'
import { CO2_BANDS, CO2_SCALE, co2Band, co2Position, ratePerMinute } from '../lib/readings'
import type { Telemetry } from '../types/demo'

type Props = { latest: Telemetry | null; samples: Telemetry[]; feed: FeedState }

export function ReadingsPanel({ latest, samples, feed }: Props) {
  const live = feed === 'live' && latest !== null
  const co2Rate = live ? ratePerMinute(samples, (s) => s.co2_ppm) : null
  const temperatureRate = live ? ratePerMinute(samples, (s) => s.temperature_c) : null
  const band = latest ? co2Band(latest.co2_ppm) : null
  const marker = { '--pos': latest ? co2Position(latest.co2_ppm) : 0 } as CSSProperties
  const ticks = [CO2_BANDS[0].upTo, CO2_BANDS[1].upTo]

  return (
    <section className={`readings ${live ? '' : 'dim'}`} aria-labelledby="readings-title">
      <h2 id="readings-title" className="panel-title">
        Ölçümler {!live && latest && <span className="muted-tag">son bilinen</span>}
      </h2>

      <div className="reading">
        <div className="reading-head">
          <span>CO₂ <span className="reading-sub">oda ortalaması</span></span>
          {live && band && <span className={`band-chip band-${band.key}`}>{band.label}</span>}
        </div>
        <p className="reading-value">
          <span>{latest ? formatNumber(latest.co2_ppm) : '—'}</span><small>ppm</small>
        </p>
        <Trend value={co2Rate} live={live} digits={0} unit={'ppm/dk'} />
        <div className="co2-scale" style={marker} aria-hidden="true">
          <div className="co2-scale-track">
            {CO2_BANDS.map((b, index) => {
              const from = index === 0 ? CO2_SCALE.min : CO2_BANDS[index - 1].upTo
              const to = Math.min(b.upTo, CO2_SCALE.max)
              return <span key={b.key} className={`band-${b.key}`} style={{ flexGrow: to - from }} />
            })}
          </div>
          {latest && <span className="co2-scale-marker" />}
          <div className="co2-scale-ticks">
            <span>{CO2_SCALE.min}</span>
            {ticks.map((tick) => <span key={tick} style={{ left: `${co2Position(tick) * 100}%` }}>{tick}</span>)}
            <span>{CO2_SCALE.max}+</span>
          </div>
        </div>
      </div>

      <div className="reading">
        <div className="reading-head"><span>Sıcaklık</span></div>
        <p className="reading-value">
          <span>{latest ? formatNumber(latest.temperature_c, 1) : '—'}</span><small>°C</small>
        </p>
        <Trend value={temperatureRate === null ? null : temperatureRate * 10} live={live} digits={1} unit={'°C / 10 dk'} />
      </div>
    </section>
  )
}

function Trend({ value, live, digits, unit }: { value: number | null; live: boolean; digits: number; unit: string }) {
  if (value === null) return <p className="trend">{live ? 'Eğilim için en az iki ölçüm gerekir' : 'Canlı veri yokken eğilim gösterilmez'}</p>
  const rounded = Number(value.toFixed(digits))
  const direction = rounded > 0 ? 'up' : rounded < 0 ? 'down' : 'flat'
  return (
    <p className={`trend ${direction}`}>
      <span aria-hidden="true">{direction === 'up' ? '↗' : direction === 'down' ? '↘' : '→'}</span>
      <span>{formatSigned(value, digits)} {unit}</span>
      <span className="sr-only">, {direction === 'up' ? 'artıyor' : direction === 'down' ? 'azalıyor' : 'sabit'}</span>
    </p>
  )
}
