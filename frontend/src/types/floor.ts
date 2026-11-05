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

export type FloorSnapshot = {
  run_id: string | null
  rooms: FloorRoomReading[]
}
