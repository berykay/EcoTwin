import { language } from '../i18n'

const locale = () => (language() === 'en' ? 'en-GB' : 'tr-TR')
const cache = new Map<string, Intl.NumberFormat | Intl.DateTimeFormat>()

function numberFormat(digits: number) {
  const key = `n:${locale()}:${digits}`
  let format = cache.get(key) as Intl.NumberFormat | undefined
  if (!format) {
    format = new Intl.NumberFormat(locale(), { minimumFractionDigits: digits, maximumFractionDigits: digits })
    cache.set(key, format)
  }
  return format
}

type DateKind = 'clock' | 'seconds' | 'full' | 'day' | 'dayClock'

const DATE_OPTIONS: Record<DateKind, Intl.DateTimeFormatOptions> = {
  clock: { hour: '2-digit', minute: '2-digit' },
  seconds: { hour: '2-digit', minute: '2-digit', second: '2-digit' },
  full: { weekday: 'short', day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit' },
  day: { weekday: 'short', day: 'numeric', month: 'short' },
  dayClock: { weekday: 'short', hour: '2-digit', minute: '2-digit' },
}

function dateFormat(kind: DateKind) {
  const key = `d:${locale()}:${kind}`
  let format = cache.get(key) as Intl.DateTimeFormat | undefined
  if (!format) {
    format = new Intl.DateTimeFormat(locale(), DATE_OPTIONS[kind])
    cache.set(key, format)
  }
  return format
}

export function formatNumber(value: number, digits = 0) {
  return numberFormat(digits).format(value)
}

export function formatSigned(value: number, digits = 0) {
  const rounded = Number(value.toFixed(digits))
  if (rounded === 0) return formatNumber(0, digits)
  return `${rounded > 0 ? '+' : '−'}${formatNumber(Math.abs(rounded), digits)}`
}

function parse(value: string | number) {
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? null : date
}

export function formatClock(value: string | number, seconds = false) {
  const date = parse(value)
  return date ? dateFormat(seconds ? 'seconds' : 'clock').format(date) : '—'
}

/** Weekday and time, e.g. "Cum 17:39": enough to order a log that spans several simulated days. */
export function formatDayClock(value: string) {
  const date = parse(value)
  return date ? dateFormat('dayClock').format(date) : '—'
}

export function formatDateTime(value: string | null) {
  const date = value === null ? null : parse(value)
  return date ? dateFormat('full').format(date) : '—'
}

/** A simulated day such as "2026-11-09" as "Mon 9 Nov" (noon avoids a time-zone shift of the date). */
export function formatDay(day: string) {
  const date = parse(`${day}T12:00:00`)
  return date ? dateFormat('day').format(date) : day
}

/** A value with its unit, or a dash when unknown. */
export function formatValue(value: number | null | undefined, unit: string, digits = 0) {
  return value === null || value === undefined ? '—' : `${formatNumber(value, digits)} ${unit}`
}
