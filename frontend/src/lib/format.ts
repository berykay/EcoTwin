const locale = 'tr-TR'
const cache = new Map<string, Intl.NumberFormat | Intl.DateTimeFormat>()

function numberFormat(digits: number) {
  const key = `n:${locale}:${digits}`
  let format = cache.get(key) as Intl.NumberFormat | undefined
  if (!format) {
    format = new Intl.NumberFormat(locale, { minimumFractionDigits: digits, maximumFractionDigits: digits })
    cache.set(key, format)
  }
  return format
}

function dateFormat(kind: 'clock' | 'seconds' | 'full') {
  const key = `d:${locale}:${kind}`
  let format = cache.get(key) as Intl.DateTimeFormat | undefined
  if (!format) {
    const options: Intl.DateTimeFormatOptions = kind === 'full'
      ? { day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit', second: '2-digit' }
      : { hour: '2-digit', minute: '2-digit', ...(kind === 'seconds' ? { second: '2-digit' } : {}) }
    format = new Intl.DateTimeFormat(locale, options)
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

export function formatDateTime(value: string) {
  const date = parse(value)
  return date ? dateFormat('full').format(date) : '—'
}
