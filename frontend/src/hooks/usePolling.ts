import { useEffect, useRef, useState } from 'react'
import { ApiError } from '../services/demoApi'
import { isMissingEndpoint } from '../services/dashboardApi'

export type Polled<T> = {
  data: T | null
  /** ok: last request succeeded; missing: 404/405/501 (no run yet, or endpoint not built); error: other HTTP error; offline: no answer. */
  status: 'loading' | 'ok' | 'missing' | 'error' | 'offline'
  httpStatus: number | null
}

/**
 * Calls load every intervalMs (0 = once) and keeps the last good answer.
 * key restarts polling, e.g. when a query parameter changes.
 */
export function usePolling<T>(load: (signal: AbortSignal) => Promise<T>, intervalMs: number, key = ''): Polled<T> {
  const [state, setState] = useState<Polled<T> & { key: string }>({ data: null, status: 'loading', httpStatus: null, key })
  const loadRef = useRef(load)
  useEffect(() => { loadRef.current = load })

  useEffect(() => {
    let stopped = false
    let timer: number | undefined
    const controller = new AbortController()

    const poll = async () => {
      try {
        const data = await loadRef.current(controller.signal)
        if (stopped) return
        setState({ data, status: 'ok', httpStatus: null, key })
      } catch (error) {
        if (stopped) return
        const httpStatus = error instanceof ApiError ? error.status : null
        const status = httpStatus === null ? 'offline' : isMissingEndpoint(httpStatus) ? 'missing' : 'error'
        // A missing run or endpoint has no data; a passing failure keeps the last answer.
        setState((previous) => ({ data: status === 'missing' || previous.key !== key ? null : previous.data, status, httpStatus, key }))
      }
      if (!stopped && intervalMs > 0) timer = window.setTimeout(poll, intervalMs)
    }

    void poll()
    return () => {
      stopped = true
      controller.abort()
      window.clearTimeout(timer)
    }
  }, [intervalMs, key])

  return state.key === key ? state : { data: null, status: 'loading', httpStatus: null }
}
