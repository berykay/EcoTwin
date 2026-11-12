import { useCallback, useEffect, useRef, useState } from 'react'
import { useFloorData } from '../app/contexts'
import { ForecastChart } from '../components/ForecastChart'
import { ForecastSummary } from '../components/ForecastSummary'
import { SimulationControls } from '../components/SimulationControls'
import { t } from '../i18n'
import { formatNumber } from '../lib/format'
import { buildRequest, initialForm, type LiveStart, type SimulationForm } from '../lib/simulation'
import { getSimulationDefaults, runForecast, simulationErrorMessage } from '../services/simulationApi'
import type { ForecastRequest, ForecastResponse, SimulationDefaults } from '../types/simulation'

type Outcome = { response: ForecastResponse; request: ForecastRequest; source: 'live' | 'manual' }

export function SimulationPage() {
  const classroom = useFloorData().rooms['classroom-1']
  // The forecast starts from Classroom 1's latest sensor readings when they are fresh.
  const latest: LiveStart | null = classroom && !classroom.stale && classroom.co2_ppm !== null && classroom.temperature_c !== null
    ? { co2_ppm: classroom.co2_ppm, temperature_c: classroom.temperature_c, ventilation_on: classroom.vent_state === 'on' }
    : null
  const [defaults, setDefaults] = useState<SimulationDefaults | null>(null)
  const [failed, setFailed] = useState<string | null>(null)
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    getSimulationDefaults(controller.signal)
      .then((value) => { setFailed(null); setDefaults(value) })
      .catch((error: unknown) => { if (!controller.signal.aborted) setFailed(simulationErrorMessage(error)) })
    return () => controller.abort()
  }, [attempt])

  return (
    <div className="page">
      <div className="page-head">
        <h1 className="page-title">{t('wi.title')}</h1>
        <span className="planned-chip">{t('wi.chip')}</span>
      </div>
      <p className="page-lead">{t('wi.lead')}</p>
      {defaults
        ? <Workspace defaults={defaults} latest={latest} />
        : failed
          ? (
            <div className="card sim-load-error" role="alert">
              <p>{failed}</p>
              <button type="button" className="control-button turn-off" onClick={() => { setFailed(null); setAttempt((n) => n + 1) }}>{t('wi.retry')}</button>
            </div>
          )
          : <p className="empty-state" role="status">{t('wi.loadingDefaults')}</p>}
      <p className="muted sim-note">{t('wi.note')}</p>
    </div>
  )
}

function Workspace({ defaults, latest }: { defaults: SimulationDefaults; latest: LiveStart | null }) {
  const [form, setForm] = useState<SimulationForm>(() => initialForm(defaults))
  const [outcome, setOutcome] = useState<Outcome | null>(null)
  const [running, setRunning] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const controllerRef = useRef<AbortController | null>(null)
  const formRef = useRef(form)
  const latestRef = useRef(latest)
  useEffect(() => {
    formRef.current = form
    latestRef.current = latest
  })

  const run = useCallback(() => {
    const built = buildRequest(formRef.current, defaults, latestRef.current)
    if (!built.ok) { setError(built.error); return }
    controllerRef.current?.abort()
    const controller = new AbortController()
    controllerRef.current = controller
    setError(null)
    setRunning(true)
    runForecast(built.request, controller.signal)
      .then((response) => setOutcome({ response, request: built.request, source: built.source }))
      .catch((failure: unknown) => { if (!controller.signal.aborted) setError(simulationErrorMessage(failure)) })
      .finally(() => { if (!controller.signal.aborted) setRunning(false) })
  }, [defaults])

  // First forecast right away, so the page opens with a chart.
  useEffect(() => {
    run()
    return () => controllerRef.current?.abort()
  }, [run])

  // If the page opened before the first live reading arrived, redo the forecast
  // from the live state once it is there (unless the user chose manual values).
  const hasLive = latest !== null
  useEffect(() => {
    if (hasLive && formRef.current.source === 'live') run()
  }, [hasLive, run])

  const hasChanges = outcome !== null && outcome.request.changes.length > 0

  return (
    <div className="sim-layout">
      <SimulationControls form={form} onChange={(update) => setForm(update)} defaults={defaults} live={latest}
        running={running} error={error} onRun={run} />
      <div className="sim-results" aria-busy={running}>
        {outcome ? (
          <>
            <p className="sim-start">
              {t('wi.start', {
                source: t(outcome.source === 'live' ? 'wi.sourceLive' : 'wi.sourceManual'),
                co2: formatNumber(outcome.request.start.co2_ppm),
                temp: formatNumber(outcome.request.start.temperature_c, 1),
                minutes: outcome.request.minutes,
              })}
            </p>
            <ForecastChart result={outcome.response} hasChanges={hasChanges} />
            <ForecastSummary result={outcome.response} hasChanges={hasChanges} />
          </>
        ) : (
          <p className="empty-state" role="status">{running ? t('wi.computing') : t('wi.empty')}</p>
        )}
      </div>
    </div>
  )
}
