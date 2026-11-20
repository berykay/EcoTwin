import { language, t } from '../i18n'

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

type DateKind = 'clock' | 'seconds' | 'full' | 'day' | 'dayClock' | 'weekday' | 'longDay'

const DATE_OPTIONS: Record<DateKind, Intl.DateTimeFormatOptions> = {
  clock: { hour: '2-digit', minute: '2-digit' },
  seconds: { hour: '2-digit', minute: '2-digit', second: '2-digit' },
  full: { weekday: 'short', day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit' },
  day: { weekday: 'short', day: 'numeric', month: 'short' },
  dayClock: { weekday: 'short', hour: '2-digit', minute: '2-digit' },
  weekday: { weekday: 'short', day: 'numeric' },
  longDay: { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' },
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

/** Day of the month and short weekday, e.g. "9 Pzt" or "Mon 9". */
export function formatWeekday(value: string | number) {
  const date = parse(value)
  return date ? dateFormat('weekday').format(date) : '—'
}

/** Weekday and full date, e.g. "9 Kasım 2026 Pazartesi". */
export function formatLongDay(value: string | number) {
  const date = parse(value)
  return date ? dateFormat('longDay').format(date) : '—'
}

/** A share (0-1) as a percentage, "%12" in Turkish and "12%" in English. */
export function formatPct(share: number, digits = 0) {
  return t('pct', { n: formatNumber(share * 100, digits) })
}

/** A wall-clock span such as "4 sn", "17 dk 40 sn" or "1 sa 5 dk". */
export function formatDuration(seconds: number) {
  const s = Math.max(0, Math.round(seconds))
  if (s < 60) return t('dur.seconds', { s })
  if (s < 600) return t('dur.minSec', { m: Math.floor(s / 60), s: s % 60 })
  const minutes = Math.round(s / 60)
  if (minutes < 60) return t('dur.minutes', { m: minutes })
  const hours = Math.round(s / 3600)
  if (hours < 24) return t('dur.hourMin', { h: Math.floor(minutes / 60), m: minutes % 60 })
  return t('dur.dayHour', { d: Math.floor(hours / 24), h: hours % 24 })
}

/** A span of simulated minutes: "5 dk", "2 sa 1 dk", "1 gün 3 sa". */
export function formatMinutes(minutes: number) {
  const m = Math.max(0, Math.round(minutes))
  if (m < 60) return t('dur.minutes', { m })
  if (m < 1440) return t('dur.hourMin', { h: Math.floor(m / 60), m: m % 60 })
  const hours = Math.round(m / 60)
  return t('dur.dayHour', { d: Math.floor(hours / 24), h: hours % 24 })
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
