import { FanBlades } from './FanBlades'
import type { CommandPhase, CommandStatus, FeedState } from '../hooks/useDemoTwin'
import type { Telemetry } from '../types/demo'

type Props = {
  latest: Telemetry | null
  feed: FeedState
  command: CommandStatus
  canCommand: boolean
  onToggle: () => void
  /** Viewers see the state but get no control (URD 2.4.3). */
  readOnly?: boolean
}

type StepState = 'todo' | 'active' | 'done' | 'failed'

const STEPS = ['İstek gönderildi', 'Broker yayımladı (HTTP 202)', 'Cihaz ölçümde onayladı']

const STEP_STATES: Record<CommandPhase, [StepState, StepState, StepState]> = {
  idle: ['todo', 'todo', 'todo'],
  sending: ['active', 'todo', 'todo'],
  awaiting: ['done', 'done', 'active'],
  confirmed: ['done', 'done', 'done'],
  timeout: ['done', 'done', 'failed'],
  superseded: ['done', 'done', 'failed'],
  failed: ['done', 'failed', 'todo'],
}

const STEP_WORDS: Record<StepState, string> = {
  done: 'tamamlandı', active: 'sürüyor', failed: 'gerçekleşmedi', todo: 'bekliyor',
}

export function VentilationControl({ latest, feed, command, canCommand, onToggle, readOnly = false }: Props) {
  const live = feed === 'live' && latest !== null
  const on = live && latest.ventilation_on
  const busy = command.phase === 'sending' || command.phase === 'awaiting'
  const states = STEP_STATES[command.phase]

  const buttonText = command.phase === 'sending' ? 'Gönderiliyor…'
    : command.phase === 'awaiting' ? 'Cihaz onayı bekleniyor…'
    : on ? 'Havalandırmayı kapat' : 'Havalandırmayı aç'

  return (
    <section className="control" aria-labelledby="control-title">
      <h2 id="control-title" className="panel-title">Havalandırma</h2>
      <div className={`control-state ${live ? (on ? 'on' : 'off') : 'unknown'}`}>
        <span className="control-fan" aria-hidden="true"><FanGlyph /></span>
        <span>
          <strong>{live ? (on ? 'Açık' : 'Kapalı') : 'Bilinmiyor'}</strong>
          <small>{live ? 'son ölçüme göre' : 'canlı ölçüm yok'}</small>
        </span>
      </div>

      {readOnly ? <p className="control-hint">İzleyici rolü cihazları kontrol edemez.</p> : (
        <>
          <button type="button" className={`control-button ${on ? 'turn-off' : 'turn-on'}`} onClick={onToggle}
            disabled={!canCommand} aria-describedby="command-status">
            {busy && <span className="spinner" aria-hidden="true" />}
            {buttonText}
          </button>
          {!live && !busy && <p className="control-hint">Canlı ölçüm yokken komut gönderilmez.</p>}
          <p className="control-hint">Demo: elle komut. URD'de bu, süreli kullanıcı geçersiz kılması (override) olacak.</p>

          <ol className="command-steps" aria-label="Son komutun adımları">
            {STEPS.map((label, index) => (
              <li key={label} className={`step ${states[index]}`}>
                <span className="step-dot" aria-hidden="true" />
                <span>{label}</span>
                <span className="sr-only">: {STEP_WORDS[states[index]]}</span>
              </li>
            ))}
          </ol>
          <p id="command-status" className={`command-message ${command.phase}`} role="status" aria-live="polite">
            {command.message ?? 'Komut, cihaz ölçümde gösterene kadar uygulanmış sayılmaz.'}
          </p>
        </>
      )}
    </section>
  )
}

function FanGlyph() {
  return (
    <svg viewBox="-24 -24 48 48">
      <circle r="21" className="fan-ring" />
      <FanBlades className="fan-blades" />
    </svg>
  )
}
