import { LanguageSelector } from './components/LanguageSelector.tsx'
import { SystemStatusPanel } from './components/SystemStatusPanel.tsx'
import { AssistantPanel } from './features/assistant/AssistantPanel.tsx'
import { useLanguagePreference } from './hooks/useLanguagePreference.ts'
import { useSystemStatus } from './hooks/useSystemStatus.ts'
import { UI_STRINGS } from './i18n/strings.ts'

export default function App() {
  const [language, setLanguage] = useLanguagePreference()
  const { status, retry } = useSystemStatus()

  // In auto mode the UI uses the backend's default language until a detected language exists (Phase 2).
  const uiLanguage =
    language !== 'auto'
      ? language
      : status.state === 'ready'
        ? status.capabilities.default_language
        : 'en'
  const t = UI_STRINGS[uiLanguage]

  const voiceAvailable =
    status.state === 'ready' &&
    status.capabilities.providers.some((p) => p.kind === 'stt' && p.available)

  return (
    <div lang={uiLanguage} className="mx-auto flex min-h-svh max-w-3xl flex-col gap-6 px-4 py-6 sm:py-10">
      <header className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-orange-700 dark:text-orange-400">
            DukaanSaathi
          </h1>
          <p className="text-stone-600 dark:text-stone-400">{t.tagline}</p>
        </div>
        <LanguageSelector value={language} onChange={setLanguage} t={t} />
      </header>

      <main className="flex flex-col gap-6">
        <AssistantPanel t={t} voiceAvailable={voiceAvailable} />
        <SystemStatusPanel status={status} onRetry={retry} t={t} />
      </main>
    </div>
  )
}
