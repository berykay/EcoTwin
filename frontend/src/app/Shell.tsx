import { useEffect, type ReactNode } from 'react'
import { ThemeToggle } from '../components/ThemeToggle'
import { FLOOR, findRoom } from '../config/floor'
import type { FeedState } from '../hooks/useDemoTwin'
import { formatClock } from '../lib/format'
import { roomName } from '../lib/rooms'
import { USER_ROLES, type UserRole } from '../types/domain'
import type { Telemetry } from '../types/demo'
import { useRole, useTwin } from './contexts'
import { pageHref, type PageName, type Route } from './router'

// Icon paths are drawn on a 24 x 24 grid with round strokes.
const NAV: Array<{ page: PageName; label: string; icon: string }> = [
  { page: 'floor', label: 'Kat planı', icon: 'M3 4h18v16H3zM3 11h18M10 4v7M15 11v9' },
  { page: 'history', label: 'Geçmiş', icon: 'M3 20h18M5 16l4-5 4 3 6-8' },
  { page: 'simulation', label: 'Simülasyon', icon: 'M5 4v16M19 4v16M5 8h5M14 8h5M5 16h10M14 16h5M10 6v4M14 14v4' },
  { page: 'energy', label: 'Enerji', icon: 'M13 3 5 13h6l-1 8 8-10h-6z' },
  { page: 'comparison', label: 'Karşılaştırma', icon: 'M6 20V10M12 20V4M18 20v-7' },
  { page: 'alerts', label: 'Alarmlar', icon: 'M6 16V11a6 6 0 0 1 12 0v5l2 2H4zM10 21h4' },
  { page: 'settings', label: 'Ayarlar', icon: 'M4 7h10M18 7h2M4 17h4M12 17h8M14 5v4M8 15v4' },
]

const ROLE_NOTE = 'Rol seçimi yalnız arayüz önizlemesidir; kimlik doğrulama yoktur.'
const ROLE_LABELS: Record<UserRole, string> = { operator: 'Operatör', occupant: 'Oda kullanıcısı', viewer: 'İzleyici' }

export function Shell({ route, children }: { route: Route; children: ReactNode }) {
  const { role, setRole } = useRole()
  const { latest, feed, runRestart, dismissRunRestart } = useTwin()
  const activePage: PageName | null = route.name === 'room' ? 'floor' : route.name === 'notFound' ? null : route.name
  const connected = FLOOR.rooms.filter((room) => room.demoRoomId).length

  useEffect(() => {
    const room = route.name === 'room' ? findRoom(route.roomId) : undefined
    const page = room ? roomName(room) : NAV.find((item) => item.page === activePage)?.label ?? 'Sayfa bulunamadı'
    document.title = `${page} · EcoTwin`
  }, [route, activePage])

  return (
    <div className="shell">
      <a className="skip-link" href="#main">İçeriğe geç</a>
      <header className="topbar">
        <a className="identity" href={pageHref('floor')}>
          <span className="logo" aria-hidden="true"><LogoMark /></span>
          <span>
            <span className="product">EcoTwin</span>
            <span className="product-sub">Bilgisayar Mühendisliği katı</span>
          </span>
        </a>
        <p className="sample-note"><span className="sample-chip">Örnek</span> Simülasyon verisi; gerçek sensör ya da ML tahmini değildir.</p>
        <div className="topbar-tools">
          <FeedBadge feed={feed} latest={latest} connected={connected} total={FLOOR.rooms.length} />
          <ThemeToggle />
          <label className="role-select" title={ROLE_NOTE}>
            <span className="sr-only">Rol</span>
            <select value={role} onChange={(event) => setRole(event.target.value as UserRole)} aria-describedby="role-note">
              {USER_ROLES.map((item) => <option key={item} value={item}>{ROLE_LABELS[item]}</option>)}
            </select>
          </label>
          <span id="role-note" className="sr-only">{ROLE_NOTE}</span>
        </div>
      </header>

      <nav className="nav" aria-label="Ana menü">
        <ul>
          {NAV.map(({ page, label, icon }) => (
            <li key={page}>
              <a href={pageHref(page)} aria-current={activePage === page ? 'page' : undefined}>
                <svg viewBox="0 0 24 24" aria-hidden="true"><path d={icon} /></svg>
                {label}
              </a>
            </li>
          ))}
        </ul>
      </nav>

      {runRestart && (
        <div className="banner" role="status">
          <span>Simülasyon yeniden başladı. Geçmiş ve grafik yeni oturumdan itibaren gösteriliyor.</span>
          <button type="button" onClick={dismissRunRestart}>Tamam</button>
        </div>
      )}

      <main id="main" className="content" tabIndex={-1}>{children}</main>
      <footer className="footer-line">EcoTwin · proje iskeleti ve tek oda bağlantı demosu</footer>
    </div>
  )
}

function FeedBadge({ feed, latest, connected, total }: { feed: FeedState; latest: Telemetry | null; connected: number; total: number }) {
  const text = feed === 'live' ? 'Canlı'
    : feed === 'stale' ? 'Veri eski'
    : feed === 'offline' ? 'Bağlantı yok'
    : feed === 'empty' ? 'Ölçüm bekleniyor'
    : 'Bağlanıyor'
  return (
    <p className={`feed feed-${feed}`} role="status">
      <span className="feed-dot" aria-hidden="true" />
      <span className="feed-text">Derslik 1: {text}</span>
      {latest && <span className="feed-time">sim. {formatClock(latest.simulated_at)}</span>}
      <span className="feed-rooms">{connected}/{total} oda bağlı</span>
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
