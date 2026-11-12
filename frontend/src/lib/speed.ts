// Real speed of a run, from the simulated time GET /api/floor reports at each poll.

type Sample = { wall: number; sim: number }

const MIN_WINDOW_MS = 20_000
const MAX_WINDOW_MS = 360_000
/** More simulated time between two polls than 600x can make: a fast-forward skipped it. */
const JUMP_SIM_MS = 45 * 60_000
/** Polls see whole steps only: fit over at least five simulated minutes. */
const MIN_SIM_MS = 5 * 60_000

/** Least-squares slope of simulated against wall-clock time. */
function slope(list: Sample[]) {
  const wall = list.reduce((sum, item) => sum + item.wall, 0) / list.length
  const sim = list.reduce((sum, item) => sum + item.sim, 0) / list.length
  let num = 0
  let den = 0
  for (const item of list) {
    num += (item.wall - wall) * (item.sim - sim)
    den += (item.wall - wall) ** 2
  }
  return den > 0 ? num / den : 0
}

/** Simulated per wall-clock seconds over the last 20 s to 6 min; null until there are enough polls. */
export function createSpeedMeter() {
  let runId: string | null = null
  let samples: Sample[] = []
  return {
    reset() {
      runId = null
      samples = []
    },
    add(id: string, wall: number, sim: number): number | null {
      const last = samples[samples.length - 1]
      if (id !== runId || (last && sim - last.sim > JUMP_SIM_MS)) this.reset()
      runId = id
      samples = [...samples.filter((item) => wall - item.wall <= MAX_WINDOW_MS), { wall, sim }]
      let first = samples.length - 1
      while (first > 0 && (wall - samples[first].wall < MIN_WINDOW_MS || sim - samples[first].sim < MIN_SIM_MS)) first--
      const used = samples.slice(first)
      if (used.length < 4 || wall - used[0].wall < MIN_WINDOW_MS / 2) return null
      return Math.max(0, slope(used))
    },
  }
}
