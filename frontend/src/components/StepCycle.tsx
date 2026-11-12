import { t } from '../i18n'
import { formatNumber } from '../lib/format'
import type { TwinStatus } from '../types/dashboard'

/**
 * Where the wall-clock time of a lockstep step goes (GET /api/twin/status):
 * EcoTwin from the step's first message to its ack, then the Simulator from
 * the ack to the next step's first message (its pacing wait included).
 */
export function StepCycle({ twin, speed }: { twin: TwinStatus; speed: number | null }) {
  const own = twin.receive_ms_median
  const sim = twin.gap_ms_median
  if (own === null || sim === null) return <p className="muted">{t('cycle.none')}</p>
  const total = own + sim
  const target = speed ? 60_000 / speed : null
  const scale = Math.max(total, target ?? 0) * 1.05

  return (
    <div className="cycle">
      <h3 className="cycle-title">{t('cycle.title')}</h3>
      <p className="muted">{t('cycle.lead')}</p>
      <div className="cycle-bar" aria-hidden="true">
        <span className="cycle-twin" style={{ width: `${(own / scale) * 100}%` }} />
        <span className="cycle-sim" style={{ width: `${(sim / scale) * 100}%` }} />
        {target !== null && <span className="cycle-target" style={{ left: `${(target / scale) * 100}%` }} />}
      </div>
      <ul className="legend">
        <li><span className="swatch cycle-twin" />{t('cycle.twin')}: {formatNumber(own, 1)} ms</li>
        <li><span className="swatch cycle-sim" />{t('cycle.sim')}: {formatNumber(sim, 1)} ms</li>
      </ul>
      {target !== null && (
        <p className="field-note">{t('cycle.total', { ms: formatNumber(total), speed: speed ?? '', target: formatNumber(target) })}</p>
      )}
    </div>
  )
}
