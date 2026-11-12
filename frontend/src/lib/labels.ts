import { t, type TextKey } from '../i18n'
import { REASON_CODES, type Recommendation } from '../types/dashboard'
import type { DeviceState, FloorRoomReading } from '../types/floor'

export function deviceText(state: DeviceState | null) {
  return state === null ? '—' : t(state === 'on' ? 'state.on' : 'state.standby')
}

export function windowText(state: FloorRoomReading['window_state']) {
  return state === null ? '—' : t(state === 'open' ? 'window.open' : 'window.closed')
}

/** "Occupied · 3" / "Empty" / "No estimate" (UR-OC-01; null is not "empty"). */
export function occupancyText(reading: Pick<FloorRoomReading, 'headcount' | 'occupancy_state'>) {
  if (reading.headcount === null || reading.occupancy_state === null) return t('occ.unknown')
  return reading.occupancy_state === 'occupied' ? `${t('occ.occupied')} · ${reading.headcount}` : t('occ.unoccupied')
}

/** Text of a recommendation in the chosen language, built from reason_code (UR-CN-08). */
export function reasonText(item: Pick<Recommendation, 'reason_code' | 'reason'>) {
  const code = REASON_CODES.find((known) => known === item.reason_code)
  return code ? t(`reason.${code}` as TextKey) : item.reason
}

const ACTUATOR_KEYS: Record<string, TextKey> = { ac: 'dev.ac', vent: 'dev.vent', purifier: 'dev.purifier' }

/** "classroom-1.vent" → "Ventilation". */
export function actuatorText(actuatorId: string) {
  const kind = actuatorId.slice(actuatorId.lastIndexOf('.') + 1)
  return kind in ACTUATOR_KEYS ? t(ACTUATOR_KEYS[kind]) : kind
}
