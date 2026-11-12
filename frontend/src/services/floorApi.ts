import { apiFetch, query } from '../lib/api'
import type { FloorSnapshot, RoomHistory } from '../types/floor'

export function getFloor(signal?: AbortSignal) {
  return apiFetch<FloorSnapshot>('/api/floor', { signal })
}

export function getRoomHistory(roomId: string, minutes: number, signal?: AbortSignal) {
  return apiFetch<RoomHistory>(`/api/floor/rooms/${encodeURIComponent(roomId)}/history${query({ minutes })}`, { signal })
}
