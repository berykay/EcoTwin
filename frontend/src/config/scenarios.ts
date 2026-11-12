// Scenarios the backend can run (IF-07; data/fixtures and data/scenarios). There
// is no endpoint that lists them, so they are named here with the span of their
// config.yaml (start, days). Steps are simulated minutes: a run has days x 1440.

export type ScenarioInfo = {
  id: string
  /** Simulated start of step 0 (config.yaml `start`). */
  start: string
  days: number
}

export const SCENARIOS: ScenarioInfo[] = [
  // data/fixtures/mock-w46/config.yaml: the simulated week of 9-15 November 2026.
  { id: 'mock-w46', start: '2026-11-09T00:00:00+03:00', days: 7 },
]

export function findScenario(id: string | null | undefined) {
  return SCENARIOS.find((scenario) => scenario.id === id)
}

export const MINUTES_PER_DAY = 1440

/** Wall-clock seconds a run of the scenario needs at least: one step takes 60 / speed s (lockstep, SDD 4.1). */
export function shortestRunSeconds(scenario: ScenarioInfo, speed: number) {
  return (scenario.days * MINUTES_PER_DAY * 60) / speed
}
