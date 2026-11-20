import { apiFetch, query } from '../lib/api'
import type { FloorSnapshot, HistoryQuantity, QuantityHistory, RoomHistory } from '../types/floor'

export function getFloor(signal?: AbortSignal) {
  return apiFetch<FloorSnapshot>('/api/floor', { signal })
}

export function getRoomHistory(roomId: string, minutes: number, signal?: AbortSignal) {
  return apiFetch<RoomHistory>(`/api/floor/rooms/${encodeURIComponent(roomId)}/history${query({ minutes })}`, { signal })
}

/** A time frame: from-to (Simulated Time; without an offset it is the floor's time), the last minutes, or the whole run. */
export type HistoryFrame = { from?: string; to?: string; minutes?: number }

/** One Room Quantity with the periods outside its limits (UR-UX-04; SDD Table 19). */
export function getQuantityHistory(roomId: string, quantity: HistoryQuantity, frame: HistoryFrame,
                                   runId: string | null, signal?: AbortSignal) {
  return apiFetch<QuantityHistory>(`/api/rooms/${encodeURIComponent(roomId)}/history${query({
    quantity, from: frame.from, to: frame.to, minutes: frame.minutes, run_id: runId })}`, { signal })
}
