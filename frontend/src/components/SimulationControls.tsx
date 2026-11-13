import { useId } from 'react'
import { FLOOR, findRoom } from '../config/floor'
import { t, type TextKey } from '../i18n'
import { INPUTS, DURATIONS, ROOM_ID, effectiveSource, effectiveVentilation, type Edit, type InputMeta, type SimulationForm, type LiveStart } from '../lib/simulation'
import { formatNumber } from '../lib/format'
import { roomName } from '../lib/rooms'
import type { InputKey, SimulationDefaults } from '../types/simulation'

/** A unit symbol as it is, or the translation of a unit that is a word (a text key). */
const unitText = (unit?: string) => (unit?.startsWith('wi.') ? t(unit as TextKey) : unit)

type Props = {
  form: SimulationForm
  onChange: (update: (form: SimulationForm) => SimulationForm) => void
  defaults: SimulationDefaults
  live: LiveStart | null
  running: boolean
  error: string | null
  onRun: () => void
}

export function SimulationControls({ form, onChange, defaults, live, running, error, onRun }: Props) {
  const source = effectiveSource(form, live)
  const setBase = (patch: Partial<SimulationForm['base']>) => onChange((f) => ({ ...f, base: { ...f.base, ...patch } }))
  const setEdit = (key: InputKey, patch: Partial<Edit>) =>
    onChange((f) => ({ ...f, edits: { ...f.edits, [key]: { ...f.edits[key], ...patch } } }))
  const boundsOf = (key: InputKey): [number, number] | undefined =>
    key === 'people' || key === 'outdoor_temperature_c' || key === 'heating_w' ? defaults.bounds[key] : undefined
  const ventilation = effectiveVentilation(form, live)

  return (
    <form className="sim-controls" noValidate onSubmit={(event) => { event.preventDefault(); onRun() }}>
      <section className="card sim-group">
        <h2 className="panel-title">{t('wi.roomStart')}</h2>
        <label className="sim-field">
          <span>{t('wi.room')}</span>
          <select value={ROOM_ID} onChange={() => undefined}>
            {FLOOR.rooms.map((room) => (
              <option key={room.id} value={room.id} disabled={room.id !== ROOM_ID}>
                {room.id === ROOM_ID ? roomName(room) : t('wi.roomNotConnected', { room: roomName(room) })}
              </option>
            ))}
          </select>
        </label>

        <fieldset className="sim-fieldset">
          <legend>{t('wi.startLegend')}</legend>
          <label className="sim-radio">
            <input type="radio" name="sim-source" value="live" checked={source === 'live'} disabled={!live}
              onChange={() => onChange((f) => ({ ...f, source: 'live' }))} />
            <span>{t('wi.fromLive')}</span>
          </label>
          {live
            ? <p className="sim-hint">{t('wi.liveValues', { room: roomName(findRoom(ROOM_ID)!), co2: formatNumber(live.co2_ppm), temp: formatNumber(live.temperature_c, 1) })}</p>
            : <p className="sim-hint">{t('wi.noLive')}</p>}
          <label className="sim-radio">
            <input type="radio" name="sim-source" value="manual" checked={source === 'manual'}
              onChange={() => onChange((f) => ({ ...f, source: 'manual' }))} />
            <span>{t('wi.manual')}</span>
          </label>
          {source === 'manual' && (
            <div className="sim-pair">
              <NumberField label="CO₂" unit="ppm" value={form.startCo2} range={defaults.bounds.start_co2_ppm} step={50}
                onChange={(startCo2) => onChange((f) => ({ ...f, startCo2 }))} />
              <NumberField label={t('q.temp')} unit="°C" value={form.startTemp} range={defaults.bounds.start_temperature_c} step={0.5}
                onChange={(startTemp) => onChange((f) => ({ ...f, startTemp }))} />
            </div>
          )}
        </fieldset>

        <fieldset className="sim-fieldset">
          <legend>{t('wi.duration')}</legend>
          <div className="sim-segment" role="group" aria-label={t('wi.duration')}>
            {DURATIONS.map((minutes) => (
              <button key={minutes} type="button" aria-pressed={form.minutes === minutes}
                onClick={() => onChange((f) => ({ ...f, minutes }))}>{t('wi.minutes', { n: minutes })}</button>
            ))}
          </div>
        </fieldset>
      </section>

      <section className="card sim-group">
        <h2 className="panel-title">{t('wi.baseTitle')}</h2>
        <p className="sim-hint">{t('wi.baseHint')}</p>
        {INPUTS.map((meta) => (
          <div key={meta.key}>
            {meta.kind === 'flag' ? (
              <FlagField label={t(meta.label)} isWindow={meta.key === 'window_open'}
                value={meta.key === 'ventilation_on' ? ventilation : form.base.window_open}
                onChange={(value) => meta.key === 'ventilation_on'
                  ? onChange((f) => ({ ...f, ventTouched: true, base: { ...f.base, ventilation_on: value } }))
                  : setBase({ window_open: value })} />
            ) : (
              <NumberField label={t(meta.label)} unit={unitText(meta.unit)} step={meta.step} range={boundsOf(meta.key)}
                value={meta.key === 'people' ? form.base.people : meta.key === 'heating_w' ? form.base.heating_w : form.base.outdoor_temperature_c}
                onChange={(value) => setBase(meta.key === 'people' ? { people: value } : meta.key === 'heating_w' ? { heating_w: value } : { outdoor_temperature_c: value })} />
            )}
          </div>
        ))}
        {source === 'live' && !form.ventTouched && <p className="sim-hint">{t('wi.ventFromLive')}</p>}
      </section>

      <section className="card sim-group">
        <h2 className="panel-title">{t('wi.scenarioTitle')}</h2>
        <p className="sim-hint">{t('wi.scenarioHint')}</p>
        {INPUTS.map((meta) => (
          <ScenarioRow key={meta.key} meta={meta} edit={form.edits[meta.key]} minutes={form.minutes}
            range={boundsOf(meta.key)} onChange={(patch) => setEdit(meta.key, patch)} />
        ))}
      </section>

      <div className="sim-run">
        {error && <p className="sim-error" role="alert">{error}</p>}
        <button type="submit" className="control-button" disabled={running}>
          {running && <span className="spinner" aria-hidden="true" />}
          {running ? t('wi.running') : t('wi.run')}
        </button>
      </div>
    </form>
  )
}

