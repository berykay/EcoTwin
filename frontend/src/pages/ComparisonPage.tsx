import { useState } from 'react'
import { useTwinFeedData } from '../app/contexts'
import { RunsTable } from '../components/RunsTable'
import { usePolling } from '../hooks/usePolling'
import { t } from '../i18n'
import { formatDateTime, formatDayClock, formatNumber } from '../lib/format'
import { roomNameById } from '../lib/rooms'
import { compareRuns } from '../services/dashboardApi'
import type { Run } from '../types/dashboard'

/** URD targets: comfort in 80 % (UR-PF-02), CO2 and PM2.5 in 90 % (UR-PF-03, UR-PF-04) of Occupied Minutes. */
const COMFORT_TARGET = 80
const AIR_TARGET = 90

const finished = (runs: Run[], type: Run['run_type']) => runs.filter((run) => run.run_type === type && run.state === 'finished')

const pct = (value: number | null) => (value === null ? '—' : `${formatNumber(value, 1)} %`)

function Cell({ value, target }: { value: number | null; target: number }) {
  return <td className={`num${value !== null && value < target ? ' below-target' : ''}`}>{pct(value)}</td>
}

/** UR-UX-06, use case XII: a twin run and a baseline run side by side (GET /api/runs/compare). */
export function ComparisonPage() {
  const { runs } = useTwinFeedData()
  const twins = finished(runs, 'twin')
  const [twinId, setTwinId] = useState<string | null>(null)
  const [baselineId, setBaselineId] = useState<string | null>(null)
  // The newest finished twin run that has a finished baseline run of its scenario, unless one is chosen.
  const twin = twins.find((run) => run.run_id === twinId)
    ?? twins.find((run) => finished(runs, 'baseline').some((b) => b.scenario_id === run.scenario_id)) ?? null
  const baselines = finished(runs, 'baseline').filter((run) => run.scenario_id === twin?.scenario_id)
  const baseline = baselines.find((run) => run.run_id === baselineId) ?? baselines[0] ?? null
  const key = twin && baseline ? `${twin.run_id}|${baseline.run_id}` : ''
  const result = usePolling((signal) => (twin && baseline ? compareRuns(twin.run_id, baseline.run_id, signal)
    : Promise.reject(new Error('no pair'))), 0, key)
  const data = key ? result.data : null
  const tradeoff = data && (data.energy_kwh.saving_pct ?? 0) > 0 && data.rooms.some((room) =>
    room.comfort_compliance_pct.twin !== null && room.comfort_compliance_pct.baseline !== null
    && room.comfort_compliance_pct.twin < room.comfort_compliance_pct.baseline)

  return (
    <div className="page">
      <h1 className="page-title">{t('reports.title')}</h1>
      <p className="page-lead">{t('reports.lead')}</p>

      <section className="card" aria-labelledby="pair-title">
        <h2 id="pair-title" className="panel-title">{t('reports.pair')}</h2>
        {!twin ? (
          <p className="muted">{t('reports.needPair')}</p>
        ) : (
          <>
            <div className="pair-pick">
              <label className="field">
                <span>{t('reports.twinRun')}</span>
                <select value={twin.run_id} onChange={(event) => setTwinId(event.target.value)}>
                  {twins.map((run) => <option key={run.run_id} value={run.run_id}>{runLabel(run)}</option>)}
                </select>
              </label>
              {baseline && (
                <label className="field">
                  <span>{t('reports.baselineRun')}</span>
                  <select value={baseline.run_id} onChange={(event) => setBaselineId(event.target.value)}>
                    {baselines.map((run) => <option key={run.run_id} value={run.run_id}>{runLabel(run)}</option>)}
                  </select>
                </label>
              )}
            </div>
            {!baseline && <p className="notice">{t('reports.noBaseline')}</p>}
            {key && result.status === 'loading' && <p className="muted">{t('reports.computing')}</p>}
            {key && result.status === 'missing' && <p className="notice">{t('reports.noLog')}</p>}
            {key && (result.status === 'error' || result.status === 'offline') && !data && <p className="notice bad">{t('reports.failed')}</p>}
            {data && (
              <>
                <p className="muted">
                  {t('reports.span', { from: formatDayClock(data.simulated_from), to: formatDayClock(data.simulated_to),
                                       steps: formatNumber(data.steps_compared) })}
                  {data.steps_skipped > 0 && ` ${t('reports.skipped', { steps: formatNumber(data.steps_skipped) })}`}
                </p>
                <dl className="kpis">
                  <div className="kpi"><dt>{t('reports.energy')} · {t('reports.twin')}</dt><dd>{formatNumber(data.energy_kwh.twin, 1)} kWh</dd></div>
                  <div className="kpi"><dt>{t('reports.energy')} · {t('reports.baseline')}</dt><dd>{formatNumber(data.energy_kwh.baseline, 1)} kWh</dd></div>
                  <div className="kpi"><dt>{t('reports.saving')}</dt><dd>{data.energy_kwh.saving_pct === null ? '—' : `${formatNumber(data.energy_kwh.saving_pct, 1)} %`}</dd></div>
                </dl>
                {tradeoff && <p className="notice">{t('reports.tradeoff')}</p>}
                {data.rooms.every((room) => room.occupied_minutes === 0) && <p className="notice">{t('reports.noOccupancy')}</p>}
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
                          <Cell value={room.comfort_compliance_pct.twin} target={COMFORT_TARGET} />
                          <Cell value={room.comfort_compliance_pct.baseline} target={COMFORT_TARGET} />
                          <Cell value={room.air_quality_compliance_pct.twin} target={AIR_TARGET} />
                          <Cell value={room.air_quality_compliance_pct.baseline} target={AIR_TARGET} />
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                <p className="field-note">{t('reports.targets', { comfort: COMFORT_TARGET, air: AIR_TARGET })}</p>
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

function runLabel(run: Run) {
  return `${run.run_id} · ${formatDateTime(run.ended_at)}`
}
