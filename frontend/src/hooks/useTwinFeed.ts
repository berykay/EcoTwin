import { useEffect, useState } from 'react'
import { ApiError } from '../services/demoApi'
import { getAlerts, getRecommendations, getRuns } from '../services/dashboardApi'
import type { Alert, Recommendation, Run } from '../types/dashboard'

const POLL_MS = 2000
const KEEP_RECOMMENDATIONS = 500
const KEEP_ALERT_CHANGES = 200
/** Pages read per poll while catching up with a long run. */
const MAX_PAGES = 5
const RECOMMENDATION_PAGE = 100
const ALERT_PAGE = 200

export type TwinFeed = {
  runId: string | null
  /** Commands with their reason, oldest first (the newest KEEP_RECOMMENDATIONS). */
  recommendations: Recommendation[]
  /** Alerts not cleared yet (UR-AL-04). */
  activeAlerts: Alert[]
  /** Raised or cleared alerts, newest change first. */
  alertChanges: Alert[]
  /** Every run, newest first. */
  runs: Run[]
  offline: boolean
}

const EMPTY: TwinFeed = { runId: null, recommendations: [], activeAlerts: [], alertChanges: [], runs: [], offline: false }

function is404(error: unknown) {
  return error instanceof ApiError && error.status === 404
}

/**
 * One shared poll of the twin's decisions and alerts, read with the cursors of
 * the contract (since/next) so no item is missed between two polls, and of the
 * run list. The newest twin run is followed; a new run starts a fresh log.
 */
export function useTwinFeed(): TwinFeed {
  const [feed, setFeed] = useState<TwinFeed>(EMPTY)

  useEffect(() => {
    let stopped = false
    let timer: number | undefined
    const controller = new AbortController()
    const signal = controller.signal
    let runId: string | null = null
    let recCursor = 0
    let alertCursor: string | null = null
    let recommendations: Recommendation[] = []
    let alertChanges: Alert[] = []

    const reset = (next: string | null) => {
      runId = next
      recCursor = 0
      alertCursor = null
      recommendations = []
      alertChanges = []
    }

    const readRecommendations = async () => {
      for (let page = 0; page < MAX_PAGES; page++) {
        const answer = await getRecommendations(recCursor, signal)
        if (answer.run_id !== runId) {
          reset(answer.run_id)
          continue
        }
        recommendations = [...recommendations, ...answer.items].slice(-KEEP_RECOMMENDATIONS)
        recCursor = answer.next
        if (answer.items.length < RECOMMENDATION_PAGE) return
      }
    }

    const readAlerts = async () => {
      let active: Alert[] = []
      for (let page = 0; page < MAX_PAGES; page++) {
        const answer = await getAlerts(alertCursor, signal)
        if (answer.run_id !== runId) return active // the recommendations call follows run changes
        active = answer.active
        // An alert can appear twice (raised, later cleared): keep its newest version.
        const ids = new Set(answer.items.map((item) => item.alert_id))
        alertChanges = [...answer.items.slice().reverse(), ...alertChanges.filter((item) => !ids.has(item.alert_id))]
          .slice(0, KEEP_ALERT_CHANGES)
        alertCursor = answer.next
        if (answer.items.length < ALERT_PAGE) break
      }
      return active
    }

    const poll = async () => {
      let offline = false
      let activeAlerts: Alert[] = []
      let runs: Run[] = []
      try {
        await readRecommendations()
        activeAlerts = await readAlerts()
      } catch (error) {
        if (signal.aborted) return
        if (is404(error)) reset(null) // no twin run yet
        else offline = true
      }
      try {
        runs = (await getRuns(signal)).runs
      } catch (error) {
        if (signal.aborted) return
        if (!is404(error)) offline = true
      }
      if (stopped) return
      setFeed((previous) => ({
        runId,
        recommendations,
        alertChanges,
        // A passing failure keeps what was shown.
        activeAlerts: offline ? previous.activeAlerts : activeAlerts,
        runs: offline && runs.length === 0 ? previous.runs : runs,
        offline,
      }))
      timer = window.setTimeout(poll, POLL_MS)
    }

    void poll()
    return () => {
      stopped = true
      controller.abort()
      window.clearTimeout(timer)
    }
  }, [])

  return feed
}
