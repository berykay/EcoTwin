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
