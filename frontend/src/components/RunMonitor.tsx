import type { CSSProperties, ReactNode } from 'react'
import { findScenario, type ScenarioInfo } from '../config/scenarios'
import type { FloorReadings } from '../hooks/useFloor'
import { useNow } from '../hooks/useNow'
import { t, type TextKey } from '../i18n'
import { formatClock, formatDayClock, formatDuration, formatLongDay, formatNumber, formatPct, formatWeekday } from '../lib/format'
import { isActiveRun, runSeconds, scenarioDays, scenarioEnd, scenarioProgress, scenarioStart, scenarioSteps } from '../lib/runs'
import type { Run, TwinStatus } from '../types/dashboard'

type Props = {
  /** The active run, or the newest run when none is active. */
  run: Run | null
  floor: FloorReadings
  twin: TwinStatus | null
  allowed: boolean
  busy: boolean
  onStop: (run: Run) => void
  onPause: (run: Run) => void
  onResume: (run: Run) => void
  onForward: (run: Run, minutes: number) => void
  message: { ok: boolean; text: string } | null
}

/** Fast-forward choices: the next hour, six hours or day of simulated time. */
const FORWARD: Array<{ minutes: number; label: TextKey }> = [
  { minutes: 60, label: 'monitor.ff1h' }, { minutes: 360, label: 'monitor.ff6h' }, { minutes: 1440, label: 'monitor.ff1d' },
]

/**
 * The run as the Operator follows it: simulated clock, the week so far, real
 * speed and time left. Progress comes from GET /api/floor, which follows the
 * newest twin run; a baseline run reports only its state (contract section 6).
 */
export function RunMonitor({ run, floor, twin, allowed, busy, onStop, onPause, onResume, onForward, message }: Props) {
  const now = useNow()
  const active = run !== null && isActiveRun(run)
  const scenario = findScenario(run?.scenario_id)
  // The floor shows this run only when the ids match (a new run has no reading yet).
  const followed = run !== null && run.run_type === 'twin' && floor.runId === run.run_id && floor.simulatedAt !== null
  const controllable = active && run.run_type === 'twin' && run.state === 'running'
  const paused = controllable && (floor.paused || Boolean(twin?.paused))
  const forwardStep = controllable && twin?.active_run === run.run_id ? twin.fast_forward_until_step : null

  return (
    <section className="card monitor" aria-labelledby="monitor-title">
      <div className="monitor-head">
        <div className="monitor-name">
          <h2 id="monitor-title" className="panel-title">{active ? t('demo.active') : t('monitor.lastRun')}</h2>
          {run && (
            <p>
              <span className="tag">{t(`runType.${run.run_type}` as TextKey)}</span>
              <span className={`tag run-${run.state}`}>{t(`runState.${run.state}` as TextKey)}</span>
              {paused && <span className="tag tag-warn">{t('monitor.paused')}</span>}
              {forwardStep !== null && !paused && (
                <span className="tag tag-wait">
                  {t('monitor.forwarding', { time: scenario ? formatDayClock(new Date(scenarioStart(scenario) + forwardStep * 60_000).toISOString()) : `#${forwardStep}` })}
                </span>
              )}
              <span className="mono">{run.run_id}</span>
            </p>
          )}
        </div>
        {active && (
          <div className="monitor-actions">
            {controllable && (
              <>
                {paused
                  ? <button type="button" className="btn primary" disabled={!allowed || busy} onClick={() => onResume(run)}>{t('monitor.resume')}</button>
                  : <button type="button" className="btn" disabled={!allowed || busy} onClick={() => onPause(run)}>{t('monitor.pause')}</button>}
                {/* A paused run cannot be fast-forwarded (the backend answers 409): resume it first. */}
                <div className="forward" role="group" aria-label={t('monitor.forward')}
                  title={paused ? t('monitor.forwardPaused') : undefined}>
                  <span>{t('monitor.forward')}</span>
                  {FORWARD.map((item) => (
                    <button key={item.minutes} type="button" className="btn" disabled={!allowed || busy || paused}
                      onClick={() => onForward(run, item.minutes)}>{t(item.label)}</button>
                  ))}
                </div>
              </>
            )}
            <button type="button" className="btn danger" disabled={!allowed || busy} onClick={() => onStop(run)}>{t('demo.stop')}</button>
          </div>
        )}
      </div>

      {active && (floor.degraded || twin?.degraded) && <p className="notice bad" role="alert">{t('demo.degraded')}</p>}

      {!run ? <p className="muted">{t('monitor.noRuns')}</p>
        : run.state === 'requested' ? <Waiting text={t('monitor.waiting')} />
        : active && run.run_type === 'baseline' ? (
          <>
            <p className="monitor-text">{t('monitor.baseline')}</p>
            <div className="busy-bar" aria-hidden="true" />
            <dl className="monitor-facts">
              <Fact label={t('monitor.elapsed')} value={formatDuration(runSeconds(run, now) ?? 0)} />
            </dl>
          </>
        )
        : active && !followed ? <Waiting text={t('monitor.firstStep')} />
        : active ? (
          <LiveRun run={run} floor={floor} scenario={scenario} pending={twin?.pending_commands ?? null} now={now} paused={paused} />
        )
        : <LastRun run={run} floor={followed ? floor : null} scenario={scenario} />}

      {controllable && <p className="monitor-note">{t(paused ? 'monitor.forwardPaused' : 'monitor.controlsNote')}</p>}
      {message && <p className={message.ok ? 'form-ok' : 'form-error'} role="status">{message.text}</p>}
    </section>
  )
}

