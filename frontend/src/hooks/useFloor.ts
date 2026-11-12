import { useEffect, useState } from 'react'
import { ApiError } from '../lib/api'
import { createSpeedMeter } from '../lib/speed'
import { getFloor } from '../services/floorApi'
import type { FloorRoomReading, RunState } from '../types/floor'

const POLL_MS = 2000

export type FloorReadings = {
  runId: string | null
  scenarioId: string | null
  runState: RunState | null
  /** The floor's newest step (simulated minute) and its simulated time. */
  step: number | null
  simulatedAt: string | null
  /** The run is followed and stepping right now. */
  live: boolean
  /** Measured simulated per wall-clock seconds of the live run; null when not live or not measured yet. */
  measuredSpeed: number | null
  /** No connection to the simulator; devices keep their last setting (UR-CN-07). */
  degraded: boolean
  /** The run is paused between two steps. */
  paused: boolean
  /** Latest reading per room id; rooms without readings are missing. */
  rooms: Record<string, FloorRoomReading>
  /** The last request failed. */
  offline: boolean
}

const EMPTY: FloorReadings = {
  runId: null, scenarioId: null, runState: null, step: null, simulatedAt: null, live: false, measuredSpeed: null, degraded: false, paused: false, rooms: {}, offline: false,
}

/** Polls GET /api/floor every 2 s. */
export function useFloor(): FloorReadings {
  const [state, setState] = useState<FloorReadings>(EMPTY)

  useEffect(() => {
    let stopped = false
    let timer: number | undefined
    const controller = new AbortController()
    const meter = createSpeedMeter()

    const poll = async () => {
      try {
        const snapshot = await getFloor(controller.signal)
        if (stopped) return
        const simulated = snapshot.simulated_at ? Date.parse(snapshot.simulated_at) : Number.NaN
        let measuredSpeed: number | null = null
        // A pause would read as speed 0; the speed is measured again after it.
        if (snapshot.live && !snapshot.paused && !Number.isNaN(simulated)) measuredSpeed = meter.add(snapshot.run_id, Date.now(), simulated)
        else meter.reset()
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
          step: snapshot.step ?? null, simulatedAt: snapshot.simulated_at ?? null, live: snapshot.live, measuredSpeed, degraded: snapshot.degraded,
          paused: snapshot.paused ?? false,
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
