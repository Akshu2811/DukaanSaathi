import { useI18n } from '../../i18n/useI18n.ts'

interface Props {
  voiceAvailable: boolean
}

/**
 * Phase 0 shell for the assistant. Typed input is the primary path and is wired up in Phase 2.
 * Voice is added in Phase 4. Both controls are disabled until the backend can handle them.
 */
export function AssistantPanel({ voiceAvailable }: Props) {
  const { t } = useI18n()
  return (
    <section className="rounded-2xl border border-stone-200 bg-white p-5 dark:border-stone-800 dark:bg-stone-900">
      <h2 className="mb-4 text-lg font-semibold">{t.assistant}</h2>

      <div className="mb-4 rounded-xl bg-stone-100 p-4 text-sm text-stone-600 dark:bg-stone-800 dark:text-stone-300">
        {t.comingSoon}
      </div>

      <form className="flex flex-col gap-3 sm:flex-row" onSubmit={(event) => event.preventDefault()}>
        <input
          type="text"
          disabled
          placeholder={t.typePlaceholder}
          aria-label={t.typePlaceholder}
          className="min-h-12 flex-1 rounded-xl border border-stone-300 bg-white px-4 text-base disabled:cursor-not-allowed disabled:opacity-60 dark:border-stone-700 dark:bg-stone-950"
        />
        <div className="flex gap-3">
          <button
            type="button"
            disabled
            title={voiceAvailable ? t.mic : t.voiceUnavailable}
            className="min-h-12 flex-1 rounded-xl border border-orange-700 px-5 font-medium text-orange-700 disabled:cursor-not-allowed disabled:opacity-50 sm:flex-none dark:border-orange-400 dark:text-orange-400"
          >
            🎤 {t.mic}
          </button>
          <button
            type="submit"
            disabled
            className="min-h-12 flex-1 rounded-xl bg-orange-700 px-5 font-medium text-white disabled:cursor-not-allowed disabled:opacity-50 sm:flex-none"
          >
            {t.send}
          </button>
        </div>
      </form>

      {!voiceAvailable && <p className="mt-3 text-sm text-stone-500">{t.voiceUnavailable}</p>}
    </section>
  )
}
