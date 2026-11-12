import { useEffect, useState, type CSSProperties, type ReactNode } from 'react'
import { SignInDialog } from '../components/SignInDialog'
import { ThemeToggle } from '../components/ThemeToggle'
import { FLOOR, findRoom } from '../config/floor'
import { findScenario } from '../config/scenarios'
import type { FloorReadings } from '../hooks/useFloor'
import { t, useLanguage, type TextKey } from '../i18n'
import { formatClock, formatNumber } from '../lib/format'
import { roomName } from '../lib/rooms'
import { activeRun, scenarioProgress } from '../lib/runs'
import type { Run } from '../types/dashboard'
import { useFloorData, useRole, useTwinFeedData } from './contexts'
import { pageHref, type PageName, type Route } from './router'

// Icon paths are drawn on a 24 x 24 grid with round strokes. The twin's own
// pages come first; Demo / Evaluation belongs to the simulated floor.
const NAV: Array<{ page: PageName; label: TextKey; icon: string }> = [
  { page: 'floor', label: 'nav.floor', icon: 'M3 4h18v16H3zM3 11h18M10 4v7M15 11v9' },
  { page: 'history', label: 'nav.history', icon: 'M3 20h18M5 16l4-5 4 3 6-8' },
  { page: 'energy', label: 'nav.energy', icon: 'M13 3 5 13h6l-1 8 8-10h-6z' },
  { page: 'alerts', label: 'nav.alerts', icon: 'M6 16V11a6 6 0 0 1 12 0v5l2 2H4zM10 21h4' },
  { page: 'comparison', label: 'nav.reports', icon: 'M6 20V10M12 20V4M18 20v-7' },
  { page: 'simulation', label: 'nav.whatif', icon: 'M5 4v16M19 4v16M5 8h5M14 8h5M5 16h10M14 16h5M10 6v4M14 14v4' },
  { page: 'settings', label: 'nav.settings', icon: 'M4 7h10M18 7h2M4 17h4M12 17h8M14 5v4M8 15v4' },
]
const DEMO_NAV = { page: 'demo' as const, label: 'nav.demo' as const, icon: 'M5 3v18l15-9z' }

export function Shell({ route, children }: { route: Route; children: ReactNode }) {
  const session = useRole()
  const floor = useFloorData()
  const feed = useTwinFeedData()
  const [notice, setNotice] = useState<string | null>(null)
  const activePage: PageName | null = route.name === 'room' ? 'floor' : route.name === 'notFound' ? null : route.name

  useEffect(() => {
    const room = route.name === 'room' ? findRoom(route.roomId) : undefined
    const item = [...NAV, DEMO_NAV].find((entry) => entry.page === activePage)
    const page = room ? roomName(room) : item ? t(item.label) : t('shell.notFound')
    document.title = `${page} · EcoTwin`
  }, [route, activePage])

  useEffect(() => {
    if (!notice) return
    const timer = window.setTimeout(() => setNotice(null), 6000)
    return () => window.clearTimeout(timer)
  }, [notice])

  const running = activeRun(feed.runs)
  const alertCount = feed.activeAlerts.length

  return (
    <div className="shell">
      <a className="skip-link" href="#main">{t('shell.skip')}</a>
      <header className="topbar">
        <a className="identity" href={pageHref('floor')}>
          <span className="logo" aria-hidden="true"><LogoMark /></span>
          <span>
            <span className="product">EcoTwin</span>
            <span className="product-sub">{t('shell.sub')}</span>
          </span>
        </a>
        <SimBadge run={running} floor={floor} />
        <div className="topbar-tools">
          <FeedBadge floor={floor} />
          <LanguageToggle />
          <ThemeToggle />
          <button type="button" className="session-button" onClick={() => session.setSignInOpen(true)}
            title={session.verified ? undefined : t('role.previewTitle')}>
            <span className="sr-only">{t('role.label')}: </span>
            {session.role === 'operator' ? t('role.operator')
              : session.role === 'viewer' ? t('role.viewer')
              : t('role.occupant', { room: roomLabel(session.roomId) })}
            {!session.verified && session.role !== 'viewer' && <span className="preview-chip">{t('role.preview')}</span>}
          </button>
        </div>
      </header>

      <nav className="nav" aria-label={t('nav.main')}>
        <ul>
          {NAV.map((item) => (
            <NavItem key={item.page} {...item} active={activePage === item.page}
              count={item.page === 'alerts' && alertCount > 0 ? alertCount : undefined} />
          ))}
          <li className="nav-sep" aria-hidden="true" />
          <NavItem {...DEMO_NAV} active={activePage === 'demo'} />
        </ul>
      </nav>

      {floor.degraded && <p className="banner banner-bad" role="alert">{t('feed.degradedTitle')}</p>}
      <main id="main" className="content" tabIndex={-1}>{children}</main>
      <footer className="footer-line">{t('shell.footer')}</footer>
      {notice && <p className="toast" role="status">{notice}</p>}
      {session.signInOpen && <SignInDialog onNotice={setNotice} />}
    </div>
  )
}

