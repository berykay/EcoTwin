import { useState } from 'react'
import { SensorChart } from '../components/SensorChart'
import { FLOOR } from '../config/floor'
import { useRoomHistory } from '../hooks/useRoomHistory'
import { t, type TextKey } from '../i18n'
import { roomName } from '../lib/rooms'

/** UR-UX-04, use case II: sensor history of a chosen room and time range. */
const RANGES: Array<{ minutes: number; label: TextKey }> = [
  { minutes: 60, label: 'history.r60' },
  { minutes: 360, label: 'history.r360' },
  { minutes: 1440, label: 'history.r1440' },
]

export function HistoryPage() {
  const [roomId, setRoomId] = useState(FLOOR.rooms[0].id)
  const [minutes, setMinutes] = useState(60)
  const readings = useRoomHistory(roomId, minutes)

  return (
    <div className="page">
      <h1 className="page-title">{t('history.title')}</h1>
      <p className="page-lead">{t('history.lead')}</p>
      <section className="history" aria-label={t('history.title')}>
        <div className="toolbar">
          <label className="field inline">
            <span>{t('history.room')}</span>
            <select value={roomId} onChange={(event) => setRoomId(event.target.value)}>
              {FLOOR.rooms.map((room) => <option key={room.id} value={room.id}>{roomName(room)}</option>)}
            </select>
          </label>
          <div className="segmented" role="group" aria-label={t('history.range')}>
            {RANGES.map((range) => (
              <button key={range.minutes} type="button" aria-pressed={minutes === range.minutes} onClick={() => setMinutes(range.minutes)}>
                {t(range.label)}
              </button>
            ))}
          </div>
        </div>
        <SensorChart readings={readings} minutes={minutes} />
      </section>
    </div>
  )
}
