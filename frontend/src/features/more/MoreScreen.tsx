import {
  Check,
  ChevronDown,
  ChevronRight,
  HandCoins,
  History,
  LogOut,
  PackagePlus,
  UserPlus,
  Wallet,
  Package,
  type LucideIcon,
} from 'lucide-react'
import type { LanguagePreference } from '../../api/types.ts'
import { SystemStatusPanel } from '../../components/SystemStatusPanel.tsx'
import { Button, Card, PageHeader, SectionLabel } from '../../components/ui.tsx'
import type { SystemStatus } from '../../hooks/useSystemStatus.ts'
import { LANGUAGE_OPTIONS } from '../../i18n/languages.ts'
import { useI18n } from '../../i18n/useI18n.ts'
import { href } from '../../router.ts'

interface Props {
  status: SystemStatus
  onRetry: () => void
  /** The app's one language choice (the same value the header's language box shows and changes). */
  language: LanguagePreference
  onLanguage: (language: LanguagePreference) => void
  onSignOut: () => void
}

/**
 * The "More" page: the screens that are not in the phone's bottom bar, the language choice,
 * whether the shop's server is reachable, and sign-out. Only screens that exist are listed.
 */
export function MoreScreen({ status, onRetry, language, onLanguage, onSignOut }: Props) {
  const { t } = useI18n()
  const links: { path: string; icon: LucideIcon; label: string }[] = [
    { path: '/repayment', icon: HandCoins, label: t.recordRepayment },
    { path: '/products', icon: Package, label: t.navProducts },
    { path: '/purchases', icon: PackagePlus, label: t.navPurchases },
    { path: '/expenses', icon: Wallet, label: t.expensesLink },
    { path: '/history', icon: History, label: t.navHistory },
    { path: '/customers/new', icon: UserPlus, label: t.addCustomer },
  ]
  const languages: { value: LanguagePreference; label: string }[] = [
    { value: 'auto', label: t.autoDetect },
    ...LANGUAGE_OPTIONS,
  ]
  const connected = status.state === 'ready' && status.health.database.ok
  return (
    <div className="flex max-w-2xl flex-col gap-7">
      <PageHeader title={t.moreTitle} subtitle={t.moreIntro} />

      <section aria-label={t.moreBusiness} className="flex flex-col gap-2">
        <SectionLabel>{t.moreBusiness}</SectionLabel>
        <Card flush>
          <ul className="divide-y divide-line">
            {links.map(({ path, icon: Icon, label }) => (
              <li key={path}>
                <a href={href(path)} className="flex min-h-14 items-center gap-3 px-4 hover:bg-sunken">
                  <span aria-hidden className="flex size-9 items-center justify-center rounded-lg bg-brand-soft text-brand-fg">
                    <Icon className="size-5" />
                  </span>
                  <span className="min-w-0 flex-1 font-medium">{label}</span>
                  <ChevronRight aria-hidden className="size-5 text-muted" />
                </a>
              </li>
            ))}
          </ul>
        </Card>
      </section>

      <section aria-label={t.morePreferences} className="flex flex-col gap-2">
        <SectionLabel>{t.morePreferences}</SectionLabel>
        <Card flush>
          <div role="radiogroup" aria-label={t.interfaceLanguage}>
            <p className="px-4 pt-4 font-semibold">{t.interfaceLanguage}</p>
            <div className="mt-2 grid grid-cols-2 gap-2 px-4">
              {languages.map((option) => {
                const chosen = option.value === language
                return (
                  <button
                    key={option.value}
                    type="button"
                    role="radio"
                    aria-checked={chosen}
                    onClick={() => onLanguage(option.value)}
                    className={`flex min-h-12 items-center justify-between gap-3 rounded-xl border px-4 text-left font-medium ${
                      chosen ? 'border-brand-fg bg-brand-soft text-brand-fg' : 'border-line hover:bg-sunken'
                    }`}
                  >
                    {option.label}
                    {chosen ? <Check aria-hidden className="size-5" /> : null}
                  </button>
                )
              })}
            </div>
            <div className="flex flex-col gap-1 p-4 text-sm text-muted">
              <p>{t.languageAutoHint}</p>
              <p>{t.languageScreensOnly}</p>
            </div>
          </div>
        </Card>
      </section>

      <section aria-label={t.moreConnection} className="flex flex-col gap-2">
        <SectionLabel>{t.moreConnection}</SectionLabel>
        <Card flush>
          <div className="flex flex-wrap items-center gap-3 p-4">
            <span
              aria-hidden
              className={`size-2.5 shrink-0 rounded-full ${
                status.state === 'loading' ? 'bg-muted' : connected ? 'bg-success' : 'bg-danger-solid'
              }`}
            />
            <p className="min-w-0 flex-1 font-medium">
              {status.state === 'loading' ? t.checking : connected ? t.connectionOk : t.connectionProblem}
            </p>
            {status.state === 'error' ? (
              <Button variant="secondary" className="min-h-11" onClick={onRetry}>
                {t.retry}
              </Button>
            ) : null}
          </div>
          {/* The diagnostics stay available, one tap away, for whoever is helping with a problem. */}
          <details className="group border-t border-line">
            <summary className="flex min-h-12 cursor-pointer list-none items-center justify-between gap-3 px-4 text-sm font-medium text-muted hover:bg-sunken [&::-webkit-details-marker]:hidden">
              {t.technicalDetails}
              <ChevronDown aria-hidden className="size-4 transition-transform group-open:rotate-180" />
            </summary>
            <div className="border-t border-line px-4 pb-3">
              <SystemStatusPanel status={status} onRetry={onRetry} />
            </div>
          </details>
        </Card>
      </section>

      <Button variant="secondary" className="self-start" onClick={onSignOut}>
        <LogOut aria-hidden className="size-4" />
        {t.auth.signOut}
      </Button>
    </div>
  )
}
