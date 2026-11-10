import type { FloorSnapshot, RoomHistory } from '../types/floor'
import { ApiError } from './demoApi'

export async function getFloor(signal?: AbortSignal): Promise<FloorSnapshot> {
  const response = await fetch('/api/floor', { signal, headers: { Accept: 'application/json' } })
  if (!response.ok) throw new ApiError(response.status)
  return response.json() as Promise<FloorSnapshot>
}

export async function getRoomHistory(roomId: string, minutes: number, signal?: AbortSignal): Promise<RoomHistory> {
  const url = `/api/floor/rooms/${encodeURIComponent(roomId)}/history?minutes=${minutes}`
  const response = await fetch(url, { signal, headers: { Accept: 'application/json' } })
  if (!response.ok) throw new ApiError(response.status)
  return response.json() as Promise<RoomHistory>
}
