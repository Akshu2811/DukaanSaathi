import type { LanguageCode } from '../../api/types.ts'
import { Button } from '../../components/ui.tsx'
import { useI18n } from '../../i18n/useI18n.ts'
import type { VoiceError } from './useVoiceInput.ts'
import { MAX_RECORDING_MS } from './useVoiceRecorder.ts'

function clock(ms: number): string {
  const seconds = Math.floor(ms / 1000)
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, '0')}`
}

function MicIcon() {
  return (
    <svg aria-hidden="true" viewBox="0 0 24 24" className="h-6 w-6" fill="none" stroke="currentColor" strokeWidth="2">
      <rect x="9" y="3" width="6" height="11" rx="3" />
      <path d="M5 11a7 7 0 0 0 14 0M12 18v3" strokeLinecap="round" />
    </svg>
  )
}

/** The composer's microphone button (idle state only). */
export function MicButton({ disabled, onClick, hint }: { disabled: boolean; onClick: () => void; hint?: string }) {
  const { t } = useI18n()
  return (
    <Button
      variant="secondary"
      className="px-3 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-orange-700"
      aria-label={t.voice.record}
      title={hint ?? t.voice.record}
      disabled={disabled}
      onClick={onClick}
    >
      <MicIcon />
    </Button>
  )
}

/** Recording, transcribing and voice errors, shown just above the composer. */
export function VoicePanel({
  recording,
  starting,
  transcribing,
  elapsedMs,
  error,
  onStop,
  onCancel,
  onDismissError,
}: {
  recording: boolean
  starting: boolean
  transcribing: boolean
  elapsedMs: number
  error: VoiceError | null
  onStop: () => void
  onCancel: () => void
  onDismissError: () => void
}) {
  const { t } = useI18n()
  return (
    <>
      {(recording || starting) && (
        <div className="flex flex-wrap items-center gap-3 rounded-xl border border-red-300 bg-red-50 p-3 dark:border-red-800 dark:bg-red-950">
          <span aria-hidden="true" className="h-3 w-3 animate-pulse rounded-full bg-red-600" />
          <p role="status" className="font-semibold text-red-800 dark:text-red-200">
            {starting ? t.voice.starting : t.voice.recording}
          </p>
          {recording && (
            <span role="timer" aria-label={t.voice.elapsed} className="font-mono text-lg tabular-nums text-red-800 dark:text-red-200">
              {clock(elapsedMs)} / {clock(MAX_RECORDING_MS)}
            </span>
          )}
          <div className="ml-auto flex gap-2">
            <Button onClick={onStop} disabled={!recording}>
              {t.voice.stop}
            </Button>
            <Button variant="secondary" onClick={onCancel}>
              {t.voice.cancel}
            </Button>
          </div>
        </div>
      )}
      {transcribing && (
        <p role="status" className="text-sm text-stone-600 dark:text-stone-400">
          {t.voice.transcribing}
        </p>
      )}
      {error && (
        <div role="alert" className="flex flex-wrap items-center gap-3 rounded-xl border border-red-300 bg-red-50 p-3 text-red-800 dark:border-red-800 dark:bg-red-950 dark:text-red-200">
          <p className="flex-1">{t.voice.errors[error]}</p>
          <Button variant="secondary" onClick={onDismissError}>
            {t.voice.dismiss}
          </Button>
        </div>
      )}
    </>
  )
}

/** Shown while the composer holds a transcript that has not been sent. */
export function ReviewBanner({ language, onDiscard }: { language: LanguageCode | null; onDiscard: () => void }) {
  const { t } = useI18n()
  return (
    <div className="flex flex-wrap items-center gap-3 rounded-xl border border-orange-300 bg-orange-50 p-3 dark:border-orange-800 dark:bg-orange-950">
      <p role="status" className="flex-1 text-sm text-stone-800 dark:text-stone-100">
        <span className="font-semibold">{t.voice.reviewTitle}</span> {t.voice.reviewText}
        {language && <span className="block text-stone-600 dark:text-stone-400">{t.voice.heardIn(language)}</span>}
      </p>
      <Button variant="secondary" onClick={onDiscard}>
        {t.voice.discard}
      </Button>
    </div>
  )
}
