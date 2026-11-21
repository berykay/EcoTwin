import { useState } from 'react'
import { can, useFloorData, useRole, useTwinFeedData } from '../app/contexts'
import { ComparisonPrep } from '../components/ComparisonPrep'
import { FloorPlan } from '../components/FloorPlan'
import { RunMonitor } from '../components/RunMonitor'
import { RunStartForm } from '../components/RunStartForm'
import { RunsTable } from '../components/RunsTable'
import { StepCycle } from '../components/StepCycle'
import { SCENARIOS } from '../config/scenarios'
import { usePolling } from '../hooks/usePolling'
import { t, type TextKey } from '../i18n'
import { formatNumber } from '../lib/format'
import { ApiError } from '../lib/api'
import { activeRun } from '../lib/runs'
import { fastForwardRun, getTwinStatus, pauseRun, resumeRun, startRun, stopRun } from '../services/dashboardApi'
import type { Run, RunType } from '../types/dashboard'

// Demo / Evaluation: the simulated floor, not the twin a building would use.
// Start, stop, pause, resume and fast-forward (POST /api/runs, /api/runs/{id}/...), the run as it goes
// (GET /api/floor, GET /api/twin/status), the simulated floor and the way to the comparison.

// A 409 means something else for each action, so each one names its own text.
function failure(error: unknown, conflict: TextKey) {
  if (!(error instanceof ApiError)) return t('demo.unreachable')
  if (error.status === 401) return t('auth.required')
  if (error.status === 403) return t('auth.forbidden')
  if (error.status === 409) return t(conflict)
  if (error.status === 404) return t('demo.noScenario')
  return t('demo.failed', { status: error.status })
}

export function DemoPage() {
  const { role } = useRole()
  const floor = useFloorData()
  const { runs } = useTwinFeedData()
  const status = usePolling(getTwinStatus, 2000)
  const [scenarioId, setScenarioId] = useState(SCENARIOS[0].id)
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null)
  const [busy, setBusy] = useState(false)
  const allowed = can.controlRuns(role)
  const active = activeRun(runs)

  const act = async (request: () => Promise<string>, conflict: TextKey) => {
    setBusy(true)
    try {
      setMessage({ ok: true, text: await request() })
    } catch (error) {
      setMessage({ ok: false, text: failure(error, conflict) })
    } finally {
      setBusy(false)
    }
  }

  const start = (body: { scenario_id: string; run_type: RunType; speed_up: number }) =>
    void act(async () => t('demo.started', { run: (await startRun(body)).run_id }), 'demo.conflict')

  const stop = (run: Run) =>
    void act(async () => {
      await stopRun(run.run_id)
      return t('demo.stopRequested')
    }, 'demo.stopConflict')

  const twin = status.data
  return (
    <div className="page">
      <h1 className="page-title">{t('demo.title')}</h1>
      <p className="page-lead">{t('demo.lead')}</p>

      <RunMonitor run={active ?? runs[0] ?? null} floor={floor} twin={twin} allowed={allowed} busy={busy}
        onStop={stop} message={message}
        onPause={(run) => void act(async () => { await pauseRun(run.run_id); return t('demo.pauseRequested') },
          'demo.controlConflict')}
        onResume={(run) => void act(async () => { await resumeRun(run.run_id); return t('demo.resumeRequested') },
          'demo.controlConflict')}
        onForward={(run, minutes) => void act(async () => {
          await fastForwardRun(run.run_id, minutes)
          return t('demo.forwardRequested', { minutes: formatNumber(minutes) })
        }, 'demo.forwardConflict')} />

      <section className="card floor-card" aria-labelledby="sim-floor-title">
        <h2 id="sim-floor-title" className="panel-title">{t('demo.floor')}</h2>
        <p className="muted">{t('demo.floorLead')}</p>
        <FloorPlan readings={floor.rooms} />
      </section>

      <div className="two-col">
        <RunStartForm scenarioId={scenarioId} onScenario={setScenarioId} allowed={allowed} busy={busy}
          blocked={active !== null} onStart={start} />
        <ComparisonPrep runs={runs} scenarioId={scenarioId} floor={floor} />
      </div>

      <section className="card" aria-labelledby="runs-title">
        <h2 id="runs-title" className="panel-title">{t('reports.runs')}</h2>
        <RunsTable runs={runs} />
      </section>

      <details className="card details">
        <summary>{t('demo.status')}</summary>
        {!twin ? <p className="muted">{status.status === 'loading' ? t('common.loading') : t('demo.statusMissing')}</p> : (
          <>
            <StepCycle twin={twin} speed={active?.run_type === 'twin' ? active.speed_up : null} />
            <dl className="facts">
              <div><dt>{t('demo.active')}</dt><dd className="mono">{twin.active_run ?? '—'}</dd></div>
              <div><dt>{t('demo.lastStep')}</dt><dd>{twin.last_step === null ? '—' : formatNumber(twin.last_step)}</dd></div>
              <div><dt>{t('demo.pending')}</dt><dd>{twin.pending_commands}</dd></div>
              <div>
                <dt>{t('demo.stepMedian')}</dt>
                <dd>{twin.step_ms_median === null ? '—' : `${formatNumber(twin.step_ms_median, 1)} / ${formatNumber(twin.step_ms_p95 ?? 0, 1)} ms`}</dd>
              </div>
              <div><dt>{t('demo.queue')}</dt><dd>{twin.queue}</dd></div>
              <div><dt>{t('demo.dropped')}</dt><dd>{twin.dropped_messages}</dd></div>
            </dl>
          </>
        )}
      </details>
    </div>
  )
}
