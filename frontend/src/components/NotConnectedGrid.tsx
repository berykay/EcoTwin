export type PendingItem = { label: string; urd: string }

/** Placeholders for URD quantities and devices; they never show a value. */
export function NotConnectedGrid({ items }: { items: PendingItem[] }) {
  return (
    <ul className="pending-grid">
      {items.map((item) => (
        <li key={item.label} className="pending-item">
          <span className="pending-label">{item.label}</span>
          <span className="pending-value" aria-hidden="true">—</span>
          <span className="pending-meta">
            <span className="pending-chip">Bağlı değil</span>
            <span className="pending-urd">{item.urd}</span>
          </span>
        </li>
      ))}
    </ul>
  )
}
