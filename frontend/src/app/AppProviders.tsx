import { useCallback, useMemo, useState, type ReactNode } from 'react'
import { useFloor } from '../hooks/useFloor'
import { readSetting, writeSetting } from '../lib/storage'
import { USER_ROLES, type UserRole } from '../types/domain'
import { FloorContext, RoleContext } from './contexts'

export function AppProviders({ children }: { children: ReactNode }) {
  return (
    <RoleProvider>
      <FloorProvider>{children}</FloorProvider>
    </RoleProvider>
  )
}

function RoleProvider({ children }: { children: ReactNode }) {
  const [role, setRoleState] = useState<UserRole>(() => {
    const saved = readSetting('role')
    return USER_ROLES.find((item) => item === saved) ?? 'operator'
  })
  const setRole = useCallback((next: UserRole) => {
    setRoleState(next)
    writeSetting('role', next)
  }, [])
  const value = useMemo(() => ({ role, setRole }), [role, setRole])
  return <RoleContext.Provider value={value}>{children}</RoleContext.Provider>
}

function FloorProvider({ children }: { children: ReactNode }) {
  const floor = useFloor()
  return <FloorContext.Provider value={floor}>{children}</FloorContext.Provider>
}