function LiveRun({ run, floor, scenario, pending, now, paused }: {
  run: Run; floor: FloorReadings; scenario: ScenarioInfo | undefined; pending: number | null; now: number; paused: boolean
}) {
  const simulatedAt = floor.simulatedAt as string
  const speed = floor.measuredSpeed
  const progress = scenario ? scenarioProgress(scenario, simulatedAt) : null
  const left = scenario && speed && !paused ? (scenarioEnd(scenario) - Date.parse(simulatedAt)) / speed / 1000 : null
  const link = floor.offline ? 'offline' : floor.degraded ? 'degraded' : floor.live ? 'live' : 'waiting'
  const linkText = {
    live: t('monitor.linkLive'), degraded: t('monitor.linkDegraded'), offline: t('monitor.linkOffline'), waiting: t('monitor.linkWaiting'),
  }[link]

  return (
    <>
      <div className="monitor-body">
        <div className="sim-clock">
          <span className="sim-clock-label">{t('monitor.simTime')}</span>
          <span className="sim-clock-time">{formatClock(simulatedAt)}</span>
          <span className="sim-clock-day">{formatLongDay(simulatedAt)}</span>
        </div>
        <dl className="monitor-facts">
          {scenario && progress !== null && (
            <Fact label={t('monitor.progress')} value={formatPct(progress, 1)}
              note={floor.step === null ? undefined : t('monitor.step', { step: formatNumber(floor.step + 1), total: formatNumber(scenarioSteps(scenario)) })} />
          )}
          <Fact label={t('monitor.speed')}
            value={paused ? t('monitor.paused') : speed === null ? t('monitor.measuring') : `${formatNumber(speed)}×`}
            note={t('monitor.requested', { speed: run.speed_up })} />
          <Fact label={t('monitor.remaining')} value={left === null ? '—' : `≈ ${formatDuration(left)}`} />
          <Fact label={t('monitor.elapsed')} value={formatDuration(runSeconds(run, now) ?? 0)} />
          <Fact label={t('monitor.link')} value={<span className={`link-state ${link}`}>{linkText}</span>} />
          <Fact label={t('demo.pending')} value={pending === null ? '—' : formatNumber(pending)} />
        </dl>
      </div>
      {scenario && progress !== null && <WeekTimeline scenario={scenario} progress={progress} />}
    </>
  )
}

function LastRun({ run, floor, scenario }: { run: Run; floor: FloorReadings | null; scenario: ScenarioInfo | undefined }) {
  const seconds = runSeconds(run)
  const progress = floor && scenario ? scenarioProgress(scenario, floor.simulatedAt as string) : null
  return (
    <>
      <dl className="monitor-facts">
        <Fact label={t('monitor.duration')} value={seconds === null ? '—' : formatDuration(seconds)} />
        <Fact label={t('run.speed')} value={run.run_type === 'twin' ? `${run.speed_up}×` : '—'} />
        {floor && scenario && progress !== null && (
          <Fact label={t('monitor.covered')}
            value={`${formatDayClock(scenario.start)} → ${formatDayClock(floor.simulatedAt as string)}`}
            note={formatPct(progress, 1)} />
        )}
      </dl>
      {scenario && progress !== null && <WeekTimeline scenario={scenario} progress={progress} />}
      <p className="muted">{t('monitor.idle')}</p>
    </>
  )
}

/** The scenario's days side by side; the filled part is simulated, weekends are shaded. */
export function WeekTimeline({ scenario, progress }: { scenario: ScenarioInfo; progress: number }) {
  return (
    <div className="week" role="progressbar" aria-label={t('monitor.week')}
      aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(progress * 100)}
      style={{ '--days': scenario.days } as CSSProperties}>
      <span className="week-fill" style={{ width: `${progress * 100}%` }} />
      {scenarioDays(scenario).map((day) => {
        const noon = `${day}T12:00:00`
        const weekday = new Date(noon).getDay()
        return <span key={day} className={`week-day${weekday === 0 || weekday === 6 ? ' weekend' : ''}`}>{formatWeekday(noon)}</span>
      })}
    </div>
  )
}

function Fact({ label, value, note }: { label: string; value: ReactNode; note?: string }) {
  return (
    <div>
      <dt>{label}</dt>
      <dd>{value}{note && <small>{note}</small>}</dd>
    </div>
  )
}

function Waiting({ text }: { text: string }) {
  return (
    <>
      <p className="monitor-text">{text}</p>
      <div className="busy-bar" aria-hidden="true" />
    </>
  )
}
