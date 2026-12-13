import { useI18n } from '../../i18n/useI18n.ts'
import type { Playback } from './useVoicePlayback.ts'

const small =
  'inline-flex min-h-10 items-center gap-1.5 rounded-lg border border-line bg-surface px-3 text-sm font-semibold text-ink hover:bg-sunken focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand-fg disabled:opacity-50'

function SpeakerIcon({ muted }: { muted: boolean }) {
  return (
    <svg aria-hidden="true" viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="2">
      <path d="M4 9h4l5-4v14l-5-4H4z" strokeLinejoin="round" />
      {muted ? <path d="M17 9l4 6M21 9l-4 6" strokeLinecap="round" /> : <path d="M16.5 8.5a5 5 0 0 1 0 7M19 6a8.5 8.5 0 0 1 0 12" strokeLinecap="round" />}
    </svg>
  )
}

/** The chat header's "Spoken replies" switch. OFF by default; only this switch changes it. */
export function SpokenRepliesSwitch({ enabled, onChange }: { enabled: boolean; onChange: (on: boolean) => void }) {
  const { t } = useI18n()
  return (
    <button
      type="button"
      role="switch"
      aria-checked={enabled}
      title={t.speech.switchHint}
      onClick={() => onChange(!enabled)}
      className={`inline-flex min-h-11 shrink-0 items-center gap-2 rounded-xl border px-3 text-sm font-semibold focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand-fg ${
        enabled
          ? 'border-brand bg-brand text-on-solid hover:bg-brand-hover'
          : 'border-line bg-surface text-ink hover:bg-sunken'
      }`}
    >
      <SpeakerIcon muted={!enabled} />
      <span className="sr-only sm:not-sr-only">{t.speech.switchLabel}</span>
      <span className="text-sm font-normal">{enabled ? t.speech.on : t.speech.off}</span>
    </button>
  )
}

/** The chat header's "Hands-free" switch. OFF by default; only this switch changes it. */
export function HandsFreeSwitch({ enabled, onChange }: { enabled: boolean; onChange: (on: boolean) => void }) {
  const { t } = useI18n()
  return (
    <button
      type="button"
      role="switch"
      aria-checked={enabled}
      title={t.handsFree.hint}
      onClick={() => onChange(!enabled)}
      className={`inline-flex min-h-11 shrink-0 items-center gap-2 rounded-xl border px-3 text-sm font-semibold focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand-fg ${
        enabled
          ? 'border-accent bg-accent text-on-accent hover:bg-accent-hover'
          : 'border-line bg-surface text-ink hover:bg-sunken'
      }`}
    >
      <svg aria-hidden="true" viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="2">
        <path d="M12 3a3 3 0 0 0-3 3v6a3 3 0 0 0 6 0V6a3 3 0 0 0-3-3z" strokeLinejoin="round" />
        <path d="M5 11a7 7 0 0 0 14 0M12 18v3" strokeLinecap="round" />
      </svg>
      <span>{t.handsFree.label}</span>
      <span className="text-sm font-normal">{enabled ? t.speech.on : t.speech.off}</span>
    </button>
  )
}

/** Play / Replay / Stop for one eligible assistant reply, with its state. */
export function ReplyAudio({
  turnId,
  playback,
  hasAudio,
  onPlay,
  onStop,
}: {
  turnId: number
  playback: Playback | null
  hasAudio: boolean
  onPlay: (turnId: number) => void
  onStop: () => void
}) {
  const { t } = useI18n()
  const mine = playback?.turnId === turnId ? playback : null
  const active = mine?.phase === 'loading' || mine?.phase === 'playing'
  return (
    <div className="mt-2 flex flex-wrap items-center gap-2" data-testid={`reply-audio-${turnId}`}>
      {active ? (
        <>
          <button type="button" className={small} onClick={onStop} aria-label={t.speech.stop}>
            <span aria-hidden="true">■</span> {t.speech.stop}
          </button>
          <span role="status" className="text-xs text-muted">
            {mine?.phase === 'loading' ? t.speech.loading : t.speech.playing}
          </span>
        </>
      ) : (
        <button type="button" className={small} onClick={() => onPlay(turnId)} aria-label={hasAudio ? t.speech.replay : t.speech.play}>
          <span aria-hidden="true">▶</span> {hasAudio ? t.speech.replay : t.speech.play}
        </button>
      )}
      {mine?.phase === 'blocked' && (
        <span role="status" className="text-xs text-muted">
          {t.speech.blocked}
        </span>
      )}
      {mine?.phase === 'error' && mine.error && (
        <span role="alert" className="text-xs text-danger">
          {t.speech.errors[mine.error]}
        </span>
      )}
    </div>
  )
}
