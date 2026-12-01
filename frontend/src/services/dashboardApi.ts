import { apiFetch, query } from '../lib/api'
import type {
  AlertPage, EnergyReport, OverrideItem, OverrideList, RecommendationPage, Run, RunComparison, RunType,
  Session, Settings, StartedRun, TwinStatus,
} from '../types/dashboard'
import type { DeviceState } from '../types/floor'

// Endpoints of docs/contracts/dashboard-api.md. The frontend only reads and
// requests: control decisions, alerts and energy are computed by the backend.

export const getRecommendations = (since: number, signal?: AbortSignal) =>
  apiFetch<RecommendationPage>(`/api/recommendations${query({ since })}`, { signal })

export const getAlerts = (since: string | null, signal?: AbortSignal) =>
  apiFetch<AlertPage>(`/api/alerts${query({ since })}`, { signal })

export const getEnergy = (signal?: AbortSignal) => apiFetch<EnergyReport>('/api/energy', { signal })

export const getRuns = (signal?: AbortSignal) => apiFetch<{ runs: Run[] }>('/api/runs', { signal })

export const startRun = (body: { scenario_id: string; run_type: RunType; speed_up: number }) =>
  apiFetch<StartedRun>('/api/runs', { method: 'POST', body })

export const stopRun = (runId: string) =>
  apiFetch<unknown>(`/api/runs/${encodeURIComponent(runId)}/stop`, { method: 'POST' })

export const getTwinStatus = (signal?: AbortSignal) => apiFetch<TwinStatus>('/api/twin/status', { signal })

export const pauseRun = (runId: string) =>
  apiFetch<unknown>(`/api/runs/${encodeURIComponent(runId)}/pause`, { method: 'POST' })

export const resumeRun = (runId: string) =>
  apiFetch<unknown>(`/api/runs/${encodeURIComponent(runId)}/resume`, { method: 'POST' })

export const fastForwardRun = (runId: string, minutes: number) =>
  apiFetch<{ run_id: string; request_id: string; until_step: number }>(
    `/api/runs/${encodeURIComponent(runId)}/fast-forward`, { method: 'POST', body: { minutes } })

export const getOverrides = (roomId: string, signal?: AbortSignal) =>
  apiFetch<OverrideList>(`/api/overrides${query({ room_id: roomId })}`, { signal })

export const createOverride = (body: { actuator_id: string; operating_state: DeviceState | null; setpoint_c: number | null }) =>
  apiFetch<Pick<OverrideItem, 'override_id' | 'state' | 'starts_at' | 'ends_at' | 'command_id' | 'held_until'>>(
    '/api/overrides', { method: 'POST', body })

export const deleteOverride = (overrideId: number) =>
  apiFetch<void>(`/api/overrides/${overrideId}`, { method: 'DELETE' })

// ---- endpoints that may be missing in an older backend: a 404/405/501 means "not built yet" ----

export const createSession = (username: string, password: string) =>
  apiFetch<Session>('/api/session', { method: 'POST', body: { username, password } })

export const getSettings = (signal?: AbortSignal) => apiFetch<Settings>('/api/settings', { signal })

export const putSettings = (settings: Settings) => apiFetch<Settings>('/api/settings', { method: 'PUT', body: settings })

export const compareRuns = (twin: string, baseline: string, signal?: AbortSignal) =>
  apiFetch<RunComparison>(`/api/runs/compare${query({ twin, baseline })}`, { signal })

/** The backend does not have the endpoint (an older backend) or there is nothing to return yet. */
export function isMissingEndpoint(status: number) {
  return status === 404 || status === 405 || status === 501
}
