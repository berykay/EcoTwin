// Shapes of the dashboard endpoints in docs/contracts/dashboard-api.md (IF-09).
// "Planned" endpoints have a fixed shape but may not exist in the backend yet.

import type { DeviceState, RunState } from './floor'

/** Fields every run-scoped answer carries. */
type RunScoped = { run_id: string; scenario_id: string | null; state: RunState | null }

export const REASON_CODES = [
  'occupied_comfort', 'class_precondition', 'unoccupied_standby', 'window_open_ac_off',
  'co2_high', 'co2_low', 'pm25_high', 'pm25_near_limit', 'pm25_low',
  // Predictive control
  'predictive_precondition', 'class_setpoint', 'arrival_precondition', 'card_arrival', 'co2_forecast',
  'override', 'manual_schedule_on', 'manual_schedule_off',
] as const
export type ReasonCode = (typeof REASON_CODES)[number]

/** GET /api/recommendations: one command with its reason (UR-RC-01/02). */
export type Recommendation = {
  recommendation_id: number
  command_id: string
  step: number
  issued_at: string
  room_id: string
  actuator_id: string
  operating_state: DeviceState
  setpoint_c: number | null
  source: 'twin' | 'override' | 'schedule'
  /** English text; the UI builds its own text from reason_code (UR-CN-08). */
  reason: string
  reason_code: string | null
  /** The simulator reported the command as applied; only then is it "applied". */
  confirmed: boolean
  confirmed_at: string | null
}

export type RecommendationPage = RunScoped & { items: Recommendation[]; next: number }

export type AlertKind = 'comfort' | 'co2' | 'pm25' | 'window' | 'sensor' | 'anomaly' | 'connection'
/** The kind, with a Sensor Alert told apart by its cause: silent (UR-DA-07) or stuck (UR-PM-08). */
export type AlertCode = Exclude<AlertKind, 'sensor'> | 'sensor_silent' | 'sensor_stuck'

export type Alert = {
  alert_id: number
  kind: AlertKind
  code: AlertCode
  severity: 'warning' | 'critical'
  room_id: string | null
  sensor_id: string | null
  /** The Actuator of an anomaly (UR-PM-07), e.g. office-1.ac. */
  actuator_id: string | null
  message: string
  raised_at: string
  cleared_at: string | null
}

export type AlertPage = RunScoped & { items: Alert[]; active: Alert[]; next: string | null }

export type EnergyDay = {
  day: string
  total_wh: number
  rooms: Array<{ room_id: string; total_wh: number; actuators: Record<string, number> }>
}

export type EnergyReport = RunScoped & { days: EnergyDay[] }

export type RunType = 'twin' | 'baseline'

export type Run = {
  run_id: string
  scenario_id: string
  run_type: RunType
  state: RunState
  speed_up: number
  /** Wall-clock times. */
  requested_at: string | null
  started_at: string | null
  ended_at: string | null
}

export type StartedRun = { run_id: string; request_id: string; state: RunState }

export type TwinStatus = {
  active_run: string | null
  last_step: number | null
  degraded: boolean
  /** The Simulator holds the run between two steps (POST /api/runs/{id}/pause). */
  paused: boolean
  /** The run goes without the minimum step time until this step (POST /api/runs/{id}/fast-forward). */
  fast_forward_until_step: number | null
  queue: number
  dropped_messages: number
  pending_commands: number
  occupancy_step: number | null
  occupancy_skipped: number | null
  step_ms_median: number | null
  step_ms_p95: number | null
  receive_ms_median: number | null
  gap_ms_median: number | null
}

// ---- planned endpoints ----

export type SessionRole = 'operator' | 'occupant' | 'viewer'

/** POST /api/session. */
export type Session = { token: string; role: SessionRole; room_id: string | null; expires_at: string | null }

export type ControlModeSetting = 'manual' | 'rule_based' | 'predictive'

export type RoomLimits = {
  room_id: string
  comfort_min_c: number
  comfort_max_c: number
  co2_limit_ppm: number
  pm25_limit_ugm3: number
}

/** GET /api/overrides: an Occupant override and its state now (UR-RC-03..05). */
export type OverrideState = 'held' | 'pending' | 'active' | 'ended'

export type OverrideItem = {
  override_id: number
  actuator_id: string
  room_id: string
  user_id: string
  operating_state: DeviceState | null
  setpoint_c: number | null
  /** Simulated Times. */
  starts_at: string
  ends_at: string
  state: OverrideState
  ended_by: string | null
  ended_at: string | null
  command_id: string | null
  /** While the 10 min rule (UR-CN-06) holds the change. */
  held_until: string | null
}

export type OverrideList = { run_id: string | null; items: OverrideItem[] }

/** GET/PUT /api/settings. */
export type Settings = { control_mode: ControlModeSetting; override_minutes: number; rooms: RoomLimits[] }

type Pair = { twin: number | null; baseline: number | null }

/** GET /api/runs/compare. */
export type RunComparison = {
  scenario_id: string
  twin_run_id: string
  baseline_run_id: string
  /** The steps (simulated minutes) both Evaluation Logs cover, and their span in Simulated Time. */
  steps_compared: number
  /** Minutes of that span the twin never saw (skipped by a fast-forward); they are left out. */
  steps_skipped: number
  simulated_from: string
  simulated_to: string
  energy_kwh: { twin: number; baseline: number; saving_pct: number | null }
  rooms: Array<{
    room_id: string
    occupied_minutes: number
    comfort_compliance_pct: Pair
    air_quality_compliance_pct: Pair
    co2_compliance_pct: Pair
    pm25_compliance_pct: Pair
  }>
}
