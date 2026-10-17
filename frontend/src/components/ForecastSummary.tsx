import { LIMITS } from '../config/limits'
import { formatNumber, formatSigned } from '../lib/format'
import type { ForecastResponse, ForecastSummary as Summary } from '../types/simulation'

type Row = { label: string; cell: (s: Summary) => string; diff: (a: Summary, b: Summary) => string }

const delta = (pick: (s: Summary) => number, digits = 0) => (a: Summary, b: Summary) => formatSigned(pick(b) - pick(a), digits)
const range = (s: Summary) => `${formatNumber(s.min_temperature_c, 1)} – ${formatNumber(s.max_temperature_c, 1)}`

const ROWS: Row[] = [
  { label: 'En yüksek CO₂ (ppm)', cell: (s) => formatNumber(s.max_co2_ppm), diff: delta((s) => s.max_co2_ppm) },
  { label: 'Bitişte CO₂ (ppm)', cell: (s) => formatNumber(s.end_co2_ppm), diff: delta((s) => s.end_co2_ppm) },
  { label: `${LIMITS.co2Ppm.compliance} ppm üstünde (dk)`, cell: (s) => formatNumber(s.minutes_above_co2_compliance), diff: delta((s) => s.minutes_above_co2_compliance) },
  { label: `${LIMITS.co2Ppm.alert} ppm üstünde (dk)`, cell: (s) => formatNumber(s.minutes_above_co2_alert), diff: delta((s) => s.minutes_above_co2_alert) },
  {
    label: 'Sıcaklık aralığı (°C)',
    cell: range,
    diff: (a, b) => `${formatSigned(b.min_temperature_c - a.min_temperature_c, 1)} / ${formatSigned(b.max_temperature_c - a.max_temperature_c, 1)}`,
  },
  { label: 'Konfor dışında (dk)', cell: (s) => formatNumber(s.minutes_outside_comfort), diff: delta((s) => s.minutes_outside_comfort) },
]

export function ForecastSummary({ result, hasChanges }: { result: ForecastResponse; hasChanges: boolean }) {
  const base = result.baseline.summary
  const alt = result.variant.summary
  return (
    <section className="card" aria-labelledby="summary-title">
      <h2 id="summary-title" className="panel-title">Özet</h2>
      <div className="sim-table">
        <table>
          <thead>
            <tr>
              <th scope="col"><span className="sr-only">Ölçüt</span></th>
              <th scope="col">Değişiklik yok</th>
              <th scope="col">Senaryo</th>
              <th scope="col">Fark</th>
            </tr>
          </thead>
          <tbody>
            {ROWS.map((row) => (
              <tr key={row.label}>
                <th scope="row">{row.label}</th>
                <td>{row.cell(base)}</td>
                <td>{hasChanges ? row.cell(alt) : '—'}</td>
                <td>{hasChanges ? row.diff(base, alt) : '—'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="sim-hint">Fark = Senaryo − Değişiklik yok. Dakika sayıları 1. dakikadan süre sonuna kadar sayılır. Sıcaklık farkı: en düşük / en yüksek.</p>
    </section>
  )
}
