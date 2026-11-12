import { useState, type FormEvent } from 'react'
import { can, useRole, useTwinFeedData } from '../app/contexts'
import { RunsTable } from '../components/RunsTable'
import { usePolling } from '../hooks/usePolling'
import { t, type TextKey } from '../i18n'
import { formatNumber } from '../lib/format'
import { ApiError } from '../services/demoApi'
import { getTwinStatus, startRun, stopRun } from '../services/dashboardApi'
import type { RunType } from '../types/dashboard'

// Demo / Evaluation: the simulated floor, not the twin a building would use.
// For now only start, stop and speed (POST /api/runs, POST /api/runs/{id}/stop).

const SCENARIOS = ['mock-w46']
const SPEEDS = [1, 10, 60, 120, 300, 600]

function failure(error: unknown) {
  if (!(error instanceof ApiError)) return t('demo.unreachable')
  if (error.status === 409) return t('demo.conflict')
  if (error.status === 404) return t('demo.noScenario')
  return t('demo.failed', { status: error.status })
}

export function DemoPage() {
  const { role } = useRole()
  const { runs } = useTwinFeedData()
  const status = usePolling(getTwinStatus, 2000)
  const [scenario, setScenario] = useState(SCENARIOS[0])
  const [runType, setRunType] = useState<RunType>('twin')
  const [speed, setSpeed] = useState(600)
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null)
  const [busy, setBusy] = useState(false)
  const allowed = can.controlRuns(role)
  const active = runs.filter((run) => run.state === 'running' || run.state === 'requested')

  const act = async (request: () => Promise<string>) => {
    setBusy(true)
    try {
      setMessage({ ok: true, text: await request() })
    } catch (error) {
      setMessage({ ok: false, text: failure(error) })
    } finally {
      setBusy(false)
    }
  }

  const start = (event: FormEvent) => {
    event.preventDefault()
    void act(async () => t('demo.started', { run: (await startRun({ scenario_id: scenario, run_type: runType, speed_up: speed })).run_id }))
  }

  const twin = status.data
  return (
    <div className="page">
      <h1 className="page-title">{t('demo.title')}</h1>
      <p className="page-lead">{t('demo.lead')}</p>

      <div className="two-col">
        <form className="card demo-form" onSubmit={start}>
          <h2 className="panel-title">{t('demo.run')}</h2>
          {!allowed && <p className="notice">{t('demo.operatorOnly')}</p>}
          <fieldset disabled={!allowed || busy}>
            <label className="field">
              <span>{t('demo.scenario')}</span>
              <select value={scenario} onChange={(event) => setScenario(event.target.value)}>
                {SCENARIOS.map((item) => <option key={item} value={item}>{item}</option>)}
              </select>
            </label>
            <div className="field">
              <span>{t('demo.type')}</span>
              <div className="segmented" role="group" aria-label={t('demo.type')}>
                {(['twin', 'baseline'] as const).map((type) => (
                  <button key={type} type="button" aria-pressed={runType === type} onClick={() => setRunType(type)}>
                    {t(`runType.${type}` as TextKey)}
                  </button>
                ))}
              </div>
            </div>
            <div className="field">
              <span>{t('demo.speed')}</span>
              <div className="segmented" role="group" aria-label={t('demo.speed')}>
                {SPEEDS.map((value) => (
                  <button key={value} type="button" aria-pressed={speed === value} onClick={() => setSpeed(value)}>{value}×</button>
                ))}
              </div>
            </div>
            <div className="form-row">
              <button type="submit" className="btn primary">{t('demo.start')}</button>
            </div>
          </fieldset>
          {message && <p className={message.ok ? 'form-ok' : 'form-error'} role="status">{message.text}</p>}
          <p className="muted">{t('demo.notYet')}</p>
        </form>

        <section className="card" aria-labelledby="active-run-title">
          <h2 id="active-run-title" className="panel-title">{t('demo.active')}</h2>
          {active.length === 0 ? <p className="muted">{t('demo.none')}</p> : (
            <ul className="active-runs">
              {active.map((run) => (
                <li key={run.run_id}>
                  <div>
                    <p className="mono">{run.run_id}</p>
                    <p className="muted">{t(`runType.${run.run_type}` as TextKey)} · {run.scenario_id} · {run.speed_up}× · {t(`runState.${run.state}` as TextKey)}</p>
                  </div>
                  <button type="button" className="btn danger" disabled={!allowed || busy}
                    onClick={() => void act(async () => { await stopRun(run.run_id); return t('demo.stopRequested') })}>
                    {t('demo.stop')}
                  </button>
                </li>
              ))}
            </ul>
          )}

          <h2 className="panel-title section-gap">{t('demo.status')}</h2>
          {!twin ? <p className="muted">{status.status === 'loading' ? t('common.loading') : t('demo.statusMissing')}</p> : (
            <>
              {twin.degraded && <p className="notice bad" role="alert">{t('demo.degraded')}</p>}
              <dl className="facts">
                <div><dt>{t('demo.active')}</dt><dd className="mono">{twin.active_run ?? '—'}</dd></div>
                <div><dt>{t('demo.lastStep')}</dt><dd>{twin.last_step ?? '—'}</dd></div>
                <div><dt>{t('demo.pending')}</dt><dd>{twin.pending_commands}</dd></div>
                <div>
                  <dt>{t('demo.stepMedian')}</dt>
                  <dd>{twin.step_ms_median === null ? '—' : `${formatNumber(twin.step_ms_median, 1)} / ${formatNumber(twin.step_ms_p95 ?? 0, 1)} ms`}</dd>
                </div>
              </dl>
            </>
          )}
        </section>
      </div>

      <section className="card" aria-labelledby="runs-title">
        <h2 id="runs-title" className="panel-title">{t('reports.runs')}</h2>
        <RunsTable runs={runs} />
      </section>
    </div>
  )
}
