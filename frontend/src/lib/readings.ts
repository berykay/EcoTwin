import { LIMITS } from '../config/limits'
import type { FloorRoomReading } from '../types/floor'

// Heat-map colour of a room on the floor plan and the room cards. The colour
// follows the value continuously, so two rooms at 21 and 23.5 °C look
// different; the anchors sit on the URD limits in config/limits.ts. Values are
// sensor readings and the occupancy estimate, as EcoTwin sees them.

export const LAYERS = ['temp', 'co2', 'pm25', 'occupancy'] as const
export type Layer = (typeof LAYERS)[number]

/** hue, saturation %, lightness % */
type Hsl = [number, number, number]
/** value, hue, saturation %, lightness % */
type Stop = [number, ...Hsl]

const { min: COMFORT_MIN, max: COMFORT_MAX } = LIMITS.comfortBandC
/** CO₂ below this reads as fresh air (prototype). */
const CO2_FRESH = 800

const GREEN: Hsl = [140, 55, 46]
const YELLOW: Hsl = [62, 80, 50]
const ORANGE: Hsl = [32, 90, 52]
const RED: Hsl = [4, 78, 50]

const SCALES: Record<Exclude<Layer, 'occupancy'>, Stop[]> = {
  // Cold blue below the comfort band, green inside it, warm colours above it.
  temp: [
    [12, 232, 72, 52], [16, 205, 75, 52], [COMFORT_MIN, 172, 60, 42],
    [(COMFORT_MIN + COMFORT_MAX) / 2, ...GREEN], [COMFORT_MAX, 75, 70, 46], [26, ...ORANGE], [30, ...RED],
  ],
  co2: [[420, ...GREEN], [CO2_FRESH, ...YELLOW], [LIMITS.co2Ppm.compliance, ...ORANGE], [LIMITS.co2Ppm.alert + 300, ...RED]],
  pm25: [[0, ...GREEN], [LIMITS.pm25UgM3.purifierOff, ...YELLOW], [LIMITS.pm25UgM3.compliance, ...ORANGE], [LIMITS.pm25UgM3.alert, ...RED]],
}

/** Ticks of the legend: the URD limits. */
const TICKS: Record<Exclude<Layer, 'occupancy'>, number[]> = {
  temp: [12, 16, COMFORT_MIN, COMFORT_MAX, 30],
  co2: [420, CO2_FRESH, LIMITS.co2Ppm.compliance, LIMITS.co2Ppm.alert + 300],
  pm25: [0, LIMITS.pm25UgM3.purifierOff, LIMITS.pm25UgM3.compliance, LIMITS.pm25UgM3.alert],
}

const UNITS: Record<Exclude<Layer, 'occupancy'>, string> = { temp: '°C', co2: 'ppm', pm25: 'µg/m³' }

/** Occupancy is violet, apart from the blue of Operator mode and the cold end of the temperature scale. */
const OCCUPANCY: Stop[] = [[0, 270, 45, 72], [1, 270, 55, 46]]

const hsl = ([, h, s, l]: Stop) => `hsl(${Math.round(h)} ${Math.round(s)}% ${Math.round(l)}%)`

function colourAt(stops: Stop[], value: number) {
  if (value <= stops[0][0]) return hsl(stops[0])
  for (let index = 1; index < stops.length; index++) {
    const [to, from] = [stops[index], stops[index - 1]]
    if (value <= to[0]) {
      const share = (value - from[0]) / (to[0] - from[0])
      return hsl(from.map((part, i) => part + (to[i] - part) * share) as Stop)
    }
  }
  return hsl(stops[stops.length - 1])
}

/** colour: the heat-map colour; empty: a room estimated empty; unknown: no value (no estimate yet). */
export type Tint = { kind: 'colour'; colour: string } | { kind: 'empty' } | { kind: 'unknown' }

export function tint(layer: Layer, reading: FloorRoomReading, capacity: number): Tint {
  if (layer === 'occupancy') {
    if (reading.headcount === null || reading.occupancy_state === null) return { kind: 'unknown' }
    if (reading.occupancy_state === 'unoccupied') return { kind: 'empty' }
    return { kind: 'colour', colour: colourAt(OCCUPANCY, Math.min(1, reading.headcount / Math.max(1, capacity))) }
  }
  const value = layer === 'temp' ? reading.temperature_c : layer === 'co2' ? reading.co2_ppm : reading.pm25_ugm3
  return value === null ? { kind: 'unknown' } : { kind: 'colour', colour: colourAt(SCALES[layer], value) }
}

/** The legend bar: a CSS gradient and its ticks (positions in per cent). Null for occupancy, which has words. */
export function scaleLegend(layer: Layer) {
  if (layer === 'occupancy') return null
  const stops = SCALES[layer]
  const [low, high] = [stops[0][0], stops[stops.length - 1][0]]
  const at = (value: number) => ((value - low) / (high - low)) * 100
  const gradient = `linear-gradient(90deg, ${stops
    .map((stop) => `color-mix(in srgb, ${hsl(stop)} var(--tint), var(--surface)) ${at(stop[0]).toFixed(1)}%`).join(', ')})`
  return { gradient, ticks: TICKS[layer].map((value) => ({ at: at(value), value })), unit: UNITS[layer] }
}

/** Colour of an occupied room at a share of its capacity, for the occupancy legend. */
export const occupancyColour = (share: number) => colourAt(OCCUPANCY, share)
