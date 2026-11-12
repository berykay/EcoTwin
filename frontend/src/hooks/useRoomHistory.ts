import { useEffect, useState } from 'react'
import { getRoomHistory } from '../services/floorApi'
import type { RoomHistoryReading } from '../types/floor'

// Long ranges change slowly relative to their size; poll them less often.
const pollMs = (minutes: number) => (minutes > 60 ? 10000 : 2000)

/** Polls the last `minutes` sensor readings of one room (every 2 s for an hour) (oldest first). */
export function useRoomHistory(roomId: string, minutes = 60): RoomHistoryReading[] {
  // Tagged with their room so a room change shows nothing until its own readings arrive.
  const [state, setState] = useState<{ roomId: string; readings: RoomHistoryReading[] }>({ roomId, readings: [] })

  useEffect(() => {
    let stopped = false
    let timer: number | undefined
    const controller = new AbortController()

    const poll = async () => {
      try {
        const history = await getRoomHistory(roomId, minutes, controller.signal)
        if (!stopped) setState({ roomId, readings: history.readings })
      } catch {
        // Keep the last readings; the floor badge shows the connection state.
      }
      if (!stopped) timer = window.setTimeout(poll, pollMs(minutes))
    }

    void poll()
    return () => {
      stopped = true
      controller.abort()
      window.clearTimeout(timer)
    }
  }, [roomId, minutes])

  return state.roomId === roomId ? state.readings : []
}
