import { useCallback, useEffect, useEffectEvent, useState } from 'react'

export interface ApiState<T> {
  data: T | undefined
  error: unknown
  loading: boolean
  reload: () => void
}

interface Settled<T> {
  requestKey: string
  data: T | undefined
  error: unknown
}

/**
 * Loads data from the API, and loads again whenever `key` changes or `reload()` is called.
 * State is only set from settled responses, tagged with the request they belong to, so
 * responses that arrive late never overwrite newer ones.
 */
export function useApi<T>(load: (signal: AbortSignal) => Promise<T>, key: string): ApiState<T> {
  const [version, setVersion] = useState(0)
  const [settled, setSettled] = useState<Settled<T> | null>(null)
  const requestKey = `${key}#${version}`
  const run = useEffectEvent((signal: AbortSignal) => load(signal))

  useEffect(() => {
    const controller = new AbortController()
    run(controller.signal).then(
      (data) => {
        if (!controller.signal.aborted) setSettled({ requestKey, data, error: null })
      },
      (error: unknown) => {
        if (!controller.signal.aborted) setSettled((prev) => ({ requestKey, data: prev?.data, error }))
      },
    )
    return () => controller.abort()
  }, [requestKey])

  const reload = useCallback(() => setVersion((v) => v + 1), [])
  const loading = settled?.requestKey !== requestKey
  return { data: settled?.data, error: loading ? null : settled?.error, loading, reload }
}
