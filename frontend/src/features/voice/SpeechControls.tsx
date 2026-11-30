import { useI18n } from '../../i18n/useI18n.ts'
import type { Playback } from './useVoicePlayback.ts'

const small =
  'inline-flex min-h-10 items-center gap-1.5 rounded-lg border border-stone-300 bg-white px-3 text-sm font-semibold text-stone-800 hover:bg-stone-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-orange-700 disabled:opacity-50 dark:border-stone-600 dark:bg-stone-900 dark:text-stone-100 dark:hover:bg-stone-800'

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
      className={`inline-flex min-h-12 items-center gap-2 rounded-xl border px-3 font-semibold focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-orange-700 ${
        enabled
          ? 'border-orange-700 bg-orange-700 text-white hover:bg-orange-800'
          : 'border-stone-300 bg-white text-stone-800 hover:bg-stone-50 dark:border-stone-700 dark:bg-stone-900 dark:text-stone-100'
      }`}
    >
      <SpeakerIcon muted={!enabled} />
      <span>{t.speech.switchLabel}</span>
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
          <span role="status" className="text-xs text-stone-600 dark:text-stone-400">
            {mine?.phase === 'loading' ? t.speech.loading : t.speech.playing}
          </span>
        </>
      ) : (
        <button type="button" className={small} onClick={() => onPlay(turnId)} aria-label={hasAudio ? t.speech.replay : t.speech.play}>
          <span aria-hidden="true">▶</span> {hasAudio ? t.speech.replay : t.speech.play}
        </button>
      )}
      {mine?.phase === 'blocked' && (
        <span role="status" className="text-xs text-stone-700 dark:text-stone-300">
          {t.speech.blocked}
        </span>
      )}
      {mine?.phase === 'error' && mine.error && (
        <span role="alert" className="text-xs text-red-700 dark:text-red-300">
          {t.speech.errors[mine.error]}
        </span>
      )}
    </div>
  )
}
