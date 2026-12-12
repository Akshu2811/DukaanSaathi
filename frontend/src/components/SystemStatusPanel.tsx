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
    good: 'bg-success',
    warn: 'bg-warning',
    bad: 'bg-danger-solid',
    idle: 'bg-muted',
  }[tone]
  return <span aria-hidden className={`inline-block size-2.5 shrink-0 rounded-full ${color}`} />
}

function Row({ label, value, tone }: { label: string; value: string; tone: 'good' | 'warn' | 'bad' | 'idle' }) {
  return (
    <div className="flex items-center justify-between gap-4 py-2">
      <dt className="text-muted">{label}</dt>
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
    <section aria-label={t.systemStatus} className="pt-2">

      {status.state === 'loading' && <p className="text-muted">{t.checking}</p>}

      {status.state === 'error' && (
        <div className="space-y-3">
          <dl>
            <Row label={t.backend} value={t.unavailable} tone="bad" />
          </dl>
          <p className="text-sm break-words text-muted">{status.message}</p>
          <button
            type="button"
            onClick={onRetry}
            className="min-h-11 rounded-lg bg-ink px-4 font-medium text-bg"
          >
            {t.retry}
          </button>
        </div>
      )}

      {status.state === 'ready' && (
        <dl className="divide-y divide-line">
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
