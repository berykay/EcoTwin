import { useTwinFeedData } from '../app/contexts'
import { AlertList } from '../components/AlertList'
import { t, type TextKey } from '../i18n'
import type { AlertCode, AlertKind } from '../types/dashboard'

/** Every Alert the backend raises: its kind (the label) and code (the condition text). */
const CONDITIONS: [AlertKind, AlertCode][] = [
  ['comfort', 'comfort'], ['co2', 'co2'], ['pm25', 'pm25'], ['window', 'window'],
  ['sensor', 'sensor_silent'], ['sensor', 'sensor_stuck'], ['anomaly', 'anomaly'], ['connection', 'connection'],
]

/** UR-AL-01..05, UR-DA-07, UR-PM-07, UR-PM-08: alerts as GET /api/alerts reports them. */
export function AlertsPage() {
  const feed = useTwinFeedData()
  return (
    <div className="page">
      <h1 className="page-title">{t('alert.title')}</h1>
      <p className="page-lead">{t('alert.lead')}</p>
      <section className="card" aria-labelledby="active-title">
        <h2 id="active-title" className="panel-title">{t('alert.active')}</h2>
        <AlertList alerts={feed.activeAlerts} empty={t('alert.none')} />
      </section>
      <section className="card" aria-labelledby="recent-title">
        <h2 id="recent-title" className="panel-title">{t('alert.recent')}</h2>
        <AlertList alerts={feed.alertChanges.slice(0, 50)} empty={t('alert.noRecent')} />
      </section>
      <section className="card" aria-labelledby="conditions-title">
        <h2 id="conditions-title" className="panel-title">{t('alert.conditions')}</h2>
        <ul className="req-list">
          {CONDITIONS.map(([kind, code]) => (
            <li key={code}><span className="req-id">{t(`alert.kind.${kind}` as TextKey)}</span>{t(`alertText.${code}` as TextKey)}</li>
          ))}
        </ul>
      </section>
    </div>
  )
}
