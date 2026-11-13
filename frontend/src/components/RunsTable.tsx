import { t, type TextKey } from '../i18n'
import { formatDateTime, formatDuration } from '../lib/format'
import { isActiveRun, runSeconds } from '../lib/runs'
import type { Run } from '../types/dashboard'

/** GET /api/runs, newest first. Start, end and duration are wall-clock times. */
export function RunsTable({ runs, limit = 10 }: { runs: Run[]; limit?: number }) {
  if (runs.length === 0) return <p className="muted">{t('reports.noRuns')}</p>
  return (
    <div className="table-wrap">
      <table className="rooms-table">
        <thead>
          <tr>
            <th scope="col">{t('run.id')}</th>
            <th scope="col">{t('run.type')}</th>
            <th scope="col">{t('run.scenario')}</th>
            <th scope="col">{t('run.state')}</th>
            <th scope="col" className="num">{t('run.speed')}</th>
            <th scope="col">{t('run.started')}</th>
            <th scope="col">{t('run.ended')}</th>
            <th scope="col" className="num">{t('run.duration')}</th>
          </tr>
        </thead>
        <tbody>
          {runs.slice(0, limit).map((run) => {
            const seconds = runSeconds(run)
            return (
              <tr key={run.run_id} className={isActiveRun(run) ? 'row-active' : undefined}>
                <th scope="row" className="mono">{run.run_id}</th>
                <td>{t(`runType.${run.run_type}` as TextKey)}</td>
                <td>{run.scenario_id}</td>
                <td><span className={`tag run-${run.state}`}>{t(`runState.${run.state}` as TextKey)}</span></td>
                <td className="num">{run.speed_up}×</td>
                <td>{formatDateTime(run.started_at)}</td>
                <td>{formatDateTime(run.ended_at)}</td>
                <td className="num">{seconds === null ? '—' : formatDuration(seconds)}</td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}