function roomLabel(roomId: string | null) {
  const room = roomId ? findRoom(roomId) : undefined
  return room ? roomName(room, true) : roomId ?? ''
}

function NavItem({ page, label, icon, active, count }: { page: PageName; label: TextKey; icon: string; active: boolean; count?: number }) {
  return (
    <li>
      <a href={pageHref(page)} aria-current={active ? 'page' : undefined}>
        <svg viewBox="0 0 24 24" aria-hidden="true"><path d={icon} /></svg>
        <span>{t(label)}</span>
        {count !== undefined && <span className="nav-count">{count}</span>}
      </a>
    </li>
  )
}

function LanguageToggle() {
  const { lang, setLang } = useLanguage()
  return (
    <button type="button" className="theme-toggle lang-toggle" onClick={() => setLang(lang === 'tr' ? 'en' : 'tr')}
      aria-label={t('lang.aria')} lang={lang === 'tr' ? 'en' : 'tr'}>
      {lang === 'tr' ? 'EN' : 'TR'}
    </button>
  )
}

/** The run at a glance, linking to Demo / Evaluation; a twin run shows how much of the week is simulated. */
function SimBadge({ run, floor }: { run: Run | null; floor: FloorReadings }) {
  const scenario = findScenario(run?.scenario_id)
  const progress = run?.run_type === 'twin' && run.state === 'running' && scenario && floor.runId === run.run_id && floor.simulatedAt
    ? scenarioProgress(scenario, floor.simulatedAt) : null
  const text = !run ? t('sim.badgeIdle')
    : run.state === 'requested' ? t('sim.badgeRequested')
    : run.run_type === 'twin' && floor.runId === run.run_id && floor.paused ? t('sim.badgePaused')
    : run.run_type === 'baseline' ? t('sim.badgeBaseline')
    : progress === null ? t('sim.badge', { speed: run.speed_up })
    : t('sim.badgeProgress', { speed: run.speed_up, pct: formatNumber(progress * 100) })
  return (
    <a className={`sim-badge${run ? ' running' : ''}`} href={pageHref('demo')} title={t('sim.badgeTitle')}
      style={progress === null ? undefined : { '--progress': `${progress * 100}%` } as CSSProperties}>
      {text}
    </a>
  )
}

/** Floor status: live while the run steps and at least one room has a fresh reading. */
function FeedBadge({ floor }: { floor: FloorReadings }) {
  const readings = Object.values(floor.rooms)
  const fresh = readings.filter((reading) => !reading.stale).length
  const feed = floor.offline ? 'offline' : floor.degraded ? 'offline' : fresh > 0 ? 'live' : readings.length > 0 ? 'stale' : 'empty'
  const state = floor.offline ? t('feed.offline') : floor.degraded ? t('feed.degraded')
    : { live: t('feed.live'), stale: t('feed.stale'), empty: t('feed.empty'), offline: '' }[feed]
  return (
    <p className={`feed feed-${feed}`} role="status">
      <span className="feed-dot" aria-hidden="true" />
      <span className="feed-text">{t('feed.label', { state })}</span>
      {floor.simulatedAt && <span className="feed-time">{t('feed.sim', { time: formatClock(floor.simulatedAt) })}</span>}
      <span className="feed-rooms">{t('feed.rooms', { fresh, all: FLOOR.rooms.length })}</span>
    </p>
  )
}

function LogoMark() {
  return (
    <svg viewBox="0 0 28 28" fill="none">
      <path d="M20.9 6.2c-8.3.2-13.5 3.8-13.5 9.7 0 3.3 2.2 5.8 5.5 5.8 6.2 0 8-8.2 8-15.5Z" fill="currentColor" />
      <path d="M7 22c2.1-5.4 5.8-8.8 11.2-10.8" stroke="var(--accent)" strokeWidth="1.8" strokeLinecap="round" />
    </svg>
  )
}
