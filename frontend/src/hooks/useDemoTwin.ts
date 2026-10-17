import { useCallback, useEffect, useRef, useState } from 'react'
import { ApiError, getDemoRoom, setVentilation } from '../services/demoApi'
import type { DemoRoom } from '../types/demo'

const POLL_MS = 2000
const REQUEST_TIMEOUT_MS = 5000
const POST_TIMEOUT_MS = 7000
export const CONFIRM_TIMEOUT_MS = 12000

/**
 * loading: no answer yet · live: fresh telemetry · stale: API answers but the
 * newest sample is old · empty: API answers without any sample · offline: the
 * last request failed (the previous sample is kept only as context).
 */
export type FeedState = 'loading' | 'live' | 'stale' | 'empty' | 'offline'

/**
 * A command is only "confirmed" when telemetry of the same run reports both
 * its id and the requested state. HTTP 202 only moves it to "awaiting".
 */
export type CommandPhase = 'idle' | 'sending' | 'awaiting' | 'confirmed' | 'timeout' | 'failed' | 'superseded'

export type CommandStatus = {
  phase: CommandPhase
  enabled: boolean | null
  commandId: string | null
  confirmedSequence: number | null
  /** Turkish text shown by the UI; null shows the idle explanation. */
  message: string | null
}

export type RunRestart = { previousRunId: string; runId: string }

type Pending = { commandId: string; enabled: boolean; runId: string; timer: number }

const IDLE: CommandStatus = { phase: 'idle', enabled: null, commandId: null, confirmedSequence: null, message: null }

export function useDemoTwin() {
  const [room, setRoom] = useState<DemoRoom | null>(null)
  const [feed, setFeed] = useState<FeedState>('loading')
  const [command, setCommand] = useState<CommandStatus>(IDLE)
  const [runRestart, setRunRestart] = useState<RunRestart | null>(null)
  const pendingRef = useRef<Pending | null>(null)
  const runIdRef = useRef<string | null>(null)

  useEffect(() => {
    let stopped = false
    let timer: number | undefined
    let activeRequest: AbortController | undefined

    const poll = async () => {
      activeRequest = new AbortController()
      let requestTimedOut = false
      const deadline = window.setTimeout(() => {
        requestTimedOut = true
        activeRequest?.abort()
      }, REQUEST_TIMEOUT_MS)
      try {
        const next = await getDemoRoom(activeRequest.signal)
        if (stopped) return
        setRoom(next)
        setFeed(!next.latest ? 'empty' : next.stale ? 'stale' : 'live')

        const latest = next.latest
        if (latest) {
          const previousRunId = runIdRef.current
          if (previousRunId && previousRunId !== latest.run_id) {
            setRunRestart({ previousRunId, runId: latest.run_id })
          }
          runIdRef.current = latest.run_id
        }

        const pending = pendingRef.current
        if (pending && latest && latest.run_id !== pending.runId) {
          window.clearTimeout(pending.timer)
          pendingRef.current = null
          setCommand({
            phase: 'superseded', enabled: pending.enabled, commandId: pending.commandId, confirmedSequence: null,
            message: 'Simülasyon yeniden başladı; komut bu oturumda doğrulanamadı.',
          })
        } else if (pending && latest && !next.stale
          && latest.last_command_id === pending.commandId && latest.ventilation_on === pending.enabled) {
          window.clearTimeout(pending.timer)
          pendingRef.current = null
          setCommand({
            phase: 'confirmed', enabled: pending.enabled, commandId: pending.commandId, confirmedSequence: latest.sequence,
            message: pending.enabled ? 'Havalandırmanın açıldığı ölçümle doğrulandı.' : 'Havalandırmanın kapandığı ölçümle doğrulandı.',
          })
        }
      } catch (error) {
        if (stopped) return
        if (error instanceof DOMException && error.name === 'AbortError' && !requestTimedOut) return
        setFeed('offline')
      } finally {
        window.clearTimeout(deadline)
        if (!stopped) timer = window.setTimeout(poll, POLL_MS)
      }
    }

    void poll()
    return () => {
      stopped = true
      if (timer !== undefined) window.clearTimeout(timer)
      activeRequest?.abort()
      if (pendingRef.current) window.clearTimeout(pendingRef.current.timer)
    }
  }, [])

  const latest = room?.latest ?? null
  const canCommand = feed === 'live' && latest !== null && command.phase !== 'sending' && command.phase !== 'awaiting'

  const requestVentilation = useCallback(async (enabled: boolean, runId: string) => {
    if (pendingRef.current) return
    setCommand({ phase: 'sending', enabled, commandId: null, confirmedSequence: null, message: null })
    const controller = new AbortController()
    const deadline = window.setTimeout(() => controller.abort(), POST_TIMEOUT_MS)
    try {
      const response = await setVentilation(enabled, controller.signal)
      const timer = window.setTimeout(() => {
        if (pendingRef.current?.commandId !== response.command_id) return
        pendingRef.current = null
        setCommand({
          phase: 'timeout', enabled, commandId: response.command_id, confirmedSequence: null,
          message: `Komut yayımlandı ama ${CONFIRM_TIMEOUT_MS / 1000} sn içinde ölçümle doğrulanmadı. Gösterilen durum son ölçümdür.`,
        })
      }, CONFIRM_TIMEOUT_MS)
      pendingRef.current = { commandId: response.command_id, enabled, runId, timer }
      setCommand({
        phase: 'awaiting', enabled, commandId: response.command_id, confirmedSequence: null,
        message: 'Komut yayımlandı; cihazın ölçümle onaylaması bekleniyor.',
      })
    } catch (error) {
      setCommand({
        phase: 'failed', enabled, commandId: null, confirmedSequence: null,
        message: error instanceof DOMException && error.name === 'AbortError' ? 'Komut isteği zaman aşımına uğradı. Gerçek durumu yeni ölçümden izleyin.'
          : error instanceof ApiError && error.status === 503 ? 'Komut servisine şu anda ulaşılamıyor.'
          : error instanceof ApiError ? `Komut gönderilemedi (HTTP ${error.status}).`
          : 'Komut gönderilemedi.',
      })
    } finally {
      window.clearTimeout(deadline)
    }
  }, [])

  const toggleVentilation = useCallback(() => {
    if (!canCommand || !latest) return
    void requestVentilation(!latest.ventilation_on, latest.run_id)
  }, [canCommand, latest, requestVentilation])

  const dismissRunRestart = useCallback(() => setRunRestart(null), [])

  return { room, latest, feed, command, canCommand, toggleVentilation, runRestart, dismissRunRestart }
}
