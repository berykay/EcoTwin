import { LIMITS } from '../config/limits'
import type { Telemetry } from '../types/demo'

// Bands follow the URD limits in config/limits.ts. "alert" only means the value
// is above the alert threshold; a real Air Quality Alert also needs the room to
// be occupied for LIMITS.co2Ppm.alertMinutes (UR-AL-02) and is raised by the backend.
export const CO2_BANDS = [
  { key: 'ok', label: 'Limit altında', upTo: LIMITS.co2Ppm.compliance },
  { key: 'over', label: 'Uyum limiti üstü', upTo: LIMITS.co2Ppm.alert },
  { key: 'alert', label: 'Alarm eşiği üstü', upTo: Number.POSITIVE_INFINITY },
] as const

export type Co2Band = (typeof CO2_BANDS)[number]

export function co2Band(ppm: number): Co2Band {
  return CO2_BANDS.find((band) => ppm < band.upTo) ?? CO2_BANDS[CO2_BANDS.length - 1]
}

// Scale used by the plan tint and the inspector bar.
export const CO2_SCALE = { min: 400, max: 2000 } as const

export function co2Position(ppm: number) {
  return Math.min(1, Math.max(0, (ppm - CO2_SCALE.min) / (CO2_SCALE.max - CO2_SCALE.min)))
}

/** Hue for the plan tint: teal for low values through amber to red-orange. */
export function co2Hue(ppm: number) {
  const t = co2Position(ppm)
  return Math.round(172 - t * 160)
}

/** Samples of one run in chronological order, including latest if missing. */
export function runSamples(history: Telemetry[], latest: Telemetry | null) {
  if (!latest) return []
  const samples = history.filter((item) => item.run_id === latest.run_id)
  if (!samples.some((item) => item.sequence === latest.sequence)) samples.push(latest)
  return samples.sort((a, b) => a.sequence - b.sequence)
}

/**
 * Rate of change per simulated minute over the last few samples of the run.
 * Returns null until two samples with distinct timestamps exist.
 */
export function ratePerMinute(samples: Telemetry[], pick: (sample: Telemetry) => number, window = 3) {
  if (samples.length < 2) return null
  const recent = samples.slice(-window)
  const first = recent[0]
  const last = recent[recent.length - 1]
  const minutes = (Date.parse(last.simulated_at) - Date.parse(first.simulated_at)) / 60000
  if (!Number.isFinite(minutes) || minutes <= 0) return null
  return (pick(last) - pick(first)) / minutes
}
