import { useState, type FormEvent } from 'react'
import { findScenario, SCENARIOS, shortestRunSeconds } from '../config/scenarios'
import { t } from '../i18n'
import { formatDay, formatDuration, formatNumber } from '../lib/format'
import { scenarioDays, scenarioSteps } from '../lib/runs'
import type { RunType } from '../types/dashboard'

const SPEEDS = [1, 10, 60, 120, 300, 600]

type Props = {
  scenarioId: string
  onScenario: (id: string) => void
  allowed: boolean
  busy: boolean
  /** A run is active: the simulator runs one at a time (IF-06). */
  blocked: boolean
  onStart: (body: { scenario_id: string; run_type: RunType; speed_up: number }) => void
}

/** POST /api/runs: scenario, run type and speed. A baseline run ignores the speed. */
export function RunStartForm({ scenarioId, onScenario, allowed, busy, blocked, onStart }: Props) {
  const [runType, setRunType] = useState<RunType>('twin')
  const [speed, setSpeed] = useState(600)
  const scenario = findScenario(scenarioId)
  const days = scenario ? scenarioDays(scenario) : []

  const submit = (event: FormEvent) => {
    event.preventDefault()
    onStart({ scenario_id: scenarioId, run_type: runType, speed_up: speed })
  }

  return (
    <form className="card demo-form" onSubmit={submit}>
      <h2 className="panel-title">{t('demo.run')}</h2>
      {!allowed && <p className="notice">{t('demo.operatorOnly')}</p>}
      <fieldset disabled={!allowed || busy}>
        <label className="field">
          <span>{t('demo.scenario')}</span>
          <select value={scenarioId} onChange={(event) => onScenario(event.target.value)}>
            {SCENARIOS.map((item) => <option key={item.id} value={item.id}>{item.id}</option>)}
          </select>
          {scenario && (
            <span className="field-note">
              {t('demo.scenarioSpan', {
                from: formatDay(days[0]),
                to: formatDay(days[days.length - 1]),
                days: scenario.days,
                steps: formatNumber(scenarioSteps(scenario)),
              })}
            </span>
          )}
        </label>

        <div className="field">
          <span>{t('demo.type')}</span>
          <div className="choices" role="group" aria-label={t('demo.type')}>
            {(['twin', 'baseline'] as const).map((type) => (
              <button key={type} type="button" className="choice" aria-pressed={runType === type} onClick={() => setRunType(type)}>
                <b>{t(type === 'twin' ? 'demo.twinTitle' : 'demo.baselineTitle')}</b>
                <span>{t(type === 'twin' ? 'demo.twinText' : 'demo.baselineText')}</span>
              </button>
            ))}
          </div>
        </div>

        {runType === 'twin' ? (
          <div className="field">
            <span>{t('demo.speed')}</span>
            <div className="segmented" role="group" aria-label={t('demo.speed')}>
              {SPEEDS.map((value) => (
                <button key={value} type="button" aria-pressed={speed === value} onClick={() => setSpeed(value)}>{value}×</button>
              ))}
            </div>
            {scenario && (
              <span className="field-note">
                {t('demo.weekTime', { time: formatDuration(shortestRunSeconds(scenario, speed)), ms: formatNumber(60_000 / speed) })}
              </span>
            )}
          </div>
        ) : <p className="field-note">{t('demo.baselineSpeed')}</p>}

        <div className="form-row">
          <button type="submit" className="btn primary" disabled={blocked}>{t('demo.start')}</button>
          {blocked && <span className="field-note">{t('demo.busy')}</span>}
        </div>
      </fieldset>
    </form>
  )
}
