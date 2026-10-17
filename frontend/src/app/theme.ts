import { useCallback, useEffect, useState } from 'react'
import { readSetting, writeSetting } from '../lib/storage'

export type Theme = 'light' | 'dark'

const darkQuery = () => window.matchMedia('(prefers-color-scheme: dark)')

function savedTheme(): Theme | null {
  const value = readSetting('theme')
  return value === 'light' || value === 'dark' ? value : null
}

/**
 * Light/dark theme. Until the user picks one the system preference is followed
 * (CSS handles that without data-theme); a pick is stored per browser and
 * applied as data-theme on <html>. index.html applies it before first paint.
 */
export function useTheme() {
  const [chosen, setChosen] = useState<Theme | null>(savedTheme)
  const [systemDark, setSystemDark] = useState(() => darkQuery().matches)

  useEffect(() => {
    const query = darkQuery()
    const onChange = (event: MediaQueryListEvent) => setSystemDark(event.matches)
    query.addEventListener('change', onChange)
    return () => query.removeEventListener('change', onChange)
  }, [])

  useEffect(() => {
    if (chosen) document.documentElement.dataset.theme = chosen
    else delete document.documentElement.dataset.theme
  }, [chosen])

  const theme: Theme = chosen ?? (systemDark ? 'dark' : 'light')
  const toggle = useCallback(() => {
    const next: Theme = theme === 'dark' ? 'light' : 'dark'
    setChosen(next)
    writeSetting('theme', next)
  }, [theme])

  return { theme, toggle }
}
