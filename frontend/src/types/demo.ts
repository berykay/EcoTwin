export type Telemetry = {
  schema_version: 1
  scenario_id: 'demo-v1'
  run_id: string
  room_id: 'demo-room'
  sequence: number
  simulated_at: string
  temperature_c: number
  co2_ppm: number
  ventilation_on: boolean
  last_command_id: string | null
  received_at: string
}

export type DemoRoom = {
  room_id: 'demo-room'
  name: 'Örnek Derslik'
  demo: true
  latest: Telemetry | null
  history: Telemetry[]
  stale: boolean
}

export type VentilationCommand = {
  command_id: string
  status: 'published'
  enabled: boolean
}
