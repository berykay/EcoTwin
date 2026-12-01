import { createContext, useContext } from 'react'
import type { FloorReadings } from '../hooks/useFloor'
import type { TwinFeed } from '../hooks/useTwinFeed'
import type { UserRole } from '../types/domain'

export type SessionInfo = {
  role: UserRole
  /** The occupant's own room; null for the other roles. */
  roomId: string | null
  /** Bearer token from POST /api/session; null for the Viewer and for a preview role (no such endpoint). */
  token: string | null
  expiresAt: string | null
}

export type RoleState = SessionInfo & {
  /** The server checked the password and issued a token. */
  verified: boolean
  setSession: (session: SessionInfo) => void
  signInOpen: boolean
  setSignInOpen: (open: boolean) => void
}

export const RoleContext = createContext<RoleState | null>(null)

/** One shared poll of GET /api/floor: the sensor readings of every room. */
export const FloorContext = createContext<FloorReadings | null>(null)

/** One shared poll of decisions, alerts and runs. */
export const TwinFeedContext = createContext<TwinFeed | null>(null)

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

export function useTwinFeedData() {
  const value = useContext(TwinFeedContext)
  if (!value) throw new Error('useTwinFeedData must be used inside AppProviders')
  return value
}

/**
 * UI-level permissions from URD section 2.4 and the team rules: only a room's
 * own occupant overrides its devices; the Operator changes settings and runs
 * but never overrides. This only hides controls; enforcement (UR-CN-05) is the
 * backend's.
 */
export const can = {
  overrideRoom: (session: Pick<SessionInfo, 'role' | 'roomId'>, roomId: string) =>
    session.role === 'occupant' && session.roomId === roomId,
  changeSettings: (role: UserRole) => role === 'operator',
  controlRuns: (role: UserRole) => role === 'operator',
}
