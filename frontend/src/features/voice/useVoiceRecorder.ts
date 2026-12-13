import { useCallback, useEffect, useRef, useState } from 'react'

/** Recordings stop by themselves here (Sarvam's synchronous limit is 30 s). */
export const MAX_RECORDING_MS = 28_000
/** Shorter recordings hold no usable speech and are discarded with a message. */
export const MIN_RECORDING_MS = 700

/**
 * Formats in order of preference. Each must be one the backend accepts
 * (backend/app/modules/voice/audio.py): WebM/Opus (Chrome, Edge, Firefox), Ogg/Opus
 * (Firefox), MP4/AAC (Safari).
 */
export const PREFERRED_TYPES = [
  'audio/webm;codecs=opus',
  'audio/webm',
  'audio/ogg;codecs=opus',
  'audio/ogg',
  'audio/mp4;codecs=mp4a.40.2',
  'audio/mp4',
  'audio/aac',
] as const

/** Container types the backend accepts, without codec parameters. */
const BACKEND_TYPES = new Set(['audio/webm', 'audio/ogg', 'audio/mp4', 'audio/x-m4a', 'audio/aac', 'audio/mpeg', 'audio/wav'])

export type RecorderError =
  | 'insecure' // not HTTPS or localhost: browsers hide the microphone
  | 'unsupported' // no MediaRecorder / getUserMedia
  | 'unsupported_format' // no recording format the backend accepts
  | 'denied'
  | 'no_microphone'
  | 'mic_unavailable' // in use elsewhere, or a hardware / OS problem
  | 'too_short'
  | 'empty'
  | 'failed'

export type RecorderState = 'idle' | 'starting' | 'recording'

/** Why voice input cannot work in this browser at all, or null if it can. */
export function voiceSupport(): RecorderError | null {
  if (typeof window === 'undefined') return 'unsupported'
  if (window.isSecureContext === false) return 'insecure'
  if (typeof window.MediaRecorder === 'undefined' || !navigator.mediaDevices?.getUserMedia) return 'unsupported'
  return null
}

/** The first preferred format this browser can record, or null. */
export function pickRecordingType(): string | null {
  const isSupported = window.MediaRecorder?.isTypeSupported?.bind(window.MediaRecorder)
  if (!isSupported) return null
  return PREFERRED_TYPES.find((type) => isSupported(type)) ?? null
}

/** Whether a recorded Blob's type is one the backend accepts (never renamed to fit). */
export function backendAccepts(type: string): boolean {
  return BACKEND_TYPES.has(type.split(';', 1)[0].trim().toLowerCase())
}

function permissionError(error: unknown): RecorderError {
  const name = error instanceof DOMException || error instanceof Error ? error.name : ''
  if (name === 'NotAllowedError' || name === 'SecurityError') return 'denied'
  if (name === 'NotFoundError' || name === 'OverconstrainedError') return 'no_microphone'
  if (name === 'NotReadableError' || name === 'AbortError') return 'mic_unavailable'
  if (name === 'TypeError') return 'insecure' // some browsers throw this outside a secure context
  return 'mic_unavailable'
}

interface Options {
  /** Called once with the finished recording. Never called after cancel or unmount. */
  onRecorded: (audio: Blob) => void
  onError: (error: RecorderError) => void
  /**
   * Hands-free: stop by itself once the speaker has gone quiet, and give up quietly if nobody
   * speaks. Needs the browser's AudioContext; without it the Stop button works as always.
   */
  autoStop?: boolean
}

/** Hands-free listening: how loud counts as speech, and how long a pause ends the message. */
export const SPEECH_LEVEL = 0.035
export const SILENCE_AFTER_SPEECH_MS = 1400
export const GIVE_UP_WITHOUT_SPEECH_MS = 8000

/** The loudness (0 to 1, root mean square) of the samples an analyser holds. */
export function loudness(samples: Uint8Array): number {
  if (samples.length === 0) return 0
  let sum = 0
  for (const sample of samples) {
    const centred = (sample - 128) / 128
    sum += centred * centred
  }
  return Math.sqrt(sum / samples.length)
}

/**
 * Decides when a hands-free recording should end. Feed it the loudness and the time of each
 * sample: 'stop' after a pause that follows speech, 'cancel' if nobody spoke, else 'continue'.
 */
export function createSilenceWatch() {
  let spokeAt: number | null = null
  let quietSince: number | null = null
  let loudSamples = 0
  return (level: number, elapsedMs: number): 'continue' | 'stop' | 'cancel' => {
    if (level >= SPEECH_LEVEL) {
      loudSamples += 1
      if (loudSamples >= 2 && spokeAt === null) spokeAt = elapsedMs
      quietSince = null
      return 'continue'
    }
    if (spokeAt === null) return elapsedMs >= GIVE_UP_WITHOUT_SPEECH_MS ? 'cancel' : 'continue'
    quietSince ??= elapsedMs
    return elapsedMs - quietSince >= SILENCE_AFTER_SPEECH_MS && elapsedMs >= MIN_RECORDING_MS ? 'stop' : 'continue'
  }
}

/**
 * Records one voice message with the browser's MediaRecorder. The microphone tracks are
 * stopped whenever recording ends: stop, cancel, the 28 s limit, an error or unmount. The
 * audio is handed to `onRecorded` and not kept here.
 */
