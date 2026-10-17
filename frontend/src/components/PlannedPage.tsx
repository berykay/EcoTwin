import type { ReactNode } from 'react'

export type Requirement = { id: string; text: string }

type Props = {
  title: string
  description: string
  useCase: string
  requirements: Requirement[]
  needs: string[]
  /** What already works on this screen, if anything. */
  available?: ReactNode
  children?: ReactNode
}

/**
 * Frame for a URD screen that is not built yet: it states what the screen must
 * do and what data it needs, and shows no invented values.
 */
export function PlannedPage({ title, description, useCase, requirements, needs, available, children }: Props) {
  return (
    <div className="page">
      <div className="page-head">
        <h1 className="page-title">{title}</h1>
        <span className="planned-chip">Planlandı · henüz uygulanmadı</span>
      </div>
      <p className="page-lead">{description}</p>

      {available && (
        <section className="card" aria-labelledby="available-title">
          <h2 id="available-title" className="panel-title">Şu an mevcut olan</h2>
          {available}
        </section>
      )}

      {children}

      <div className="planned-grid">
        <section className="card" aria-labelledby="req-title">
          <h2 id="req-title" className="panel-title">URD gereksinimleri</h2>
          <ul className="req-list">
            {requirements.map((item) => (
              <li key={item.id}><span className="req-id">{item.id}</span>{item.text}</li>
            ))}
          </ul>
          <p className="muted">Kullanım senaryosu: {useCase}</p>
        </section>
        <section className="card" aria-labelledby="needs-title">
          <h2 id="needs-title" className="panel-title">Gereken veri ve API</h2>
          <ul className="needs-list">
            {needs.map((item) => <li key={item}>{item}</li>)}
          </ul>
        </section>
      </div>

      {!available && !children && <div className="empty-state">Bu ekran için henüz veri kaynağı yok. Değer üretilmez.</div>}
    </div>
  )
}
