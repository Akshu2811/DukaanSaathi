import { useCallback, useEffect, useState } from 'react'
import { getCapabilities, getHealth } from '../api/client.ts'
import type { CapabilitiesResponse, HealthResponse } from '../api/types.ts'

export type SystemStatus =
  | { state: 'loading' }
  | { state: 'error'; message: string }
  | { state: 'ready'; health: HealthResponse; capabilities: CapabilitiesResponse }

export function useSystemStatus() {
  const [status, setStatus] = useState<SystemStatus>({ state: 'loading' })
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    Promise.all([getHealth(controller.signal), getCapabilities(controller.signal)])
      .then(([health, capabilities]) => setStatus({ state: 'ready', health, capabilities }))
      .catch((error: unknown) => {
        if (controller.signal.aborted) return
        setStatus({ state: 'error', message: error instanceof Error ? error.message : String(error) })
      })
    return () => controller.abort()
  }, [attempt])

  const retry = useCallback(() => {
    setStatus({ state: 'loading' })
    setAttempt((n) => n + 1)
  }, [])

  return { status, retry }
}
