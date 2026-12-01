import { useState, type FormEvent } from 'react'
import { can, useRole } from '../app/contexts'
import { LimitsTable } from '../components/LimitsTable'
import { FLOOR } from '../config/floor'
import { LIMITS } from '../config/limits'
import { usePolling } from '../hooks/usePolling'
import { t, type TextKey } from '../i18n'
import { roomNameById } from '../lib/rooms'
import { ApiError } from '../lib/api'
import { getSettings, putSettings } from '../services/dashboardApi'
import type { ControlModeSetting, RoomLimits, Settings } from '../types/dashboard'

const MODES: ControlModeSetting[] = ['manual', 'rule_based', 'predictive']

/** URD defaults, shown while GET /api/settings cannot be read. */
const DEFAULT_ROOMS: RoomLimits[] = FLOOR.rooms.map((room) => ({
  room_id: room.id,
  comfort_min_c: LIMITS.comfortBandC.min,
  comfort_max_c: LIMITS.comfortBandC.max,
  co2_limit_ppm: LIMITS.co2Ppm.compliance,
  pm25_limit_ugm3: LIMITS.pm25UgM3.compliance,
}))

/** The same checks the backend makes (backend/app/schemas/settings.py); the server stays the authority. */
function valid(settings: Settings) {
  const { min, max } = LIMITS.setpointRangeC
  return Number.isInteger(settings.override_minutes) && settings.override_minutes >= 1 && settings.override_minutes <= 1440
    && settings.rooms.every((room) =>
      room.comfort_min_c >= min && room.comfort_max_c <= max && room.comfort_min_c < room.comfort_max_c
      && room.co2_limit_ppm > 400 && room.co2_limit_ppm <= 5000
      && room.pm25_limit_ugm3 > 0 && room.pm25_limit_ugm3 <= 500)
}

/** UR-CT-09, UR-CT-10, UR-RC-03: control mode, limits per room and override duration (GET/PUT /api/settings). */
export function SettingsPage() {
  const { role } = useRole()
  const remote = usePolling(getSettings, 0)
  const missing = remote.status === 'missing' || remote.status === 'offline' || remote.status === 'error'
  const editable = can.changeSettings(role) && remote.data !== null

  return (
    <div className="page">
      <h1 className="page-title">{t('settings.title')}</h1>
      <p className="page-lead">{t('settings.lead')}</p>
      {missing && <p className="notice">{t('settings.missing')}</p>}
      {!can.changeSettings(role) && <p className="notice">{t('settings.operatorOnly')}</p>}
      {remote.status === 'loading'
        ? <div className="empty-state">{t('common.loading')}</div>
        : <SettingsForm key={remote.data ? 'remote' : 'defaults'} initial={remote.data} editable={editable} />}
      <section className="card" aria-labelledby="limits-title">
        <h2 id="limits-title" className="panel-title">{t('settings.limits')}</h2>
        <LimitsTable />
      </section>
    </div>
  )
}

function SettingsForm({ initial, editable }: { initial: Settings | null; editable: boolean }) {
  const [settings, setSettings] = useState<Settings | null>(initial)
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null)
  const [busy, setBusy] = useState(false)
  const rooms = settings?.rooms ?? DEFAULT_ROOMS

  const setRoom = (roomId: string, field: keyof Omit<RoomLimits, 'room_id'>, value: number) => {
    if (!settings) return
    setSettings({ ...settings, rooms: settings.rooms.map((room) => (room.room_id === roomId ? { ...room, [field]: value } : room)) })
  }

  const save = async (event: FormEvent) => {
    event.preventDefault()
    if (!settings) return
    if (!valid(settings)) {
      setMessage({ ok: false, text: t('settings.invalid') })
      return
    }
    setBusy(true)
    try {
      setSettings(await putSettings(settings))
      setMessage({ ok: true, text: t('settings.saved') })
    } catch (error) {
      const status = error instanceof ApiError ? error.status : null
      setMessage({ ok: false, text: status === 401 ? t('auth.required') : status === 403 ? t('auth.forbidden')
        : t('settings.saveFailed', { status: status ?? '—' }) })
    } finally {
      setBusy(false)
    }
  }

  const number = (roomId: string, field: keyof Omit<RoomLimits, 'room_id'>, value: number, step: number) => (
    <input type="number" step={step} value={value} disabled={!editable} aria-label={`${roomNameById(roomId)} · ${field}`}
      onChange={(event) => setRoom(roomId, field, Number(event.target.value))} />
  )

  return (
    <form className="card settings-form" onSubmit={save}>
      <fieldset className="mode-options" disabled={!editable}>
        <legend className="panel-title">{t('settings.mode')}</legend>
        {MODES.map((mode) => (
          <label key={mode}>
            <input type="radio" name="mode" value={mode} checked={settings?.control_mode === mode}
              onChange={() => settings && setSettings({ ...settings, control_mode: mode })} /> {t(`mode.${mode}` as TextKey)}
          </label>
        ))}
      </fieldset>
      <label className="field inline">
        <span>{t('settings.override')}</span>
        <input type="number" min={1} max={1440} step={1} value={settings?.override_minutes ?? ''} disabled={!editable}
          onChange={(event) => settings && setSettings({ ...settings, override_minutes: Number(event.target.value) })} />
      </label>
      <h2 className="panel-title">{t('settings.rooms')}</h2>
      <div className="table-wrap">
        <table className="rooms-table settings-table">
          <thead>
            <tr>
              <th scope="col">{t('col.room')}</th>
              <th scope="col">{t('settings.comfortMin')}</th>
              <th scope="col">{t('settings.comfortMax')}</th>
              <th scope="col">{t('settings.co2')}</th>
              <th scope="col">{t('settings.pm25')}</th>
            </tr>
          </thead>
          <tbody>
            {rooms.map((room) => (
              <tr key={room.room_id}>
                <th scope="row">{roomNameById(room.room_id)}</th>
                <td>{number(room.room_id, 'comfort_min_c', room.comfort_min_c, 0.5)}</td>
                <td>{number(room.room_id, 'comfort_max_c', room.comfort_max_c, 0.5)}</td>
                <td>{number(room.room_id, 'co2_limit_ppm', room.co2_limit_ppm, 50)}</td>
                <td>{number(room.room_id, 'pm25_limit_ugm3', room.pm25_limit_ugm3, 1)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {editable && (
        <div className="form-row">
          <button type="submit" className="btn primary" disabled={busy}>{t('settings.save')}</button>
          {message && <p className={message.ok ? 'form-ok' : 'form-error'} role="status">{message.text}</p>}
        </div>
      )}
    </form>
  )
}
