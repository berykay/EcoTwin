import { useState } from 'react'
import { useFloorData, useTwinFeedData } from '../app/contexts'
import { HistoryChart } from '../components/HistoryChart'
import { FLOOR } from '../config/floor'
import { findScenario } from '../config/scenarios'
import { usePolling } from '../hooks/usePolling'
import { t, type TextKey } from '../i18n'
import { formatDateTime, formatDay, formatDayClock, formatMinutes, formatNumber, formatPct } from '../lib/format'
import { QUANTITY_INFO } from '../lib/history'
import { roomName } from '../lib/rooms'
import { scenarioDays } from '../lib/runs'
import { getQuantityHistory, type HistoryFrame } from '../services/floorApi'
import type { HistoryQuantity, QuantityHistory } from '../types/floor'

/**
 * UR-UX-04, use case II: for a room, a quantity and a time frame chosen by the
 * user, the history of that quantity with the periods outside the Comfort Band
 * or the air-quality limit marked (GET /api/rooms/{room_id}/history).
 */

type Frame =
  | { kind: 'last'; minutes: number }
  | { kind: 'day'; day: string }
  | { kind: 'run' }
  | { kind: 'custom'; from: string; to: string }

const LAST: Array<{ minutes: number; label: TextKey }> = [
  { minutes: 60, label: 'history.r60' },
  { minutes: 360, label: 'history.r360' },
  { minutes: 1440, label: 'history.r1440' },
]
const QUANTITIES: HistoryQuantity[] = ['temperature_c', 'co2_ppm', 'pm25_ugm3', 'relative_humidity_pct']
const LIVE_POLL_MS = 10_000
const PERIOD_ROWS = 12

const nextDay = (day: string) => new Date(Date.parse(`${day}T12:00:00Z`) + 86_400_000).toISOString().slice(0, 10)

/** The query of a frame; times without an offset are the floor's time (+03:00). */
function frameQuery(frame: Frame): HistoryFrame {
  switch (frame.kind) {
    case 'last': return { minutes: frame.minutes }
    case 'day': return { from: `${frame.day}T00:00`, to: `${nextDay(frame.day)}T00:00` }
    case 'custom': return { from: frame.from, to: frame.to }
    default: return {}
  }
}

/** "2026-11-10T08:00:00+03:00" as the value of a datetime-local input on the floor's clock. */
const localInput = (iso: string | null | undefined, fallback: string) => (iso ? iso.slice(0, 16) : fallback)

