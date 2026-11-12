import { useTwinFeedData } from '../app/contexts'
import { RunsTable } from '../components/RunsTable'
import { usePolling } from '../hooks/usePolling'
import { t } from '../i18n'
import { formatNumber } from '../lib/format'
import { roomNameById } from '../lib/rooms'
import { compareRuns } from '../services/dashboardApi'
import type { Run } from '../types/dashboard'

/** The newest finished twin run and the newest finished baseline run of the same scenario. */
function latestPair(runs: Run[]): { twin: Run; baseline: Run } | null {
  for (const twin of runs) {
    if (twin.run_type !== 'twin' || twin.state !== 'finished') continue
    const baseline = runs.find((run) => run.run_type === 'baseline' && run.state === 'finished' && run.scenario_id === twin.scenario_id)
    if (baseline) return { twin, baseline }
  }
  return null
}

const pct = (value: number | null) => (value === null ? '—' : `${formatNumber(value, 1)} %`)

/** UR-UX-06, use case XII: twin and baseline run side by side (GET /api/runs/compare, planned). */
export function ComparisonPage() {
  const { runs } = useTwinFeedData()
  const pair = latestPair(runs)
  const key = pair ? `${pair.twin.run_id}|${pair.baseline.run_id}` : ''
  const result = usePolling((signal) => (pair ? compareRuns(pair.twin.run_id, pair.baseline.run_id, signal) : Promise.reject(new Error('no pair'))), 0, key)
  const data = pair ? result.data : null
  const tradeoff = data && data.energy_kwh.saving_pct > 0 && data.rooms.some((room) =>
    room.comfort_compliance_pct.twin !== null && room.comfort_compliance_pct.baseline !== null
    && room.comfort_compliance_pct.twin < room.comfort_compliance_pct.baseline)

  return (
    <div className="page">
      <h1 className="page-title">{t('reports.title')}</h1>
      <p className="page-lead">{t('reports.lead')}</p>

      <section className="card" aria-labelledby="pair-title">
        <h2 id="pair-title" className="panel-title">{t('reports.pair')}</h2>
        {!pair ? (
          <p className="muted">{t('reports.needPair')}</p>
        ) : (
          <>
            <p className="muted">
              {t('reports.twin')}: <span className="mono">{pair.twin.run_id}</span> · {t('reports.baseline')}: <span className="mono">{pair.baseline.run_id}</span>
            </p>
            {result.status === 'missing' && <p className="notice">{t('reports.missing')}</p>}
            {data && (
              <>
                <dl className="kpis">
                  <div className="kpi"><dt>{t('reports.energy')} · {t('reports.twin')}</dt><dd>{formatNumber(data.energy_kwh.twin, 1)} kWh</dd></div>
                  <div className="kpi"><dt>{t('reports.energy')} · {t('reports.baseline')}</dt><dd>{formatNumber(data.energy_kwh.baseline, 1)} kWh</dd></div>
                  <div className="kpi"><dt>{t('reports.saving')}</dt><dd>{formatNumber(data.energy_kwh.saving_pct, 1)} %</dd></div>
                </dl>
                {tradeoff && <p className="notice">{t('reports.tradeoff')}</p>}
                <div className="table-wrap">
                  <table className="rooms-table">
                    <thead>
                      <tr>
                        <th scope="col" rowSpan={2}>{t('col.room')}</th>
                        <th scope="col" rowSpan={2} className="num">{t('reports.occupiedMinutes')}</th>
                        <th scope="colgroup" colSpan={2}>{t('reports.comfort')}</th>
                        <th scope="colgroup" colSpan={2}>{t('reports.aq')}</th>
                      </tr>
                      <tr>
                        <th scope="col" className="num">{t('reports.twin')}</th>
                        <th scope="col" className="num">{t('reports.baseline')}</th>
                        <th scope="col" className="num">{t('reports.twin')}</th>
                        <th scope="col" className="num">{t('reports.baseline')}</th>
                      </tr>
                    </thead>
                    <tbody>
                      {data.rooms.map((room) => (
                        <tr key={room.room_id}>
                          <th scope="row">{roomNameById(room.room_id)}</th>
                          <td className="num">{formatNumber(room.occupied_minutes)}</td>
                          <td className="num">{pct(room.comfort_compliance_pct.twin)}</td>
                          <td className="num">{pct(room.comfort_compliance_pct.baseline)}</td>
                          <td className="num">{pct(room.air_quality_compliance_pct.twin)}</td>
                          <td className="num">{pct(room.air_quality_compliance_pct.baseline)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </>
            )}
          </>
        )}
      </section>

      <section className="card" aria-labelledby="runs-title">
        <h2 id="runs-title" className="panel-title">{t('reports.runs')}</h2>
        <RunsTable runs={runs} />
      </section>
    </div>
  )
}
