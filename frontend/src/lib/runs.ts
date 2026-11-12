import { MINUTES_PER_DAY, type ScenarioInfo } from '../config/scenarios'
import type { Run, RunType } from '../types/dashboard'

export const isActiveRun = (run: Run) => run.state === 'running' || run.state === 'requested'

/** The simulator runs one run at a time (IF-06); the list is newest first. */
export function activeRun(runs: Run[]) {
  return runs.find(isActiveRun) ?? null
}

/** The newest run of a type and scenario. */
export function latestRun(runs: Run[], type: RunType, scenarioId: string) {
  return runs.find((run) => run.run_type === type && run.scenario_id === scenarioId) ?? null
}

/** Wall-clock seconds from start to end, or to now while the run is going; null before it starts. */
export function runSeconds(run: Run, now = Date.now()) {
  if (!run.started_at) return null
  const end = run.ended_at ? Date.parse(run.ended_at) : now
  return Math.max(0, (end - Date.parse(run.started_at)) / 1000)
}

export const scenarioStart = (scenario: ScenarioInfo) => Date.parse(scenario.start)
export const scenarioEnd = (scenario: ScenarioInfo) => scenarioStart(scenario) + scenario.days * MINUTES_PER_DAY * 60_000
export const scenarioSteps = (scenario: ScenarioInfo) => scenario.days * MINUTES_PER_DAY

/** Calendar days of the scenario as "YYYY-MM-DD". */
export function scenarioDays(scenario: ScenarioInfo) {
  const first = Date.parse(`${scenario.start.slice(0, 10)}T12:00:00Z`)
  return Array.from({ length: scenario.days }, (_, index) => new Date(first + index * 86_400_000).toISOString().slice(0, 10))
}

/** Share of the scenario simulated up to simulatedAt (0-1); step k ends at start + (k + 1) minutes. */
export function scenarioProgress(scenario: ScenarioInfo, simulatedAt: string) {
  const start = scenarioStart(scenario)
  const share = (Date.parse(simulatedAt) - start) / (scenarioEnd(scenario) - start)
  return Number.isNaN(share) ? 0 : Math.min(1, Math.max(0, share))
}