function ScenarioRow({ meta, edit, minutes, range, onChange }: {
  meta: InputMeta
  edit: Edit
  minutes: number
  range?: [number, number]
  onChange: (patch: Partial<Edit>) => void
}) {
  return (
    <div className={`sim-edit ${edit.on ? 'on' : ''}`}>
      <label className="sim-check">
        <input type="checkbox" checked={edit.on} onChange={(event) => onChange({ on: event.target.checked })} />
        <span>{t(meta.label)}</span>
      </label>
      {edit.on && (
        <div className="sim-edit-fields">
          {meta.kind === 'flag'
            ? <FlagField label={t('wi.newValue')} isWindow={meta.key === 'window_open'} value={edit.flag} onChange={(flag) => onChange({ flag })} />
            : <NumberField label={t('wi.newValue')} unit={unitText(meta.unit)} step={meta.step} range={range} value={edit.num} onChange={(num) => onChange({ num })} />}
          {meta.ranged && (
            <div className="sim-pair">
              <NumberField label={t('wi.from')} unit={t('wi.unitMin')} step={1} range={[0, minutes - 1]} value={edit.from} onChange={(from) => onChange({ from })} />
              <NumberField label={t('wi.to')} unit={t('wi.unitMin')} step={1} range={[1, minutes]} value={edit.to} placeholder={String(minutes)} onChange={(to) => onChange({ to })} />
            </div>
          )}
          {meta.ranged && <p className="sim-hint">{t('wi.toHint', { minutes })}</p>}
        </div>
      )}
    </div>
  )
}

function NumberField({ label, unit, value, onChange, range, step, placeholder }: {
  label: string
  unit?: string
  value: string
  onChange: (value: string) => void
  range?: [number, number]
  step?: number
  placeholder?: string
}) {
  const id = useId()
  return (
    <div className="sim-field">
      <label htmlFor={id}>{label}{unit ? ` (${unit})` : ''}</label>
      <input id={id} type="number" inputMode="decimal" value={value} placeholder={placeholder} step={step ?? 'any'}
        min={range?.[0]} max={range?.[1]} onChange={(event) => onChange(event.target.value)} />
    </div>
  )
}

/** On/off of a device, or open/closed of the window. */
function FlagField({ label, value, onChange, isWindow = false }: {
  label: string
  value: boolean
  onChange: (value: boolean) => void
  isWindow?: boolean
}) {
  const id = useId()
  return (
    <div className="sim-field">
      <label htmlFor={id}>{label}</label>
      <select id={id} value={value ? 'on' : 'off'} onChange={(event) => onChange(event.target.value === 'on')}>
        <option value="off">{t(isWindow ? 'window.closed' : 'wi.off')}</option>
        <option value="on">{t(isWindow ? 'window.open' : 'wi.on')}</option>
      </select>
    </div>
  )
}
