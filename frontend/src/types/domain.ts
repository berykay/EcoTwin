// Product domain types named after the URD glossary (section 1.3.1). They are a
// starting point for the frontend; the backend contract is not fixed yet (see
// docs/contracts/), so field names may change when it is. The working demo uses
// the separate, narrower types in demo.ts.

export const USER_ROLES = ['operator', 'occupant', 'viewer'] as const
/** URD 2.4: Operator manages the twin, Occupant uses a room, Viewer only reads. */
export type UserRole = (typeof USER_ROLES)[number]

export type RoomKind = 'head' | 'office' | 'classroom'
export type RoomId = string

/** Room Quantity: a measured value of a room. Lighting is Won't Have in the URD, so there is no illuminance. */
export type RoomQuantity = 'temperature' | 'humidity' | 'co2' | 'pm25'

export type ActuatorKind = 'ac' | 'purifier' | 'ventilation'
/** Operating State: On State (running at its commanded level) or Standby. */
export type OperatingState = 'on' | 'standby'

export type Actuator = {
  roomId: RoomId
  kind: ActuatorKind
  state: OperatingState
  /** Air conditioner only, °C, limited to the setpoint range. */
  setpointC?: number
}

export type OccupancyState = 'occupied' | 'unoccupied'

export type ControlMode = 'manual' | 'rule' | 'predictive'

export type AlertKind = 'comfort' | 'airQuality' | 'anomaly' | 'sensor' | 'connection' | 'window' | 'maintenance'

export type Alert = {
  id: string
  roomId: RoomId
  kind: AlertKind
  raisedAt: string
  clearedAt: string | null
}

/** One Recommendation is attached to each Command (UR-RC-01). */
export type Recommendation = {
  commandId: string
  roomId: RoomId
  actuator: ActuatorKind
  value: OperatingState | number
  reason: string
  issuedAt: string
}

/** A time-limited occupant override; automatic control resumes after it (UR-RC-03/04). */
export type Override = {
  roomId: RoomId
  actuator: ActuatorKind
  value: OperatingState | number
  userRole: UserRole
  startsAt: string
  endsAt: string
}
