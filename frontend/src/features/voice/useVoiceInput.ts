import { useCallback, useEffect, useRef, useState } from 'react'
import { ApiError, transcribeAudio } from '../../api/client.ts'
import type { LanguageCode, TranscriptionResponse } from '../../api/types.ts'
import { useVoiceRecorder, type RecorderError } from './useVoiceRecorder.ts'

export type VoiceError = RecorderError | 'too_large' | 'rate_limited' | 'unavailable' | 'network' | 'not_understood'

/** A backend error code from POST /voice/transcriptions -> a message key. */
export function voiceErrorFor(error: unknown): VoiceError {
  if (!(error instanceof ApiError)) return 'unavailable'
  switch (error.code) {
    case 'AUDIO_TOO_LARGE':
      return 'too_large'
    case 'AUDIO_FORMAT_UNSUPPORTED':
      return 'unsupported_format'
    case 'AUDIO_EMPTY':
    case 'NOTHING_HEARD':
      return 'empty'
    case 'AUDIO_MALFORMED':
    case 'AUDIO_REJECTED':
    case 'AUDIO_INCOMPLETE':
      return 'not_understood'
    case 'VOICE_RATE_LIMITED':
      return 'rate_limited'
    case 'NETWORK_ERROR':
      return 'network'
    default:
      return 'unavailable' // VOICE_UNAVAILABLE and anything unexpected: type instead
  }
}

interface Options {
  /** The app's manual language (a hint for transcription), or null in Auto mode. */
  language: LanguageCode | null
  /** The transcript, for the shopkeeper to review. Never sent anywhere from here. */
  onTranscript: (result: TranscriptionResponse) => void
  /** Hands-free: the recording ends by itself after a pause (see useVoiceRecorder). */
  autoStop?: boolean
}

/**
 * Record, upload, return text: the whole voice-input step and nothing more. One upload at a
 * time; an upload still running when the screen goes away is cancelled and ignored.
 */
export function useVoiceInput({ language, onTranscript, autoStop = false }: Options) {
  const [transcribing, setTranscribing] = useState(false)
  const [error, setError] = useState<VoiceError | null>(null)
  const upload = useRef<AbortController | null>(null)
  const latest = useRef({ language, onTranscript })
  useEffect(() => {
    latest.current = { language, onTranscript } // read only by the upload callback, after render
  })

  const onRecorded = useCallback(async (audio: Blob) => {
    if (upload.current) return // never two uploads at once
    const controller = new AbortController()
    upload.current = controller
    setTranscribing(true)
    try {
      const result = await transcribeAudio(audio, latest.current.language, controller.signal)
      if (controller.signal.aborted) return
      if (!result.text.trim()) setError('empty')
      else latest.current.onTranscript(result)
    } catch (err) {
      if (!controller.signal.aborted) setError(voiceErrorFor(err))
    } finally {
      if (upload.current === controller) {
        upload.current = null
        setTranscribing(false)
      }
    }
  }, [])

  const recorder = useVoiceRecorder({ onRecorded: (audio) => void onRecorded(audio), onError: setError, autoStop })

  useEffect(
    () => () => {
      upload.current?.abort() // leaving the screen: the transcript is no longer wanted
      upload.current = null
    },
    [],
  )

  const start = useCallback(() => {
    if (upload.current) return
    setError(null)
    void recorder.start()
  }, [recorder])

  return {
    recorderState: recorder.state,
    elapsedMs: recorder.elapsedMs,
    transcribing,
    error,
    start,
    stop: recorder.stop,
    cancel: recorder.cancel,
    clearError: () => setError(null),
  }
}
