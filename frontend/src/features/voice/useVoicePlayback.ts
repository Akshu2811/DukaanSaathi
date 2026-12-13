import { useCallback, useEffect, useRef, useState } from 'react'
import { ApiError, synthesizeSpeech } from '../../api/client.ts'

export type PlaybackPhase = 'loading' | 'playing' | 'blocked' | 'error'
export type PlaybackError = 'unavailable' | 'rate_limited' | 'cannot_play' | 'failed' | 'network'

/** What the one active reply is doing. Every other reply is idle. */
export interface Playback {
  turnId: number
  phase: PlaybackPhase
  error?: PlaybackError
}

/** Fetched audio kept for Replay (as object URLs); the oldest is released beyond this. */
export const MAX_CACHED_REPLIES = 5
/** At most this many replies of one assistant answer are read one after another. */
export const MAX_SEQUENCE = 3

export function playbackErrorFor(error: unknown): PlaybackError {
  if (!(error instanceof ApiError)) return 'failed'
  switch (error.code) {
    case 'VOICE_UNAVAILABLE':
      return 'unavailable'
    case 'VOICE_RATE_LIMITED':
      return 'rate_limited'
    case 'TURN_NOT_FOUND':
    case 'TURN_NOT_SPEAKABLE':
    case 'NOTHING_TO_SPEAK':
    case 'INVALID_AUDIO':
    case 'VALIDATION_ERROR':
      return 'cannot_play'
    case 'NETWORK_ERROR':
      return 'network'
    default:
      return 'failed'
  }
}

/**
 * Plays stored assistant replies through one shared <audio> element. One reply at a time:
 * starting another, Stop, leaving the page or unmounting stops the current one (and cancels
 * a request still loading). Audio is requested by turn id only, kept as object URLs for
 * Replay (at most MAX_CACHED_REPLIES, released when evicted and on unmount), never stored.
 */
export function useVoicePlayback() {
  const [current, setCurrent] = useState<Playback | null>(null)
  const [cached, setCached] = useState<number[]>([]) // turns with audio ready for Replay
  // Counts replies that were read to their end (not stopped): hands-free listens again after one.
  const [finished, setFinished] = useState(0)
  const element = useRef<HTMLAudioElement | null>(null)
  const urls = useRef(new Map<number, string>())
  const loading = useRef<{ turnId: number; controller: AbortController } | null>(null)
  const queue = useRef<number[]>([])
  const generation = useRef(0) // bumped by every start / stop: older async steps give up
  const playTurnRef = useRef<(turnId: number) => Promise<void>>(async () => {})

  const remember = useCallback((turnId: number, url: string) => {
    urls.current.set(turnId, url)
    while (urls.current.size > MAX_CACHED_REPLIES) {
      const [oldest, oldUrl] = urls.current.entries().next().value as [number, string]
      urls.current.delete(oldest)
      URL.revokeObjectURL(oldUrl)
    }
    setCached([...urls.current.keys()])
  }, [])

  const audio = useCallback((): HTMLAudioElement => {
    if (element.current) return element.current
    const el = new Audio()
    el.preload = 'auto'
    el.addEventListener('ended', () => {
      const next = queue.current.shift()
      if (next !== undefined) void playTurnRef.current(next)
      else {
        setCurrent(null)
        setFinished((count) => count + 1)
      }
    })
    el.addEventListener('error', () => {
      if (!el.getAttribute('src')) return // cleared on purpose
      queue.current = []
      setCurrent((now) => (now ? { turnId: now.turnId, phase: 'error', error: 'cannot_play' } : now))
    })
    element.current = el
    return el
  }, [])

  const halt = useCallback(() => {
    generation.current += 1
    queue.current = []
    loading.current?.controller.abort()
    loading.current = null
    const el = element.current
    if (el) {
      el.pause()
      el.currentTime = 0
    }
  }, [])

  const playTurn = useCallback(
    async (turnId: number) => {
      if (loading.current?.turnId === turnId) return // already being fetched: never twice
      const mine = ++generation.current
      loading.current?.controller.abort()
      loading.current = null
      element.current?.pause()
      let url = urls.current.get(turnId)
      if (!url) {
        const controller = new AbortController()
        loading.current = { turnId, controller }
        setCurrent({ turnId, phase: 'loading' })
        let audioBlob: Blob
        try {
          audioBlob = await synthesizeSpeech(turnId, controller.signal)
        } catch (error) {
          if (mine === generation.current && !controller.signal.aborted) {
            queue.current = []
            setCurrent({ turnId, phase: 'error', error: playbackErrorFor(error) })
          }
          return
        } finally {
          if (loading.current?.controller === controller) loading.current = null
        }
        if (mine !== generation.current) return // stopped, or another reply started
        url = URL.createObjectURL(audioBlob)
        remember(turnId, url)
      }
      const el = audio()
      el.src = url
      try {
        await el.play()
      } catch (error) {
        if (mine !== generation.current) return
        queue.current = []
        // Autoplay refused (no user gesture yet): offer Play instead of retrying.
        const blocked = error instanceof DOMException && error.name === 'NotAllowedError'
        setCurrent(blocked ? { turnId, phase: 'blocked' } : { turnId, phase: 'error', error: 'cannot_play' })
        return
      }
      if (mine === generation.current) setCurrent({ turnId, phase: 'playing' })
    },
    [audio, remember],
  )

  useEffect(() => {
    playTurnRef.current = playTurn
  }, [playTurn])

  /** Play (or replay) one reply, stopping anything else. */
  const play = useCallback(
    (turnId: number) => {
      if (loading.current?.turnId === turnId) return
      queue.current = []
      void playTurn(turnId)
    },
    [playTurn],
  )

  /** Read the replies of one new answer in order (at most MAX_SEQUENCE), replacing any other. */
  const playSequence = useCallback(
    (turnIds: number[]) => {
      if (turnIds.length === 0) return
      halt()
      const [first, ...rest] = turnIds.slice(0, MAX_SEQUENCE)
      queue.current = rest
      void playTurn(first)
    },
    [halt, playTurn],
  )

  const stop = useCallback(() => {
    halt()
    setCurrent(null)
  }, [halt])

  useEffect(() => {
    const leave = () => stop()
    window.addEventListener('pagehide', leave)
    const cache = urls.current
    return () => {
      window.removeEventListener('pagehide', leave)
      halt()
      const el = element.current
      if (el) {
        el.removeAttribute('src')
        el.load?.()
      }
      element.current = null
      cache.forEach((url) => URL.revokeObjectURL(url))
      cache.clear()
    }
  }, [halt, stop])

  return { current, cached, finished, play, playSequence, stop }
}
