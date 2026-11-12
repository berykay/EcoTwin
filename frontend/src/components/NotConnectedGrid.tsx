import { t, type TextKey } from '../i18n'

export type PendingItem = { label: TextKey; urd: string }

/** Placeholders for URD items whose endpoint is not built yet; they never show a value. */
export function NotConnectedGrid({ items }: { items: PendingItem[] }) {
  return (
    <ul className="pending-grid">
      {items.map((item) => (
        <li key={item.label} className="pending-item">
          <span className="pending-label">{t(item.label)}</span>
          <span className="pending-value" aria-hidden="true">—</span>
          <span className="pending-meta">
            <span className="pending-chip">{t('plan.notConnected')}</span>
            <span className="pending-urd">{item.urd}</span>
          </span>
        </li>
      ))}
    </ul>
  )
}