export function HistoryPage() {
  const floor = useFloorData()
  const { runs } = useTwinFeedData()
  const twinRuns = runs.filter((run) => run.run_type === 'twin' && run.state !== 'requested')
  const [chosenRun, setChosenRun] = useState<string | null>(null)
  const [roomId, setRoomId] = useState(FLOOR.rooms[0].id)
  const [quantity, setQuantity] = useState<HistoryQuantity>('temperature_c')
  const [frame, setFrame] = useState<Frame>({ kind: 'last', minutes: 1440 })
  const [allPeriods, setAllPeriods] = useState(false)

  // The run the floor shows, unless the user picks another one.
  const runId = chosenRun ?? floor.runId
  const run = runs.find((item) => item.run_id === runId) ?? null
  const scenario = findScenario(run?.scenario_id ?? floor.scenarioId)
  const days = scenario ? scenarioDays(scenario) : []
  const invalid = frame.kind === 'custom' && !(frame.from && frame.to && frame.from < frame.to)
  const query = frameQuery(frame)
  const live = run?.state === 'running' && (frame.kind === 'last' || frame.kind === 'run')
  const key = invalid ? 'invalid' : [runId, roomId, quantity, JSON.stringify(query)].join('|')
  const result = usePolling((signal) => (invalid ? Promise.reject(new Error('invalid frame'))
    : getQuantityHistory(roomId, quantity, query, runId, signal)), live ? LIVE_POLL_MS : 0, key)
  const data = invalid ? null : result.data

  const chooseFrame = (next: Frame) => {
    setFrame(next)
    setAllPeriods(false)
  }
  const toCustom = () => {
    const first = days[0] ?? '2026-11-09'
    chooseFrame({ kind: 'custom', from: localInput(data?.from, `${first}T08:00`), to: localInput(data?.to, `${first}T18:00`) })
  }

  return (
    <div className="page">
      <h1 className="page-title">{t('history.title')}</h1>
      <p className="page-lead">{t('history.lead')}</p>

      <section className="history" aria-label={t('history.title')}>
        <div className="history-controls">
          <label className="field">
            <span>{t('history.run')}</span>
            <select value={runId ?? ''} onChange={(event) => setChosenRun(event.target.value || null)} disabled={twinRuns.length === 0}>
              {twinRuns.length === 0 && <option value="">{t('history.noRun')}</option>}
              {twinRuns.map((item) => (
                <option key={item.run_id} value={item.run_id}>{`${item.run_id} · ${t(`runState.${item.state}` as TextKey)} · ${formatDateTime(item.started_at)}`}</option>
              ))}
            </select>
          </label>
          <label className="field">
            <span>{t('history.room')}</span>
            <select value={roomId} onChange={(event) => setRoomId(event.target.value)}>
              {FLOOR.rooms.map((room) => <option key={room.id} value={room.id}>{roomName(room)}</option>)}
            </select>
          </label>
          <div className="field">
            <span id="history-quantity">{t('history.quantity')}</span>
            <div className="segmented" role="group" aria-labelledby="history-quantity">
              {QUANTITIES.map((q) => (
                <button key={q} type="button" aria-pressed={quantity === q} onClick={() => setQuantity(q)}>{t(QUANTITY_INFO[q].label)}</button>
              ))}
            </div>
          </div>
        </div>

        <div className="history-controls">
          <div className="field">
            <span id="history-range">{t('history.range')}</span>
            <div className="segmented" role="group" aria-labelledby="history-range">
              {LAST.map((item) => (
                <button key={item.minutes} type="button" aria-pressed={frame.kind === 'last' && frame.minutes === item.minutes}
                  onClick={() => chooseFrame({ kind: 'last', minutes: item.minutes })}>{t(item.label)}</button>
              ))}
              <button type="button" aria-pressed={frame.kind === 'day'} disabled={days.length === 0}
                onClick={() => chooseFrame({ kind: 'day', day: frame.kind === 'day' ? frame.day : days[0] })}>{t('history.day')}</button>
              <button type="button" aria-pressed={frame.kind === 'run'} onClick={() => chooseFrame({ kind: 'run' })}>{t('history.wholeRun')}</button>
              <button type="button" aria-pressed={frame.kind === 'custom'} onClick={toCustom}>{t('history.custom')}</button>
            </div>
          </div>
          {frame.kind === 'day' && (
            <label className="field">
              <span>{t('history.whichDay')}</span>
              <select value={frame.day} onChange={(event) => chooseFrame({ kind: 'day', day: event.target.value })}>
                {days.map((day) => <option key={day} value={day}>{formatDay(day)}</option>)}
              </select>
            </label>
          )}
          {frame.kind === 'custom' && (
            <>
              <label className="field">
                <span>{t('history.from')}</span>
                <input type="datetime-local" value={frame.from} step={60}
                  onChange={(event) => chooseFrame({ ...frame, from: event.target.value })} />
              </label>
              <label className="field">
                <span>{t('history.to')}</span>
                <input type="datetime-local" value={frame.to} step={60}
                  onChange={(event) => chooseFrame({ ...frame, to: event.target.value })} />
              </label>
            </>
          )}
        </div>

        {invalid && <p className="notice bad">{t('history.badFrame')}</p>}
        {!invalid && !data && result.status === 'loading' && <p className="muted">{t('common.loading')}</p>}
        {!invalid && !data && result.status === 'missing' && <p className="notice">{t('history.noRunData')}</p>}
        {!invalid && !data && (result.status === 'error' || result.status === 'offline') && <p className="notice bad">{t('history.failed')}</p>}
        {data && <HistoryResult data={data} live={live} allPeriods={allPeriods} onAllPeriods={() => setAllPeriods(true)} />}
      </section>
    </div>
  )
}

