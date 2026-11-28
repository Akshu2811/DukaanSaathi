import type { ProviderInfo } from '../api/types.ts'
import type { SystemStatus } from '../hooks/useSystemStatus.ts'
import type { UiStrings } from '../i18n/strings.ts'
import { useI18n } from '../i18n/useI18n.ts'

interface Props {
  status: SystemStatus
  onRetry: () => void
}

function Dot({ tone }: { tone: 'good' | 'warn' | 'bad' | 'idle' }) {
  const color = {
    good: 'bg-emerald-500',
    warn: 'bg-amber-500',
    bad: 'bg-red-500',
    idle: 'bg-stone-400',
  }[tone]
  return <span aria-hidden className={`inline-block size-2.5 shrink-0 rounded-full ${color}`} />
}

function Row({ label, value, tone }: { label: string; value: string; tone: 'good' | 'warn' | 'bad' | 'idle' }) {
  return (
    <div className="flex items-center justify-between gap-4 py-2">
      <dt className="text-stone-600 dark:text-stone-400">{label}</dt>
      <dd className="flex items-center gap-2 text-right font-medium">
        <Dot tone={tone} />
        {value}
      </dd>
    </div>
  )
}

function providerLabel(kind: ProviderInfo['kind'], t: UiStrings): string {
  return { stt: t.speechInput, tts: t.speechOutput, llm: t.understanding }[kind]
}

export function SystemStatusPanel({ status, onRetry }: Props) {
  const { t } = useI18n()
  return (
    <section className="rounded-2xl border border-stone-200 bg-white p-5 dark:border-stone-800 dark:bg-stone-900">
      <h2 className="mb-2 text-lg font-semibold">{t.systemStatus}</h2>

      {status.state === 'loading' && <p className="text-stone-500">{t.checking}</p>}

      {status.state === 'error' && (
        <div className="space-y-3">
          <dl>
            <Row label={t.backend} value={t.unavailable} tone="bad" />
          </dl>
          <p className="text-sm break-words text-stone-500">{status.message}</p>
          <button
            type="button"
            onClick={onRetry}
            className="min-h-11 rounded-lg bg-stone-900 px-4 font-medium text-white dark:bg-stone-100 dark:text-stone-900"
          >
            {t.retry}
          </button>
        </div>
      )}

      {status.state === 'ready' && (
        <dl className="divide-y divide-stone-100 dark:divide-stone-800">
          <Row label={t.backend} value={`${t.connected} · v${status.health.version}`} tone="good" />
          <Row
            label={t.database}
            value={
              !status.health.database.ok
                ? t.unavailable
                : status.health.database.migrations_current
                  ? t.connected
                  : t.needsMigration
            }
            tone={
              !status.health.database.ok
                ? 'bad'
                : status.health.database.migrations_current
                  ? 'good'
                  : 'warn'
            }
          />
          {status.capabilities.providers.map((provider) => (
            <Row
              key={provider.kind}
              label={providerLabel(provider.kind, t)}
              value={provider.available ? `${t.ready} · ${provider.active}` : t.notConfigured}
              tone={provider.available ? 'good' : 'idle'}
            />
          ))}
        </dl>
      )}
    </section>
  )
}
