import { useFloorData, useTwinFeedData } from '../app/contexts'
import { pageHref, roomHref } from '../app/router'
import { AlertList } from '../components/AlertList'
import { DecisionLog } from '../components/DecisionLog'
import { FloorPlan } from '../components/FloorPlan'
import { FLOOR } from '../config/floor'
import { t } from '../i18n'
import { formatDateTime, formatNumber, formatValue } from '../lib/format'
import { deviceText, occupancyText, windowText } from '../lib/labels'
import { roomName } from '../lib/rooms'

/** UR-UX-07 and use case I: every room on the floor plan with its latest readings, decisions and alerts. */
export function FloorPage() {
  const floor = useFloorData()
  const feed = useTwinFeedData()
  const readings = Object.values(floor.rooms)
  const estimated = readings.filter((reading) => reading.headcount !== null)
  const occupied = estimated.filter((reading) => reading.occupancy_state === 'occupied').length
  const people = estimated.reduce((sum, reading) => sum + (reading.headcount ?? 0), 0)
  // energy_wh is the energy of the last one-minute step, so Wh × 60 is the mean power in W.
  const withEnergy = readings.filter((reading) => reading.energy_wh !== null && !reading.stale)
  const power = withEnergy.reduce((sum, reading) => sum + (reading.energy_wh ?? 0) * 60, 0)

  return (
    <div className="page">
      <h1 className="page-title">{t('floor.title')}</h1>

      <dl className="kpis">
        <div className="kpi"><dt>{t('kpi.time')}</dt><dd>{floor.simulatedAt ? formatDateTime(floor.simulatedAt) : '—'}</dd></div>
        <div className="kpi"><dt>{t('kpi.occupied')}</dt><dd>{estimated.length ? `${occupied} / ${FLOOR.rooms.length}` : '—'}</dd></div>
        <div className="kpi"><dt>{t('kpi.people')}</dt><dd>{estimated.length ? formatNumber(people) : '—'}</dd></div>
        <div className="kpi"><dt>{t('kpi.power')}</dt><dd>{withEnergy.length ? `${formatNumber(power / 1000, 2)} kW` : '—'}</dd></div>
        <div className="kpi"><dt>{t('kpi.alerts')}</dt><dd><a href={pageHref('alerts')}>{feed.activeAlerts.length}</a></dd></div>
      </dl>

      <section className="card floor-card" aria-label={t('floor.planAria')}>
        <FloorPlan readings={floor.rooms} />
      </section>

      <section className="card" aria-labelledby="rooms-title">
        <h2 id="rooms-title" className="panel-title">{t('floor.rooms')}</h2>
        {floor.runId && <p className="muted">{t('floor.run', { run: floor.runId })}</p>}
        <div className="table-wrap">
          <table className="rooms-table">
            <thead>
              <tr>
                <th scope="col">{t('col.room')}</th>
                <th scope="col">{t('col.status')}</th>
                <th scope="col">{t('col.people')}</th>
                <th scope="col">{t('q.temp')}</th>
                <th scope="col">{t('q.rh')}</th>
                <th scope="col">CO₂</th>
                <th scope="col">PM2.5</th>
                <th scope="col">{t('dev.ac')}</th>
                <th scope="col">{t('dev.window')}</th>
              </tr>
            </thead>
            <tbody>
              {FLOOR.rooms.map((room) => {
                const reading = floor.rooms[room.id]
                if (reading) {
                  const dot = reading.stale ? 'feed-stale' : 'feed-live'
                  return (
                    <tr key={room.id}>
                      <th scope="row"><a href={roomHref(room.id)}>{roomName(room)}</a></th>
                      <td><span className={`status-dot ${dot}`} aria-hidden="true" />{t(reading.stale ? 'status.stale' : 'status.live')}</td>
                      <td className={reading.headcount === null ? 'muted-cell' : undefined}>{occupancyText(reading)}</td>
                      <td>{formatValue(reading.temperature_c, '°C', 1)}</td>
                      <td>{formatValue(reading.relative_humidity_pct, '%', 1)}</td>
                      <td>{formatValue(reading.co2_ppm, 'ppm')}</td>
                      <td>{formatValue(reading.pm25_ugm3, 'µg/m³', 1)}</td>
                      <td>{deviceText(reading.ac_state)}{reading.ac_state === 'on' && reading.ac_setpoint_c !== null && ` · ${formatNumber(reading.ac_setpoint_c, 1)} °C`}</td>
                      <td>{windowText(reading.window_state)}</td>
                    </tr>
                  )
                }
                return (
                  <tr key={room.id} className="pending">
                    <th scope="row"><a href={roomHref(room.id)}>{roomName(room)}</a></th>
                    <td><span className="status-dot off" aria-hidden="true" />{t(floor.offline ? 'status.offline' : 'status.waiting')}</td>
                    <td>—</td><td>—</td><td>—</td><td>—</td><td>—</td><td>—</td><td>—</td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      </section>

      <div className="two-col">
        <section className="card" aria-labelledby="active-title">
          <h2 id="active-title" className="panel-title">{t('alert.active')}</h2>
          <AlertList alerts={feed.activeAlerts} empty={t('alert.none')} />
        </section>
        <section className="card" aria-labelledby="log-title">
          <h2 id="log-title" className="panel-title">{t('log.title')}</h2>
          <DecisionLog items={feed.recommendations} />
        </section>
      </div>
    </div>
  )
}
