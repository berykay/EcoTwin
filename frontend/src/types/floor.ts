// GET /api/floor: latest sensor readings, device states and occupancy estimate of
// every room (docs/contracts/dashboard-api.md). These are sensor readings, not
// the simulator's true values.

import type { RoomKind } from './domain'

export type DeviceState = 'on' | 'standby'
export type RunState = 'requested' | 'running' | 'finished' | 'rejected' | 'failed'

export type FloorRoomReading = {
  room_id: string
  kind: RoomKind
  name_tr: string
  name_en: string
  capacity: number
  step: number
  simulated_at: string
  temperature_c: number | null
  relative_humidity_pct: number | null
  co2_ppm: number | null
  pm25_ugm3: number | null
  /** Simulated seconds this room's newest reading lags the floor's newest reading. */
  data_age_s: number | null
  /** Data Age of each Room Quantity; a silent sensor shows here before the room does. */
  quantity_age_s: Record<string, number>
  /** Quantities whose own reading is older than 60 simulated seconds. */
  stale_quantities: string[]
  window_state: 'open' | 'closed' | null
  ac_state: DeviceState | null
  ac_setpoint_c: number | null
  /** Always null in offices (no ventilation unit). */
  vent_state: DeviceState | null
  purifier_state: DeviceState | null
  /** Energy the room's devices used in the last step (not a total). */
  energy_wh: number | null
  /** Occupancy estimate; null in the first ~30 simulated minutes ("no estimate", not "empty"). */
  headcount: number | null
  occupancy_state: 'occupied' | 'unoccupied' | null
  occupancy_low_confidence: boolean | null
  /** CO₂ mass-balance headcount of a classroom in session (UR-OC-07); null otherwise. */
  co2_headcount: number | null
  occupancy_at: string | null
  /** No reading for more than 60 simulated seconds, or the floor feed is not live. */
  stale: boolean
}

/** A room as GET /api/floor sends it: listed even before its first reading (step is then null). */
export type FloorRoomSnapshot = Omit<FloorRoomReading, 'step' | 'simulated_at'> & {
  step: number | null
  simulated_at: string | null
}

export type FloorSnapshot = {
  run_id: string
  scenario_id: string | null
  state: RunState | null
  step: number | null
  simulated_at: string | null
  /** The run is followed right now and a step was acknowledged in the last 10 s (or it is paused). */
  live: boolean
  /** No connection to the simulator; devices keep their last setting (UR-CN-07). */
  degraded: boolean
  /** The Simulator holds the run between two steps; the readings are current. */
  paused?: boolean
  rooms: FloorRoomSnapshot[]
}

/** GET /api/floor/rooms/{room_id}/history: one room, oldest reading first. */
export type RoomHistoryReading = Pick<FloorRoomReading,
  'step' | 'simulated_at' | 'temperature_c' | 'relative_humidity_pct' | 'co2_ppm' | 'pm25_ugm3'
  | 'window_state' | 'ac_state' | 'ac_setpoint_c' | 'vent_state' | 'purifier_state' | 'headcount'>

export type RoomHistory = {
  run_id: string | null
  room_id: string
  readings: RoomHistoryReading[]
}

/** A Room Quantity the history view plots (GET /api/rooms/{room_id}/history). */
export type HistoryQuantity = 'temperature_c' | 'co2_ppm' | 'pm25_ugm3' | 'relative_humidity_pct'

/** The Comfort Band (low and high) or an air-quality limit (high only) of a quantity. */
export type HistoryLimits = { kind: 'comfort_band' | 'air_quality'; low: number | null; high: number }

/** A simulated time span; `from` is the start of its first minute, `to` the end of its last. */
export type TimeSpan = { from: string; to: string }

/** One bucket of `bucket_minutes` ending at simulated_at: mean, min and max of the readings. */
export type HistoryPoint = { simulated_at: string; value: number; min: number; max: number }

/** Consecutive minutes on one side of the limits; extreme is the highest (above) or lowest (below) reading. */
export type HistoryPeriod = TimeSpan & { minutes: number; side: 'above' | 'below'; extreme: number }

export type QuantityHistory = {
  run_id: string
  scenario_id: string
  state: string
  room_id: string
  quantity: HistoryQuantity
  /** null for the humidity: the URD gives it no limit. */
  limits: HistoryLimits | null
  /** First and last minute of the run's data; null when it has none. */
  available: TimeSpan | null
  /** The time frame served. */
  from: string | null
  to: string | null
  bucket_minutes: number
  points: HistoryPoint[]
  /** Periods outside the limits, at full (one-minute) resolution. */
  outside: HistoryPeriod[]
  outside_minutes: number
  minutes_with_data: number
  /** On (device) and Open (window) intervals; a device the Room lacks is missing. */
  states: Partial<Record<'ac' | 'vent' | 'purifier' | 'window', TimeSpan[]>>
}