function HistoryResult({ data, live, allPeriods, onAllPeriods }: {
  data: QuantityHistory; live: boolean; allPeriods: boolean; onAllPeriods: () => void
}) {
  const info = QUANTITY_INFO[data.quantity]
  const value = (v: number) => `${formatNumber(v, info.digits)} ${info.unit}`
  if (data.points.length === 0) {
    // Use case II 4B: no data in the selected time frame.
    return (
      <p className="history-empty">
        {t('history.noData')}
        {data.available && ` ${t('history.available', { from: formatDateTime(data.available.from), to: formatDateTime(data.available.to) })}`}
      </p>
    )
  }
  const limits = data.limits
  const limitText = !limits ? t('history.noLimit')
    : limits.kind === 'comfort_band' && limits.low !== null
      ? t('history.band', { low: formatNumber(limits.low, 1), high: formatNumber(limits.high, 1) })
      : t('history.limit', { limit: value(limits.high) })
  const rows = allPeriods ? data.outside : data.outside.slice(0, PERIOD_ROWS)

  return (
    <>
      <p className="muted">
        {t('history.frame', { from: formatDateTime(data.from), to: formatDateTime(data.to) })}
        {data.bucket_minutes > 1 && ` ${t('history.bucket', { minutes: data.bucket_minutes })}`}
        {live && ` ${t('history.live')}`}
      </p>
      <HistoryChart data={data} />
      <ul className="history-legend">
        <li><span className={`legend-swatch line ${info.className}`} />{t(info.label)}</li>
        {limits && <li><span className={`legend-swatch ${limits.kind === 'comfort_band' ? 'band' : 'limit'}`} />{limitText}</li>}
        {limits && <li><span className="legend-swatch outside" />{t('history.legendOutside')}</li>}
        {data.bucket_minutes > 1 && <li><span className={`legend-swatch envelope ${info.className}`} />{t('history.legendRange')}</li>}
      </ul>

      {limits ? (
        <>
          <dl className="kpis history-kpis">
            <div className="kpi"><dt>{t('history.kpiData')}</dt><dd>{formatMinutes(data.minutes_with_data)}</dd></div>
            <div className="kpi"><dt>{t('history.kpiOutside')}</dt>
              <dd>{formatMinutes(data.outside_minutes)} · {formatPct(data.outside_minutes / Math.max(1, data.minutes_with_data))}</dd></div>
            <div className="kpi"><dt>{t('history.kpiPeriods')}</dt><dd>{formatNumber(data.outside.length)}</dd></div>
          </dl>
          <p className="field-note">{t('history.limitsNote')}</p>
          {data.outside.length === 0 ? (
            <p className="notice ok-notice">{t('history.allInside')}</p>
          ) : (
            <div className="table-wrap">
              <table className="rooms-table">
                <caption className="sr-only">{t('history.periods')}</caption>
                <thead>
                  <tr>
                    <th scope="col">{t('history.colFrom')}</th>
                    <th scope="col">{t('history.colTo')}</th>
                    <th scope="col" className="num">{t('history.colDuration')}</th>
                    <th scope="col">{t('history.colSide')}</th>
                    <th scope="col" className="num">{t('history.colExtreme')}</th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map((period) => (
                    <tr key={period.from}>
                      <td>{formatDayClock(period.from)}</td>
                      <td>{formatDayClock(period.to)}</td>
                      <td className="num">{formatMinutes(period.minutes)}</td>
                      <td>{t(period.side === 'above' ? 'history.above' : 'history.below')}</td>
                      <td className="num">{value(period.extreme)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {!allPeriods && data.outside.length > PERIOD_ROWS && (
            <button type="button" className="link-button" onClick={onAllPeriods}>{t('history.allPeriods', { n: data.outside.length })}</button>
          )}
        </>
      ) : (
        <p className="notice">{limitText}</p>
      )}
    </>
  )
}
