import type { DemoRoom, VentilationCommand } from '../types/demo'

/** An HTTP response outside 2xx; the UI turns the status into a message. */
export class ApiError extends Error {
  readonly status: number
  constructor(status: number) {
    super(`HTTP ${status}`)
    this.status = status
  }
}

async function readJson<T>(response: Response): Promise<T> {
  if (!response.ok) throw new ApiError(response.status)
  return response.json() as Promise<T>
}

export async function getDemoRoom(signal?: AbortSignal): Promise<DemoRoom> {
  const response = await fetch('/api/demo/room', { signal, headers: { Accept: 'application/json' } })
  return readJson<DemoRoom>(response)
}

export async function setVentilation(enabled: boolean, signal?: AbortSignal): Promise<VentilationCommand> {
  const response = await fetch('/api/demo/ventilation', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
    body: JSON.stringify({ enabled }),
    signal,
  })
  return readJson<VentilationCommand>(response)
}
