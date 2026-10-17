import { useCallback, useEffect, useState } from 'react'
import type { Dispatch, SetStateAction } from 'react'
import './App.css'

type Health = { status: string; service: string }
type Readiness = { status: string; database: string; mqtt: string }
type RequestState<T> = { data: T | null; loading: boolean; error: string | null }
const initialState = { data: null, loading: true, error: null }

function requestStatus() {
  return Promise.allSettled([
    fetch('/api/health').then(async (response) => {
      if (!response.ok) throw new Error(`HTTP ${response.status}`)
      return (await response.json()) as Health
    }),
    fetch('/api/health/ready').then(async (response) => {
      if (!response.ok && response.status !== 503) throw new Error(`HTTP ${response.status}`)
      return (await response.json()) as Readiness
    }),
  ])
}

function applyResults(
  results: Awaited<ReturnType<typeof requestStatus>>,
  setHealth: Dispatch<SetStateAction<RequestState<Health>>>,
  setReadiness: Dispatch<SetStateAction<RequestState<Readiness>>>,
) {
  const [healthResult, readinessResult] = results
  setHealth(healthResult.status === 'fulfilled'
    ? { data: healthResult.value, loading: false, error: null }
    : { data: null, loading: false, error: 'Backend bağlantısı kurulamadı.' })
  setReadiness(readinessResult.status === 'fulfilled'
    ? { data: readinessResult.value, loading: false, error: null }
    : { data: null, loading: false, error: 'Hazırlık durumu alınamadı.' })
}

function stateLabel(value: string) {
  if (value === 'ok') return 'Hazır'
  if (value === 'degraded') return 'Kısmi'
  return value
}

function App() {
  const [health, setHealth] = useState<RequestState<Health>>(initialState)
  const [readiness, setReadiness] = useState<RequestState<Readiness>>(initialState)
  const [refreshing, setRefreshing] = useState(false)

  const refresh = useCallback(async () => {
    setRefreshing(true)
    setHealth((current) => ({ ...current, loading: true, error: null }))
    setReadiness((current) => ({ ...current, loading: true, error: null }))
    applyResults(await requestStatus(), setHealth, setReadiness)
    setRefreshing(false)
  }, [setHealth, setReadiness])

  useEffect(() => {
    void requestStatus().then((results) => applyResults(results, setHealth, setReadiness))
  }, [setHealth, setReadiness])

  return (
    <main className="page-shell">
      <header className="topbar">
        <a className="brand" href="/" aria-label="EcoTwin ana sayfa">
          <span className="brand-mark" aria-hidden="true">E</span><span>EcoTwin</span>
        </a>
        <span className="project-label">Okul projesi</span>
      </header>

      <section className="intro" aria-labelledby="page-title">
        <p className="eyebrow">SİSTEM DURUMU</p>
        <h1 id="page-title">EcoTwin’e hoş geldin</h1>
        <p className="intro-copy">Servis bağlantılarını buradan kontrol edebilirsin.</p>
      </section>

      <section className="status-panel" aria-label="Servis durumları">
        <div className="panel-heading">
          <div><h2>Bağlantı durumu</h2><p>Backend servisinden alınan anlık bilgiler</p></div>
          <button type="button" onClick={() => void refresh()} disabled={refreshing}>
            {refreshing ? 'Yenileniyor…' : 'Yenile'}
          </button>
        </div>
        <div className="status-list">
          <StatusRow title="Backend" state={health.data?.status}
            detail={health.data?.service ?? health.error ?? 'Durum kontrol ediliyor'} loading={health.loading} />
          <StatusRow title="Hazırlık" state={readiness.data?.status}
            detail={readiness.error ?? (readiness.data ? `Veritabanı: ${readiness.data.database} · MQTT: ${readiness.data.mqtt}` : 'Durum kontrol ediliyor')}
            loading={readiness.loading} />
        </div>
      </section>
      <footer>EcoTwin · Geliştirme aşamasında</footer>
    </main>
  )
}

function StatusRow({ title, state, detail, loading }: { title: string; state?: string; detail: string; loading: boolean }) {
  const tone = loading ? 'pending' : state === 'ok' ? 'ok' : state === 'degraded' ? 'warning' : 'error'
  const label = loading ? 'Kontrol ediliyor' : state ? stateLabel(state) : 'Ulaşılamıyor'
  return (
    <article className="status-row">
      <div className="status-copy"><h3>{title}</h3><p>{detail}</p></div>
      <span className={`status-badge ${tone}`}><span className="status-dot" aria-hidden="true" />{label}</span>
    </article>
  )
}

export default App
