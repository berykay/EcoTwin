import { useEffect, useState } from 'react'
import { ApiError } from '../services/demoApi'
import { getFloor } from '../services/floorApi'
import type { FloorRoomReading, RunState } from '../types/floor'

const POLL_MS = 2000

export type FloorReadings = {
  runId: string | null
  scenarioId: string | null
  runState: RunState | null
  /** Simulated time of the floor's newest step. */
  simulatedAt: string | null
  /** The run is followed and stepping right now. */
  live: boolean
  /** No connection to the simulator; devices keep their last setting (UR-CN-07). */
  degraded: boolean
  /** Latest reading per room id; rooms without readings are missing. */
  rooms: Record<string, FloorRoomReading>
  /** The last request failed. */
  offline: boolean
}

const EMPTY: FloorReadings = {
  runId: null, scenarioId: null, runState: null, simulatedAt: null, live: false, degraded: false, rooms: {}, offline: false,
}

/** Polls GET /api/floor every 2 s. */
export function useFloor(): FloorReadings {
  const [state, setState] = useState<FloorReadings>(EMPTY)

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
        setState({
          runId: snapshot.run_id, scenarioId: snapshot.scenario_id ?? null, runState: snapshot.state ?? null,
          simulatedAt: snapshot.simulated_at ?? null, live: snapshot.live, degraded: snapshot.degraded,
          rooms, offline: false,
        })
      } catch (error) {
        if (stopped) return
        if (error instanceof ApiError && error.status === 404) {
          // No run yet: the backend is reachable, there is just nothing to show.
          setState(EMPTY)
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
