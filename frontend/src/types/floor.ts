// GET /api/floor: latest sensor readings and device states of every room, as the
// full-floor simulator publishes them (docs/contracts/simulator-v1.md). These
// are sensor readings, not the simulator's true values.

export type DeviceState = 'on' | 'standby'

export type FloorRoomReading = {
  room_id: string
  step: number
  simulated_at: string
  temperature_c: number | null
  relative_humidity_pct: number | null
  co2_ppm: number | null
  pm25_ugm3: number | null
  window_state: 'open' | 'closed' | null
  ac_state: DeviceState | null
  ac_setpoint_c: number | null
  vent_state: DeviceState | null
  purifier_state: DeviceState | null
  energy_wh: number | null
  /** No new reading for more than 10 s. */
  stale: boolean
}

/** A room as GET /api/floor sends it: listed even before its first reading (step is then null). */
export type FloorRoomSnapshot = Omit<FloorRoomReading, 'step' | 'simulated_at'> & {
  step: number | null
  simulated_at: string | null
}

export type FloorSnapshot = {
  run_id: string
  /** The run is followed right now and a step was acknowledged in the last 10 s. */
  live: boolean
  degraded: boolean
  rooms: FloorRoomSnapshot[]
}

/** GET /api/floor/rooms/{room_id}/history: one room, oldest reading first. */
export type RoomHistoryReading = Pick<FloorRoomReading,
  'step' | 'simulated_at' | 'temperature_c' | 'relative_humidity_pct' | 'co2_ppm' | 'pm25_ugm3'
  | 'window_state' | 'ac_state' | 'vent_state' | 'purifier_state'>

export type RoomHistory = {
  run_id: string | null
  room_id: string
  readings: RoomHistoryReading[]
}
