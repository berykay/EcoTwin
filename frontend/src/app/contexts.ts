import { createContext, useContext } from 'react'
import type { useDemoTwin } from '../hooks/useDemoTwin'
import type { UserRole } from '../types/domain'

export type RoleState = { role: UserRole; setRole: (role: UserRole) => void }
export const RoleContext = createContext<RoleState | null>(null)

/** One shared poll of the demo API, used by every page that shows Classroom 1. */
export type DemoTwin = ReturnType<typeof useDemoTwin>
export const DemoTwinContext = createContext<DemoTwin | null>(null)

export function useRole() {
  const value = useContext(RoleContext)
  if (!value) throw new Error('useRole must be used inside AppProviders')
  return value
}

export function useTwin() {
  const value = useContext(DemoTwinContext)
  if (!value) throw new Error('useTwin must be used inside AppProviders')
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
