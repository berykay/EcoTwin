import type { FloorSnapshot } from '../types/floor'
import { ApiError } from './demoApi'

export async function getFloor(signal?: AbortSignal): Promise<FloorSnapshot> {
  const response = await fetch('/api/floor', { signal, headers: { Accept: 'application/json' } })
  if (!response.ok) throw new ApiError(response.status)
  return response.json() as Promise<FloorSnapshot>
}
