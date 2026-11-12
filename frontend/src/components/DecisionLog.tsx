import { roomHref } from '../app/router'
import { t, type TextKey } from '../i18n'
import { formatDayClock, formatNumber } from '../lib/format'
import { actuatorText, deviceText, reasonText } from '../lib/labels'
import { roomNameById } from '../lib/rooms'
import type { Recommendation } from '../types/dashboard'

/**
 * Commands of the twin with their reason (UR-RC-01/02), newest first. A change
 * shows as applied only once the simulator confirmed it.
 */
export function DecisionLog({ items, limit = 12, showRoom = true }: { items: Recommendation[]; limit?: number; showRoom?: boolean }) {
  const shown = items.slice(-limit).reverse()
  if (shown.length === 0) return <p className="muted">{t('log.empty')}</p>
  return (
    <ol className="log">
      {shown.map((item) => (
        <li key={item.recommendation_id}>
          <time className="log-time" dateTime={item.issued_at}>{formatDayClock(item.issued_at)}</time>
          <div className="log-body">
            <p className="log-what">
              {showRoom && <><a href={roomHref(item.room_id)}>{roomNameById(item.room_id, true)}</a> · </>}
              {actuatorText(item.actuator_id)}: <b>{deviceText(item.operating_state)}</b>
              {item.setpoint_c !== null && item.operating_state === 'on' && ` · ${formatNumber(item.setpoint_c, 1)} °C`}
            </p>
            <p className="log-why">{reasonText(item)}</p>
          </div>
          <div className="log-tags">
            <span className={`tag tag-${item.source}`}>{t(`source.${item.source}` as TextKey)}</span>
            <span className={`tag ${item.confirmed ? 'tag-ok' : 'tag-wait'}`}>{t(item.confirmed ? 'log.confirmed' : 'log.pending')}</span>
          </div>
        </li>
      ))}
    </ol>
  )
}
