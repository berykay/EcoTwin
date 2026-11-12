import { useCallback, useEffect, useMemo, useState, type ReactNode } from 'react'
import { findRoom } from '../config/floor'
import { useFloor } from '../hooks/useFloor'
import { useTwinFeed } from '../hooks/useTwinFeed'
import { LanguageProvider } from '../i18n/LanguageProvider'
import { setAuthToken, setUnauthorizedHandler } from '../lib/api'
import { readSetting, writeSetting } from '../lib/storage'
import { USER_ROLES } from '../types/domain'
import { FloorContext, RoleContext, TwinFeedContext, type SessionInfo } from './contexts'

export function AppProviders({ children }: { children: ReactNode }) {
  return (
    <RoleProvider>
      <FloorProvider>
        <TwinFeedProvider>
          <LanguageProvider>{children}</LanguageProvider>
        </TwinFeedProvider>
      </FloorProvider>
    </RoleProvider>
  )
}

const VIEWER: SessionInfo = { role: 'viewer', roomId: null, token: null, expiresAt: null }

/** The stored session, if it is well formed and not expired. */
function savedSession(): SessionInfo | null {
  try {
    const value = JSON.parse(readSetting('session') ?? 'null') as Partial<SessionInfo> | null
    if (!value || !USER_ROLES.some((role) => role === value.role)) return null
    if (value.expiresAt && Date.parse(value.expiresAt) < Date.now()) return null
    const roomId = value.role === 'occupant' && value.roomId && findRoom(value.roomId) ? value.roomId : null
    if (value.role === 'occupant' && !roomId) return null
    // Only a token from POST /api/session counts; an unverified (preview) role signs in again.
    if (value.role !== 'viewer' && !value.token) return null
    return { role: value.role!, roomId, token: value.token ?? null, expiresAt: value.expiresAt ?? null }
  } catch {
    return null
  }
}

function RoleProvider({ children }: { children: ReactNode }) {
  const [saved] = useState(() => {
    const stored = savedSession()
    setAuthToken(stored?.token ?? null)
    return stored
  })
  const [session, setSessionState] = useState<SessionInfo>(saved ?? VIEWER)
  // The prototype asks who you are on the first visit.
  const [signInOpen, setSignInOpen] = useState(saved === null)

  const setSession = useCallback((next: SessionInfo) => {
    setAuthToken(next.token)
    setSessionState(next)
    writeSetting('session', JSON.stringify(next))
  }, [])

  // A refused token (expired, or the backend restarted): back to Viewer, and ask again.
  useEffect(() => {
    setUnauthorizedHandler(() => {
      setSession(VIEWER)
      setSignInOpen(true)
    })
    return () => setUnauthorizedHandler(null)
  }, [setSession])

  // The Operator's view gets its own tint.
  useEffect(() => { document.documentElement.dataset.role = session.role }, [session.role])

  const value = useMemo(() => ({ ...session, verified: session.token !== null, setSession, signInOpen, setSignInOpen }),
    [session, setSession, signInOpen])
  return <RoleContext.Provider value={value}>{children}</RoleContext.Provider>
}

function FloorProvider({ children }: { children: ReactNode }) {
  const floor = useFloor()
  return <FloorContext.Provider value={floor}>{children}</FloorContext.Provider>
}

function TwinFeedProvider({ children }: { children: ReactNode }) {
  const feed = useTwinFeed()
  return <TwinFeedContext.Provider value={feed}>{children}</TwinFeedContext.Provider>
}
