import type { ForecastRequest, InputKey, Range, SimulationChange, SimulationDefaults, SimulationInputs } from '../types/simulation'

/** Start state for a forecast: the latest sensor readings of Classroom 1. */
export type LiveStart = { co2_ppm: number; temperature_c: number; ventilation_on: boolean }

export const ROOM_ID = 'classroom-1'
export const DURATIONS = [15, 30, 60, 120]

export type InputMeta = {
  key: InputKey
  label: string
  kind: 'number' | 'flag'
  unit?: string
  step?: number
  /** Window and ventilation changes may cover only part of the run. */
  ranged: boolean
}

export const INPUTS: InputMeta[] = [
  { key: 'people', label: 'Kişi sayısı', kind: 'number', unit: 'kişi', step: 1, ranged: false },
  { key: 'ventilation_on', label: 'Havalandırma', kind: 'flag', ranged: true },
  { key: 'window_open', label: 'Pencere', kind: 'flag', ranged: true },
  { key: 'outdoor_temperature_c', label: 'Dış sıcaklık', kind: 'number', unit: '°C', step: 0.5, ranged: false },
  { key: 'heating_w', label: 'Isıtma gücü', kind: 'number', unit: 'W', step: 100, ranged: false },
]

export type Edit = { on: boolean; num: string; flag: boolean; from: string; to: string }

export type SimulationForm = {
  source: 'live' | 'manual'
  startCo2: string
  startTemp: string
  minutes: number
  base: { people: string; ventilation_on: boolean; window_open: boolean; outdoor_temperature_c: string; heating_w: string }
  /** Until the user touches it, baseline ventilation follows the live reading. */
  ventTouched: boolean
  edits: Record<InputKey, Edit>
}

/** Starts from the live reading by default; without live data the manual values are used. */
export function initialForm(defaults: SimulationDefaults): SimulationForm {
  const { inputs } = defaults
  const edit = (key: InputKey): Edit => ({
    on: false,
    num: typeof inputs[key] === 'number' ? String(inputs[key]) : '',
    flag: typeof inputs[key] === 'boolean' ? !inputs[key] : false,
    from: '0',
    to: '',
  })
  return {
    source: 'live',
    startCo2: '800',
    startTemp: '21',
    minutes: 60,
    base: {
      people: String(inputs.people),
      ventilation_on: inputs.ventilation_on,
      window_open: inputs.window_open,
      outdoor_temperature_c: String(inputs.outdoor_temperature_c),
      heating_w: String(inputs.heating_w),
    },
    ventTouched: false,
    edits: {
      people: edit('people'),
      ventilation_on: edit('ventilation_on'),
      window_open: edit('window_open'),
      outdoor_temperature_c: edit('outdoor_temperature_c'),
      heating_w: edit('heating_w'),
    },
  }
}

export function effectiveSource(form: SimulationForm, live: LiveStart | null) {
  return live ? form.source : 'manual'
}

export function effectiveVentilation(form: SimulationForm, live: LiveStart | null) {
  if (form.ventTouched || !live || form.source === 'manual') return form.base.ventilation_on
  return live.ventilation_on
}

function parse(text: string) {
  return text.trim() === '' ? NaN : Number(text.replace(',', '.'))
}

export type BuildResult =
  | { ok: true; request: ForecastRequest; source: 'live' | 'manual' }
  | { ok: false; error: string }

/** Validates the form against the contract bounds and builds the forecast request. */
export function buildRequest(form: SimulationForm, defaults: SimulationDefaults, live: LiveStart | null): BuildResult {
  const { bounds } = defaults
  const source = effectiveSource(form, live)
  const number = (text: string, label: string, range: Range, integer = false): number | string => {
    const value = parse(text)
    if (!Number.isFinite(value)) return `${label}: bir sayı girin.`
    if (value < range[0] || value > range[1]) return `${label}: ${range[0]} ile ${range[1]} arasında olmalı.`
    if (integer && !Number.isInteger(value)) return `${label}: tam sayı olmalı.`
    return value
  }
  const clamp = (value: number, range: Range) => Math.min(range[1], Math.max(range[0], value))

  let co2: number | string
  let temperature: number | string
  if (source === 'live' && live) {
    co2 = Number(clamp(live.co2_ppm, bounds.start_co2_ppm).toFixed(1))
    temperature = Number(clamp(live.temperature_c, bounds.start_temperature_c).toFixed(2))
  } else {
    co2 = number(form.startCo2, 'Başlangıç CO₂', bounds.start_co2_ppm)
    temperature = number(form.startTemp, 'Başlangıç sıcaklığı', bounds.start_temperature_c)
  }
  const people = number(form.base.people, 'Kişi sayısı', bounds.people, true)
  const outdoor = number(form.base.outdoor_temperature_c, 'Dış sıcaklık', bounds.outdoor_temperature_c)
  const heating = number(form.base.heating_w, 'Isıtma gücü', bounds.heating_w)
  for (const value of [co2, temperature, people, outdoor, heating]) if (typeof value === 'string') return { ok: false, error: value }

  const baseline: SimulationInputs = {
    people: people as number,
    ventilation_on: effectiveVentilation(form, live),
    window_open: form.base.window_open,
    outdoor_temperature_c: outdoor as number,
    heating_w: heating as number,
  }

  const changes: SimulationChange[] = []
  for (const meta of INPUTS) {
    const edit = form.edits[meta.key]
    if (!edit.on) continue
    const label = `Senaryo · ${meta.label}`
    let from = 0
    let to = form.minutes
    if (meta.ranged) {
      from = parse(edit.from)
      to = edit.to.trim() === '' ? form.minutes : parse(edit.to)
      if (!Number.isInteger(from) || !Number.isInteger(to)) return { ok: false, error: `${label}: dakikalar tam sayı olmalı.` }
      if (from < 0 || to > form.minutes || from >= to) {
        return { ok: false, error: `${label}: aralık 0 ile ${form.minutes} dk arasında olmalı ve başlangıç bitişten küçük olmalı.` }
      }
    }
    if (meta.kind === 'flag') {
      changes.push({ from_minute: from, to_minute: to, [meta.key]: edit.flag })
      continue
    }
    const value = number(edit.num, label, bounds[meta.key as 'people' | 'outdoor_temperature_c' | 'heating_w'], meta.key === 'people')
    if (typeof value === 'string') return { ok: false, error: value }
    changes.push({ from_minute: from, to_minute: to, [meta.key]: value })
  }

  return {
    ok: true,
    source,
    request: { room_id: ROOM_ID, minutes: form.minutes, start: { co2_ppm: co2 as number, temperature_c: temperature as number }, baseline, changes },
  }
}
