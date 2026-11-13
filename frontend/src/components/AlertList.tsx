import { roomHref } from '../app/router'
import { t, type TextKey } from '../i18n'
import { formatDateTime } from '../lib/format'
import { roomNameById } from '../lib/rooms'
import type { Alert } from '../types/dashboard'

/** Alerts as the backend raised them; this list only shows them. */
export function AlertList({ alerts, empty, showRoom = true }: { alerts: Alert[]; empty: string; showRoom?: boolean }) {
  if (alerts.length === 0) return <p className="muted">{empty}</p>
  return (
    <ul className="alert-list">
      {alerts.map((alert) => (
        <li key={alert.alert_id} className={`alert-item ${alert.severity} ${alert.cleared_at ? 'cleared' : ''}`}>
          <span className="alert-kind">{t(`alert.kind.${alert.kind}` as TextKey)}</span>
          <div>
            <p className="alert-head">
              {showRoom && (alert.room_id
                ? <a href={roomHref(alert.room_id)}>{roomNameById(alert.room_id)}</a>
                : <span>{t('alert.floor')}</span>)}
              <span className={`tag ${alert.severity === 'critical' ? 'tag-bad' : 'tag-warn'}`}>{t(`severity.${alert.severity}` as TextKey)}</span>
            </p>
            {/* The backend message is English; the shown text comes from the kind (UR-CN-08). */}
            <p className="alert-message" title={alert.message}>
              {t(`alertText.${alert.kind}` as TextKey)}{alert.sensor_id && <span className="mono"> · {alert.sensor_id}</span>}
            </p>
            <p className="alert-time">
              {t('alert.raised', { time: formatDateTime(alert.raised_at) })}
              {alert.cleared_at && ` · ${t('alert.cleared', { time: formatDateTime(alert.cleared_at) })}`}
            </p>
          </div>
        </li>
      ))}
    </ul>
  )
}
