// Mirrors docs/contracts/simulation-v1.md.

export type SimulationInputs = {
  people: number
  ventilation_on: boolean
  window_open: boolean
  outdoor_temperature_c: number
  heating_w: number
}

export type InputKey = keyof SimulationInputs

export type Range = [number, number]

export type SimulationDefaults = {
  model: string
  rooms: string[]
  inputs: SimulationInputs
  bounds: {
    minutes: Range
    people: Range
    outdoor_temperature_c: Range
    heating_w: Range
    start_co2_ppm: Range
    start_temperature_c: Range
  }
  parameters: Record<string, number>
  limits: { co2_compliance_ppm: number; co2_alert_ppm: number; comfort_min_c: number; comfort_max_c: number }
}

/** One variant change: the given inputs replace the baseline over [from_minute, to_minute). */
export type SimulationChange = Partial<SimulationInputs> & { from_minute: number; to_minute: number }

export type ForecastRequest = {
  room_id: string
  minutes: number
  start: { co2_ppm: number; temperature_c: number }
  baseline: SimulationInputs
  changes: SimulationChange[]
}

export type ForecastPoint = { minute: number; co2_ppm: number; temperature_c: number }

export type ForecastSummary = {
  max_co2_ppm: number
  end_co2_ppm: number
  minutes_above_co2_compliance: number
  minutes_above_co2_alert: number
  min_temperature_c: number
  max_temperature_c: number
  end_temperature_c: number
  minutes_outside_comfort: number
}

export type ForecastScenario = { points: ForecastPoint[]; summary: ForecastSummary }

export type ForecastResponse = {
  model: string
  room_id: string
  minutes: number
  baseline: ForecastScenario
  variant: ForecastScenario
}
