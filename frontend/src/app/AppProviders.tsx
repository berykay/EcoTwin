import { useCallback, useMemo, useState, type ReactNode } from 'react'
import { useDemoTwin } from '../hooks/useDemoTwin'
import { readSetting, writeSetting } from '../lib/storage'
import { USER_ROLES, type UserRole } from '../types/domain'
import { DemoTwinContext, RoleContext } from './contexts'

export function AppProviders({ children }: { children: ReactNode }) {
  return (
    <RoleProvider>
      <DemoTwinProvider>{children}</DemoTwinProvider>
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

function DemoTwinProvider({ children }: { children: ReactNode }) {
  const twin = useDemoTwin()
  return <DemoTwinContext.Provider value={twin}>{children}</DemoTwinContext.Provider>
}
