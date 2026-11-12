import { useState } from 'react'
import { FLOOR } from '../config/floor'
import { usePolling } from '../hooks/usePolling'
import { t } from '../i18n'
import { formatDay, formatNumber } from '../lib/format'
import { roomName, roomNameById } from '../lib/rooms'
import { getEnergy } from '../services/dashboardApi'

/** UR-UX-05: daily energy per room and device from the simulated meters (GET /api/energy). */
const DEVICES = [
  { suffix: 'ac', label: 'dev.ac', className: 'seg-ac' },
  { suffix: 'vent', label: 'dev.vent', className: 'seg-vent' },
  { suffix: 'purifier', label: 'dev.purifier', className: 'seg-pu' },
] as const

const kwh = (wh: number) => formatNumber(wh / 1000, 2)

export function EnergyPage() {
  const energy = usePolling(getEnergy, 10000)
  const days = energy.data?.days ?? []
  const [chosen, setChosen] = useState<string | null>(null)
  const day = days.find((item) => item.day === chosen) ?? days[days.length - 1]

  const rows = day
    ? FLOOR.rooms.map((room) => {
        const found = day.rooms.find((item) => item.room_id === room.id)
        const parts = DEVICES.map((device) => found?.actuators[`${room.id}.${device.suffix}`] ?? 0)
        return { id: room.id, name: roomName(room), total: found?.total_wh ?? 0, parts }
      }).concat(day.rooms.filter((item) => !FLOOR.rooms.some((room) => room.id === item.room_id)).map((item) => ({
        id: item.room_id, name: roomNameById(item.room_id), total: item.total_wh,
        parts: DEVICES.map((device) => item.actuators[`${item.room_id}.${device.suffix}`] ?? 0),
      })))
    : []
  const max = Math.max(1, ...rows.map((row) => row.total))

  return (
    <div className="page">
      <h1 className="page-title">{t('energy.title')}</h1>
      <p className="page-lead">{t('energy.lead')}</p>

      {!day ? (
        <div className="empty-state">{energy.status === 'loading' ? t('common.loading') : energy.status === 'offline' ? t('status.offline') : t('energy.none')}</div>
      ) : (
        <section className="card" aria-labelledby="energy-day">
          <div className="segmented" role="group" aria-label={t('energy.title')}>
            {days.map((item) => (
              <button key={item.day} type="button" aria-pressed={item.day === day.day} onClick={() => setChosen(item.day)}>
                {formatDay(item.day)}
              </button>
            ))}
          </div>
          <h2 id="energy-day" className="panel-title energy-total">{t('energy.dayTotal', { kwh: kwh(day.total_wh) })}</h2>
          <ul className="legend">
            {DEVICES.map((device) => <li key={device.suffix}><span className={`swatch ${device.className}`} aria-hidden="true" />{t(device.label)}</li>)}
          </ul>
          <div className="table-wrap">
            <table className="rooms-table energy-table">
              <thead>
                <tr>
                  <th scope="col">{t('col.room')}</th>
                  <th scope="col" className="bar-col"><span className="sr-only">kWh</span></th>
                  {DEVICES.map((device) => <th key={device.suffix} scope="col" className="num">{t(device.label)}</th>)}
                  <th scope="col" className="num">{t('energy.total')}</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((row) => (
                  <tr key={row.id}>
                    <th scope="row">{row.name}</th>
                    <td className="bar-col">
                      <div className="stack" aria-hidden="true">
                        {row.parts.map((part, i) => part > 0 && (
                          <span key={DEVICES[i].suffix} className={DEVICES[i].className} style={{ width: `${(part / max) * 100}%` }} />
                        ))}
                      </div>
                    </td>
                    {row.parts.map((part, i) => <td key={DEVICES[i].suffix} className="num">{kwh(part)}</td>)}
                    <td className="num"><b>{kwh(row.total)}</b></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="muted">kWh{energy.data?.run_id && ` · ${t('floor.run', { run: energy.data.run_id })}`}</p>
        </section>
      )}
    </div>
  )
}
