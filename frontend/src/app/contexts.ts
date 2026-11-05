import { createContext, useContext } from 'react'
import type { FloorReadings } from '../hooks/useFloor'
import type { UserRole } from '../types/domain'

export type RoleState = { role: UserRole; setRole: (role: UserRole) => void }
export const RoleContext = createContext<RoleState | null>(null)

/** One shared poll of GET /api/floor: the sensor readings of every room. */
export const FloorContext = createContext<FloorReadings | null>(null)

export function useRole() {
  const value = useContext(RoleContext)
  if (!value) throw new Error('useRole must be used inside AppProviders')
  return value
}

export function useFloorData() {
  const value = useContext(FloorContext)
  if (!value) throw new Error('useFloorData must be used inside AppProviders')
  return value
}

/**
 * UI-level permissions from URD section 2.4. This only hides controls in the
 * preview; real enforcement (UR-CN-05) belongs to the backend.
 */
export const can = {
  controlDevices: (role: UserRole) => role !== 'viewer',
  changeSettings: (role: UserRole) => role === 'operator',
}
