import { useEffect, useState } from 'react'

/**
 * A minimal hash router so the skeleton needs no extra dependency. Each page of
 * the URD gets one route; swap this for a router library if the app outgrows it.
 */
export type Route =
  | { name: 'floor' }
  | { name: 'room'; roomId: string }
  | { name: 'history' }
  | { name: 'simulation' }
  | { name: 'energy' }
  | { name: 'comparison' }
  | { name: 'alerts' }
  | { name: 'settings' }
  | { name: 'demo' }
  | { name: 'notFound' }

export type PageName = Exclude<Route['name'], 'room' | 'notFound'>

const PATHS: Record<PageName, string> = {
  floor: 'kat',
  history: 'gecmis',
  simulation: 'simulasyon',
  energy: 'enerji',
  comparison: 'karsilastirma',
  alerts: 'alarmlar',
  settings: 'ayarlar',
  demo: 'demo',
}

export function parseRoute(hash: string): Route {
  const parts = hash.replace(/^#\/?/, '').split('/').filter(Boolean)
  if (parts.length === 0) return { name: 'floor' }
  if (parts[0] === 'oda' && parts.length === 2) return { name: 'room', roomId: decodeURIComponent(parts[1]) }
  if (parts.length === 1) {
    const page = (Object.keys(PATHS) as PageName[]).find((name) => PATHS[name] === parts[0])
    if (page) return { name: page } as Route
  }
  return { name: 'notFound' }
}

export function pageHref(page: PageName) {
  return `#/${PATHS[page]}`
}

export function roomHref(roomId: string) {
  return `#/oda/${encodeURIComponent(roomId)}`
}

export function useRoute() {
  const [route, setRoute] = useState(() => parseRoute(window.location.hash))
  useEffect(() => {
    const onChange = () => {
      setRoute(parseRoute(window.location.hash))
      window.scrollTo(0, 0)
    }
    window.addEventListener('hashchange', onChange)
    return () => window.removeEventListener('hashchange', onChange)
  }, [])
  return route
}
