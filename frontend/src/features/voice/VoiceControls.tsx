import { CircleAlert, Mic, PencilLine, Square } from 'lucide-react'
import type { LanguageCode } from '../../api/types.ts'
import { Button } from '../../components/ui.tsx'
import { Decor } from '../../components/Decor.tsx'
import { useI18n } from '../../i18n/useI18n.ts'
import type { VoiceError } from './useVoiceInput.ts'
import { MAX_RECORDING_MS } from './useVoiceRecorder.ts'

function clock(ms: number): string {
  const seconds = Math.floor(ms / 1000)
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, '0')}`
}

/** The composer's microphone button (idle state only). */
export function MicButton({ disabled, onClick, hint }: { disabled: boolean; onClick: () => void; hint?: string }) {
  const { t } = useI18n()
  return (
    // Saffron marks the voice assistant everywhere, so the microphone is the one saffron control.
    <button
      type="button"
      className="flex size-12 shrink-0 items-center justify-center rounded-full bg-accent text-on-accent transition-colors hover:bg-accent-hover disabled:cursor-not-allowed disabled:opacity-50"
      aria-label={t.voice.record}
      title={hint ?? t.voice.record}
      disabled={disabled}
      onClick={onClick}
    >
      <Mic aria-hidden className="size-5" />
    </button>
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
        // Listening: the microphone inside sound rings. The rings only show that the microphone is
        // on; they are not a meter of the sound it hears.
        <div className="relative flex flex-col items-center gap-2 overflow-hidden rounded-2xl border border-line bg-surface px-4 pt-3 pb-5 text-center shadow-card">
          <div aria-hidden className="relative flex size-36 items-center justify-center">
            <Decor kind="rings" className={`inset-0 text-accent ${recording ? 'ring-breathe' : 'opacity-50'}`} />
            <span className="relative flex size-16 items-center justify-center rounded-full bg-accent text-on-accent shadow-raised">
              <Mic className="size-7" />
            </span>
          </div>
          <p role="status" className="text-xl font-bold tracking-tight">
            {starting ? t.voice.starting : t.voice.recording}
          </p>
          {recording && (
            <span role="timer" aria-label={t.voice.elapsed} className="text-sm font-semibold text-muted tabular-nums">
              {clock(elapsedMs)} / {clock(MAX_RECORDING_MS)}
            </span>
          )}
          <div className="mt-2 flex flex-wrap justify-center gap-2">
            <Button onClick={onStop} disabled={!recording}>
              <Square aria-hidden className="size-4 fill-current" />
              {t.voice.stop}
            </Button>
            <Button variant="secondary" onClick={onCancel}>
              {t.voice.cancel}
            </Button>
          </div>
        </div>
      )}
      {transcribing && (
        <p role="status" className="flex items-center gap-2 rounded-2xl border border-line bg-surface p-3 text-sm font-medium text-ink">
          <span aria-hidden className="size-2.5 animate-pulse rounded-full bg-accent" />
          {t.voice.transcribing}
        </p>
      )}
      {error && (
        <div role="alert" className="flex flex-wrap items-center gap-3 rounded-2xl border border-danger/40 bg-danger-soft p-3 text-danger">
          <CircleAlert aria-hidden className="size-5 shrink-0" />
          <p className="min-w-0 flex-1">{t.voice.errors[error]}</p>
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
    <div className="flex flex-wrap items-center gap-3 rounded-2xl border border-brand/30 bg-brand-soft p-3">
      <PencilLine aria-hidden className="size-5 shrink-0 text-brand-fg" />
      <p role="status" className="min-w-0 flex-1 text-sm text-ink">
        <span className="font-semibold">{t.voice.reviewTitle}</span> {t.voice.reviewText}
        {language && <span className="block text-muted">{t.voice.heardIn(language)}</span>}
      </p>
      <Button variant="secondary" onClick={onDiscard}>
        {t.voice.discard}
      </Button>
    </div>
  )
}
