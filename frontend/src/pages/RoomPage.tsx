import { useFloorData, useTwinFeedData } from '../app/contexts'
import { pageHref } from '../app/router'
import { AlertList } from '../components/AlertList'
import { DecisionLog } from '../components/DecisionLog'
import { OverridePanel } from '../components/OverridePanel'
import { RoomTopView } from '../components/RoomTopView'
import { SensorChart } from '../components/SensorChart'
import { findRoom, type FloorRoom } from '../config/floor'
import { useRoomHistory } from '../hooks/useRoomHistory'
import { t, type TextKey } from '../i18n'
import { formatDateTime, formatNumber, formatValue } from '../lib/format'
import { deviceText, occupancyText, windowText } from '../lib/labels'
import { roomName } from '../lib/rooms'
import type { FloorRoomReading } from '../types/floor'

export function RoomPage({ roomId }: { roomId: string }) {
  const room = findRoom(roomId)
  const floor = useFloorData()

  if (!room) {
    return (
      <div className="page">
        <BackLink />
        <h1 className="page-title">{t('shell.notFound')}</h1>
        <p className="card muted">{t('roomPage.notFound')}</p>
      </div>
    )
  }

  const reading = floor.rooms[room.id]
  return (
    <div className="page">
      <BackLink />
      <h1 className="page-title">{roomName(room)} <span className="page-kind">{t(`kind.${room.kind}` as TextKey)}</span></h1>
      {reading
        ? <ConnectedRoom room={room} reading={reading} runId={floor.runId} />
        : (
          <section className="card pending-room">
            <h2 className="panel-title">{t('roomPage.noData')}</h2>
            <p className="muted">{t('roomPage.noDataLead')}</p>
          </section>
        )}
    </div>
  )
}

function ConnectedRoom({ room, reading, runId }: { room: FloorRoom; reading: FloorRoomReading; runId: string | null }) {
  const history = useRoomHistory(room.id)
  const feed = useTwinFeedData()
  const decisions = feed.recommendations.filter((item) => item.room_id === room.id)
  const alerts = feed.activeAlerts.filter((item) => item.room_id === room.id)
  const staleQuantities = reading.stale_quantities ?? []
  const staleClass = (quantity: string) => (staleQuantities.includes(quantity) ? 'dim' : undefined)
  const staleTag = (quantity: string) =>
    staleQuantities.includes(quantity) ? <span className="muted-tag">{t('plan.lastKnown')}</span> : null

  return (
    <>
      <div className="room-grid">
        <section className={`card readings ${reading.stale ? 'dim' : ''}`} aria-labelledby="readings-title">
          <h2 id="readings-title" className="panel-title">
            {t('roomPage.readings')} {reading.stale && <span className="muted-tag">{t('plan.lastKnown')}</span>}
          </h2>
          <dl className="room-readings">
            <div><dt>{t('q.temp')}</dt><dd className={staleClass('temperature_c')}>{formatValue(reading.temperature_c, '°C', 1)}{staleTag('temperature_c')}</dd></div>
            <div><dt>{t('q.rh')}</dt><dd className={staleClass('relative_humidity_pct')}>{formatValue(reading.relative_humidity_pct, '%', 1)}{staleTag('relative_humidity_pct')}</dd></div>
            <div><dt>{t('q.co2')}</dt><dd className={staleClass('co2_ppm')}>{formatValue(reading.co2_ppm, 'ppm')}{staleTag('co2_ppm')}</dd></div>
            <div><dt>{t('q.pm25')}</dt><dd className={staleClass('pm25_ugm3')}>{formatValue(reading.pm25_ugm3, 'µg/m³', 1)}{staleTag('pm25_ugm3')}</dd></div>
            <div>
              <dt>{t('roomPage.occupancy')}</dt>
              <dd>
                {occupancyText(reading)}
                {reading.co2_headcount !== null && <span className="muted-tag">{t('occ.co2Headcount', { n: reading.co2_headcount })}</span>}
                {reading.occupancy_low_confidence && <span className="muted-tag">{t('occ.lowConfidence')}</span>}
              </dd>
            </div>
            <div><dt>{t('dev.ac')}</dt><dd>{deviceText(reading.ac_state)}{reading.ac_state === 'on' && reading.ac_setpoint_c !== null && ` · ${formatNumber(reading.ac_setpoint_c, 1)} °C`}</dd></div>
            {room.kind === 'classroom' && <div><dt>{t('dev.vent')}</dt><dd>{deviceText(reading.vent_state)}</dd></div>}
            <div><dt>{t('dev.purifier')}</dt><dd>{deviceText(reading.purifier_state)}</dd></div>
            <div><dt>{t('dev.window')}</dt><dd>{windowText(reading.window_state)}</dd></div>
          </dl>
        </section>
        <RoomTopView room={room} reading={reading} />
      </div>

      <section className="history" aria-labelledby="history-title">
        <h2 id="history-title" className="panel-title">{t('roomPage.history')}</h2>
        <SensorChart readings={history} minutes={60} />
      </section>

      <div className="two-col">
        <section className="card" aria-labelledby="room-alerts-title">
          <h2 id="room-alerts-title" className="panel-title">{t('roomPage.alerts')}</h2>
          <AlertList alerts={alerts} empty={t('alert.none')} showRoom={false} />
        </section>
        <section className="card" aria-labelledby="room-log-title">
          <h2 id="room-log-title" className="panel-title">{t('roomPage.decisions')}</h2>
          <DecisionLog items={decisions} showRoom={false} limit={10} />
        </section>
      </div>

      <OverridePanel room={room} />

      <details className="card details">
        <summary>{t('roomPage.details')}</summary>
        <dl>
          <div><dt>{t('roomPage.detailRoom')}</dt><dd>{room.id}</dd></div>
          <div><dt>{t('roomPage.detailRun')}</dt><dd className="mono">{runId ?? '—'}</dd></div>
          <div><dt>{t('roomPage.detailStep')}</dt><dd>{reading.step}</dd></div>
          <div><dt>{t('roomPage.detailTime')}</dt><dd>{formatDateTime(reading.simulated_at)}</dd></div>
          <div><dt>{t('roomPage.detailAge')}</dt><dd>{reading.data_age_s === null ? '—' : t('seconds', { n: formatNumber(reading.data_age_s) })}</dd></div>
        </dl>
        <p className="muted">{t('roomPage.detailNote')}</p>
      </details>
    </>
  )
}

function BackLink() {
  return <a className="back-link" href={pageHref('floor')}>{t('roomPage.back')}</a>
}
