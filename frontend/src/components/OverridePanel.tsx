import { useState, type FormEvent } from 'react'
import { can, useRole } from '../app/contexts'
import type { FloorRoom } from '../config/floor'
import { LIMITS } from '../config/limits'
import { usePolling } from '../hooks/usePolling'
import { t, type TextKey } from '../i18n'
import { ApiError } from '../lib/api'
import { formatClock, formatNumber } from '../lib/format'
import { createOverride, deleteOverride, getOverrides, getSettings } from '../services/dashboardApi'
import type { OverrideItem } from '../types/dashboard'
import type { DeviceState } from '../types/floor'

type Kind = 'ac' | 'vent' | 'purifier'
const DEVICE_LABEL: Record<Kind, TextKey> = { ac: 'dev.ac', vent: 'dev.vent', purifier: 'dev.purifier' }
const HISTORY = 5

function failure(error: unknown) {
  if (!(error instanceof ApiError)) return t('demo.unreachable')
  if (error.status === 401) return t('auth.required')
  if (error.status === 403) return t('auth.forbidden')
  if (error.status === 409) return t('override.conflict')
  return t('override.failed', { status: error.status })
}

const kindOf = (actuatorId: string) => actuatorId.slice(actuatorId.lastIndexOf('.') + 1) as Kind

/**
 * UR-RC-03..05: the Room's own Occupant sets a device for the Operator's override
 * duration; everyone sees the overrides of the Room and what became of them.
 * The backend checks the role and the Room again (POST/DELETE /api/overrides).
 */
export function OverridePanel({ room }: { room: FloorRoom }) {
  const session = useRole()
  const mine = can.overrideRoom(session, room.id)
  const list = usePolling((signal) => getOverrides(room.id, signal), 2000, room.id)
  const settings = usePolling(getSettings, 0)
  const kinds: Kind[] = room.kind === 'classroom' ? ['ac', 'vent', 'purifier'] : ['ac', 'purifier']
  const [kind, setKind] = useState<Kind>('ac')
  const [state, setState] = useState<DeviceState>('on')
  const [setpoint, setSetpoint] = useState(22)
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null)
  const items = list.data?.items ?? []
  const open = items.filter((item) => item.state !== 'ended')
  const ended = items.filter((item) => item.state === 'ended').slice(0, HISTORY)
  const minutes = settings.data?.override_minutes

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

  const submit = (event: FormEvent) => {
    event.preventDefault()
    void act(async () => {
      await createOverride({ actuator_id: `${room.id}.${kind}`, operating_state: state,
                             setpoint_c: kind === 'ac' && state === 'on' ? setpoint : null })
      return t('override.created')
    })
  }

  const { min, max } = LIMITS.setpointRangeC
  return (
    <section className="card override" aria-labelledby="override-title">
      <h2 id="override-title" className="panel-title">{t('override.title')}</h2>
      <p className="muted">
        {mine ? t('override.leadMine', { minutes: minutes ?? '—' }) : t('override.leadOther')}
      </p>

      {open.length === 0 ? <p className="muted">{t('override.none')}</p> : (
        <ul className="override-list">
          {open.map((item) => (
            <OverrideRow key={item.override_id} item={item} canEnd={mine} busy={busy}
              onEnd={() => void act(async () => { await deleteOverride(item.override_id); return t('override.ended') })} />
          ))}
        </ul>
      )}

      {mine && (
        <form className="override-form" onSubmit={submit}>
          <fieldset disabled={busy}>
            <div className="field">
              <span>{t('override.device')}</span>
              <div className="segmented" role="group" aria-label={t('override.device')}>
                {kinds.map((item) => (
                  <button key={item} type="button" aria-pressed={kind === item} onClick={() => setKind(item)}>{t(DEVICE_LABEL[item])}</button>
                ))}
              </div>
            </div>
            <div className="field">
              <span>{t('override.state')}</span>
              <div className="segmented" role="group" aria-label={t('override.state')}>
                {(['on', 'standby'] as const).map((item) => (
                  <button key={item} type="button" aria-pressed={state === item} onClick={() => setState(item)}>
                    {t(item === 'on' ? 'state.on' : 'state.standby')}
                  </button>
                ))}
              </div>
            </div>
            {kind === 'ac' && state === 'on' && (
              <label className="field">
                <span>{t('override.setpoint', { min, max })}</span>
                <input type="number" min={min} max={max} step={0.5} value={setpoint}
                  onChange={(event) => setSetpoint(Number(event.target.value))} />
              </label>
            )}
            <div className="form-row">
              <button type="submit" className="btn primary">{t('override.submit')}</button>
            </div>
          </fieldset>
        </form>
      )}
      {message && <p className={message.ok ? 'form-ok' : 'form-error'} role="status">{message.text}</p>}

      {ended.length > 0 && (
        <details className="override-history">
          <summary>{t('override.history')}</summary>
          <ul className="override-list">
            {ended.map((item) => <OverrideRow key={item.override_id} item={item} canEnd={false} busy={busy} onEnd={() => {}} />)}
          </ul>
        </details>
      )}
    </section>
  )
}

function OverrideRow({ item, canEnd, busy, onEnd }: { item: OverrideItem; canEnd: boolean; busy: boolean; onEnd: () => void }) {
  const wanted = [
    item.operating_state ? t(item.operating_state === 'on' ? 'state.on' : 'state.standby') : null,
    item.setpoint_c !== null ? `${formatNumber(item.setpoint_c, 1)} °C` : null,
  ].filter(Boolean).join(' · ')
  const tag = {
    held: { cls: 'tag-wait', text: t('override.stateHeld', { time: item.held_until ? formatClock(item.held_until) : '—' }) },
    pending: { cls: 'tag-wait', text: t('override.statePending') },
    active: { cls: 'tag-ok', text: t('override.stateActive') },
    ended: { cls: '', text: t('override.stateEnded') },
  }[item.state]
  return (
    <li>
      <div>
        <b>{t(DEVICE_LABEL[kindOf(item.actuator_id)])}</b> → {wanted}
        <p className="muted">
          {t('override.span', { from: formatClock(item.starts_at), to: formatClock(item.ends_at) })}
        </p>
      </div>
      <span className={`tag ${tag.cls}`}>{tag.text}</span>
      {canEnd && <button type="button" className="btn" disabled={busy} onClick={onEnd}>{t('override.end')}</button>}
    </li>
  )
}