export function useVoiceRecorder({ onRecorded, onError, autoStop = false }: Options) {
  const [state, setState] = useState<RecorderState>('idle')
  const [elapsedMs, setElapsedMs] = useState(0)
  const stream = useRef<MediaStream | null>(null)
  const recorder = useRef<MediaRecorder | null>(null)
  const timer = useRef<ReturnType<typeof setInterval> | null>(null)
  const startedAt = useRef(0)
  const discard = useRef(false) // cancel or unmount: drop the audio
  const attempt = useRef(0) // a newer start or a cancel makes an older permission prompt stale
  const callbacks = useRef({ onRecorded, onError, autoStop })
  const meter = useRef<{ context: AudioContext; analyser: AnalyserNode } | null>(null)
  useEffect(() => {
    callbacks.current = { onRecorded, onError, autoStop } // read only by recorder events, after render
  })

  const releaseMicrophone = useCallback(() => {
    if (timer.current !== null) clearInterval(timer.current)
    timer.current = null
    void meter.current?.context.close().catch(() => undefined)
    meter.current = null
    stream.current?.getTracks().forEach((track) => track.stop())
    stream.current = null
  }, [])

  const finish = useCallback(
    (keep: boolean) => {
      const active = recorder.current
      discard.current = !keep
      attempt.current += 1 // a permission prompt still open is now stale
      if (active && active.state !== 'inactive') {
        active.stop() // onstop releases the microphone and hands over the audio
      } else {
        recorder.current = null
        releaseMicrophone()
        setState('idle')
      }
    },
    [releaseMicrophone],
  )

  const stop = useCallback(() => finish(true), [finish])
  const cancel = useCallback(() => finish(false), [finish])

  const start = useCallback(async () => {
    if (recorder.current || stream.current) return // one recording at a time
    const unsupported = voiceSupport()
    if (unsupported) {
      callbacks.current.onError(unsupported)
      return
    }
    const mimeType = pickRecordingType()
    if (!mimeType) {
      callbacks.current.onError('unsupported_format')
      return
    }
    const mine = ++attempt.current
    setState('starting')
    let media: MediaStream
    try {
      media = await navigator.mediaDevices.getUserMedia({ audio: true })
    } catch (error) {
      if (mine === attempt.current) {
        setState('idle')
        callbacks.current.onError(permissionError(error))
      }
      return
    }
    if (mine !== attempt.current) {
      media.getTracks().forEach((track) => track.stop()) // cancelled or unmounted while asking
      return
    }
    stream.current = media
    const chunks: Blob[] = []
    let active: MediaRecorder
    try {
      active = new MediaRecorder(media, { mimeType })
    } catch {
      releaseMicrophone()
      setState('idle')
      callbacks.current.onError('unsupported_format')
      return
    }
    recorder.current = active
    discard.current = false
    active.ondataavailable = (event: BlobEvent) => {
      if (event.data && event.data.size > 0) chunks.push(event.data)
    }
    active.onerror = () => {
      discard.current = true
      recorder.current = null
      releaseMicrophone()
      setState('idle')
      callbacks.current.onError('failed')
    }
    active.onstop = () => {
      const duration = Date.now() - startedAt.current
      const dropped = discard.current
      recorder.current = null
      releaseMicrophone()
      setState('idle')
      setElapsedMs(0)
      if (dropped) return
      const type = active.mimeType || mimeType
      const audio = new Blob(chunks, { type })
      chunks.length = 0
      if (duration < MIN_RECORDING_MS) callbacks.current.onError('too_short')
      else if (audio.size === 0) callbacks.current.onError('empty')
      else if (!backendAccepts(type)) callbacks.current.onError('unsupported_format')
      else callbacks.current.onRecorded(audio)
    }
    startedAt.current = Date.now()
    setElapsedMs(0)
    try {
      active.start()
    } catch {
      recorder.current = null
      releaseMicrophone()
      setState('idle')
      callbacks.current.onError('failed')
      return
    }
    setState('recording')
    // Hands-free: listen to the level so the recording can end by itself. Any problem here
    // (no AudioContext, a refused context) leaves the ordinary Stop button and the limit.
    let watch: ReturnType<typeof createSilenceWatch> | null = null
    let samples: Uint8Array<ArrayBuffer> | null = null
    if (callbacks.current.autoStop && typeof AudioContext !== 'undefined') {
      try {
        const context = new AudioContext()
        const analyser = context.createAnalyser()
        analyser.fftSize = 1024
        context.createMediaStreamSource(media).connect(analyser)
        meter.current = { context, analyser }
        samples = new Uint8Array(analyser.fftSize)
        watch = createSilenceWatch()
      } catch {
        meter.current = null
      }
    }
    timer.current = setInterval(() => {
      const elapsed = Date.now() - startedAt.current
      setElapsedMs(Math.min(elapsed, MAX_RECORDING_MS))
      if (elapsed >= MAX_RECORDING_MS) {
        finish(true) // the limit: stop, but never send
        return
      }
      if (watch && samples && meter.current) {
        meter.current.analyser.getByteTimeDomainData(samples)
        const verdict = watch(loudness(samples), elapsed)
        if (verdict === 'stop') finish(true)
        else if (verdict === 'cancel') finish(false)
      }
    }, 200)
  }, [finish, releaseMicrophone])

  // Unmount (for example navigating to another screen) or leaving the page: drop the
  // recording and release the microphone.
  useEffect(() => {
    const leave = () => finish(false)
    window.addEventListener('pagehide', leave)
    return () => {
      window.removeEventListener('pagehide', leave)
      finish(false)
    }
  }, [finish])

  return { state, elapsedMs, start, stop, cancel }
}
