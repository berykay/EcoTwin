import { useEffect, useState } from 'react'
import { ApiError } from '../services/demoApi'
import { getFloor } from '../services/floorApi'
import type { FloorRoomReading } from '../types/floor'

const POLL_MS = 2000

export type FloorReadings = {
  runId: string | null
  /** Latest reading per room id; rooms without readings are missing. */
  rooms: Record<string, FloorRoomReading>
  /** The last request failed. */
  offline: boolean
}

/** Polls GET /api/floor every 2 s. */
export function useFloor(): FloorReadings {
  const [state, setState] = useState<FloorReadings>({ runId: null, rooms: {}, offline: false })

  useEffect(() => {
    let stopped = false
    let timer: number | undefined
    const controller = new AbortController()

    const poll = async () => {
      try {
        const snapshot = await getFloor(controller.signal)
        if (stopped) return
        const rooms: Record<string, FloorRoomReading> = {}
        for (const room of snapshot.rooms) {
          // The backend lists every room; one without a reading yet has no step.
          if (room.step === null || room.simulated_at === null) continue
          // A run that is no longer followed keeps its last readings: show them as "last known".
          rooms[room.room_id] = { ...room, step: room.step, simulated_at: room.simulated_at,
                                  stale: room.stale || !snapshot.live }
        }
        setState({ runId: snapshot.run_id, rooms, offline: false })
      } catch (error) {
        if (stopped) return
        if (error instanceof ApiError && error.status === 404) {
          // No run yet: the backend is reachable, there is just nothing to show.
          setState({ runId: null, rooms: {}, offline: false })
        } else {
          setState((previous) => ({ ...previous, offline: true }))
        }
      }
      timer = window.setTimeout(poll, POLL_MS)
    }

    void poll()
    return () => {
      stopped = true
      controller.abort()
      window.clearTimeout(timer)
    }
  }, [])

  return state
}
