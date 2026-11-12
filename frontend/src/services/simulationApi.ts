import type { ForecastRequest, ForecastResponse, SimulationDefaults } from '../types/simulation'
import { ApiError } from '../lib/api'

async function readJson<T>(response: Response): Promise<T> {
  if (!response.ok) throw new ApiError(response.status)
  return response.json() as Promise<T>
}

export async function getSimulationDefaults(signal?: AbortSignal): Promise<SimulationDefaults> {
  const response = await fetch('/api/simulation/defaults', { signal, headers: { Accept: 'application/json' } })
  return readJson<SimulationDefaults>(response)
}

export async function runForecast(request: ForecastRequest, signal?: AbortSignal): Promise<ForecastResponse> {
  const response = await fetch('/api/simulation/forecast', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
    body: JSON.stringify(request),
    signal,
  })
  return readJson<ForecastResponse>(response)
}

/** Turkish text for a failed simulation call; network errors and 5xx look the same to the user. */
export function simulationErrorMessage(error: unknown) {
  if (error instanceof ApiError && error.status === 422) {
    return 'Girilen değerler modelin kabul ettiği aralıkların dışında. Alanları kontrol edip yeniden deneyin.'
  }
  return 'Simülasyon servisine ulaşılamadı. Biraz sonra yeniden deneyin.'
}
