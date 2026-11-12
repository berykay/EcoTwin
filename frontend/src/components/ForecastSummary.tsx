import { LIMITS } from '../config/limits'
import { t } from '../i18n'
import { formatNumber, formatSigned } from '../lib/format'
import type { ForecastResponse, ForecastSummary as Summary } from '../types/simulation'

/** label is a function so it follows the chosen language. */
type Row = { key: string; label: () => string; cell: (s: Summary) => string; diff: (a: Summary, b: Summary) => string }

const delta = (pick: (s: Summary) => number, digits = 0) => (a: Summary, b: Summary) => formatSigned(pick(b) - pick(a), digits)
const range = (s: Summary) => `${formatNumber(s.min_temperature_c, 1)} – ${formatNumber(s.max_temperature_c, 1)}`

const ROWS: Row[] = [
  { key: 'max-co2', label: () => t('wi.rowMaxCo2'), cell: (s) => formatNumber(s.max_co2_ppm), diff: delta((s) => s.max_co2_ppm) },
  { key: 'end-co2', label: () => t('wi.rowEndCo2'), cell: (s) => formatNumber(s.end_co2_ppm), diff: delta((s) => s.end_co2_ppm) },
  { key: 'above-compliance', label: () => t('wi.rowAbove', { ppm: LIMITS.co2Ppm.compliance }), cell: (s) => formatNumber(s.minutes_above_co2_compliance), diff: delta((s) => s.minutes_above_co2_compliance) },
  { key: 'above-alert', label: () => t('wi.rowAbove', { ppm: LIMITS.co2Ppm.alert }), cell: (s) => formatNumber(s.minutes_above_co2_alert), diff: delta((s) => s.minutes_above_co2_alert) },
  {
    key: 'temperature',
    label: () => t('wi.rowTempRange'),
    cell: range,
    diff: (a, b) => `${formatSigned(b.min_temperature_c - a.min_temperature_c, 1)} / ${formatSigned(b.max_temperature_c - a.max_temperature_c, 1)}`,
  },
  { key: 'outside', label: () => t('wi.rowOutside'), cell: (s) => formatNumber(s.minutes_outside_comfort), diff: delta((s) => s.minutes_outside_comfort) },
]

export function ForecastSummary({ result, hasChanges }: { result: ForecastResponse; hasChanges: boolean }) {
  const base = result.baseline.summary
  const alt = result.variant.summary
  return (
    <section className="card" aria-labelledby="summary-title">
      <h2 id="summary-title" className="panel-title">{t('wi.summary')}</h2>
      <div className="sim-table">
        <table>
          <thead>
            <tr>
              <th scope="col"><span className="sr-only">{t('wi.criterion')}</span></th>
              <th scope="col">{t('wi.noChange')}</th>
              <th scope="col">{t('wi.scenario')}</th>
              <th scope="col">{t('wi.diff')}</th>
            </tr>
          </thead>
          <tbody>
            {ROWS.map((row) => (
              <tr key={row.key}>
                <th scope="row">{row.label()}</th>
                <td>{row.cell(base)}</td>
                <td>{hasChanges ? row.cell(alt) : '—'}</td>
                <td>{hasChanges ? row.diff(base, alt) : '—'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="sim-hint">{t('wi.summaryHint')}</p>
    </section>
  )
}
