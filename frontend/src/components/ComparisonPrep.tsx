import { pageHref } from '../app/router'
import { findScenario } from '../config/scenarios'
import type { FloorReadings } from '../hooks/useFloor'
import { t, type TextKey } from '../i18n'
import { formatDateTime, formatDuration, formatPct } from '../lib/format'
import { latestRun, runSeconds, scenarioProgress } from '../lib/runs'
import type { Run } from '../types/dashboard'

/**
 * The demonstration in three steps (UR-CN-04): a baseline run, a twin run of the
 * same scenario, then the Reports page that compares them (UR-UX-06).
 */
export function ComparisonPrep({ runs, scenarioId, floor }: { runs: Run[]; scenarioId: string; floor: FloorReadings }) {
  const baseline = latestRun(runs, 'baseline', scenarioId)
  const twin = latestRun(runs, 'twin', scenarioId)
  const scenario = findScenario(scenarioId)
  const ready = baseline?.state === 'finished' && twin?.state === 'finished'
  // How much of the week the newest twin run simulated; known while the floor shows that run.
  const covered = twin?.state === 'finished' && scenario && floor.runId === twin.run_id && floor.simulatedAt
    ? scenarioProgress(scenario, floor.simulatedAt) : null

  return (
    <section className="card" aria-labelledby="flow-title">
      <h2 id="flow-title" className="panel-title">{t('flow.title')}</h2>
      <p className="muted">{t('flow.lead')}</p>
      <ol className="flow">
        <Step title={t('flow.baseline')} run={baseline} />
        <Step title={t('flow.twin')} run={twin}
          warning={covered !== null && covered < 0.999 ? t('flow.partial', { pct: formatPct(covered, 1) }) : null} />
        <li className={`flow-step${ready ? ' done' : ''}`}>
          <span className="flow-mark" aria-hidden="true" />
          <div>
            <b>{t('flow.compare')}</b>
            {ready
              ? <p><a className="btn" href={pageHref('comparison')}>{t('flow.open')}</a></p>
              : <p className="muted">{t('flow.wait')}</p>}
          </div>
        </li>
      </ol>
      <p className="field-note">{t('flow.log')}</p>
    </section>
  )
}

function Step({ title, run, warning = null }: { title: string; run: Run | null; warning?: string | null }) {
  const seconds = run ? runSeconds(run) : null
  return (
    <li className={`flow-step${run?.state === 'finished' ? ' done' : ''}`}>
      <span className="flow-mark" aria-hidden="true" />
      <div>
        <b>{title}</b>
        {!run ? <p className="muted">{t('flow.none')}</p> : (
          <p>
            <span className={`tag run-${run.state}`}>{t(`runState.${run.state}` as TextKey)}</span>{' '}
            {run.state === 'finished' && (
              <span className="muted">{t('flow.done', { time: formatDateTime(run.ended_at), duration: seconds === null ? '—' : formatDuration(seconds) })}</span>
            )}
          </p>
        )}
        {warning && <p className="flow-warning">{warning}</p>}
      </div>
    </li>
  )
}
