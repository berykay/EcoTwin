import { useEffect, useState } from 'react'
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
        for (const room of snapshot.rooms) rooms[room.room_id] = room
        setState({ runId: snapshot.run_id, rooms, offline: false })
      } catch {
        if (stopped) return
        setState((previous) => ({ ...previous, offline: true }))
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
