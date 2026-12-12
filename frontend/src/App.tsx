import { useState } from 'react'
import { BottomNav } from './components/BottomNav.tsx'
import { Button, ErrorBanner, Loading } from './components/ui.tsx'
import { LanguageSelector } from './components/LanguageSelector.tsx'
import { SystemStatusPanel } from './components/SystemStatusPanel.tsx'
import { ChatScreen } from './features/assistant/ChatScreen.tsx'
import { CustomerLedgerScreen } from './features/customers/CustomerLedgerScreen.tsx'
import { CustomersScreen } from './features/customers/CustomersScreen.tsx'
import { RegisterCustomerScreen } from './features/customers/RegisterCustomerScreen.tsx'
import { SignInScreen } from './features/auth/SignInScreen.tsx'
import { useAuth } from './features/auth/useAuth.ts'
import { DashboardScreen } from './features/dashboard/DashboardScreen.tsx'
import { HistoryScreen } from './features/ledger/HistoryScreen.tsx'
import { RecordRepaymentScreen } from './features/ledger/RecordRepaymentScreen.tsx'
import { RecordSaleScreen } from './features/ledger/RecordSaleScreen.tsx'
import { ExpensesScreen } from './features/expenses/ExpensesScreen.tsx'
import { PurchasesScreen } from './features/purchases/PurchasesScreen.tsx'
import { useLanguagePreference } from './hooks/useLanguagePreference.ts'
import { useSystemStatus, type SystemStatus } from './hooks/useSystemStatus.ts'
import type { LanguageCode } from './api/types.ts'
import { I18nContext, makeI18n } from './i18n/useI18n.ts'
import { href, useRoute, type Route } from './router.ts'

function customerIdParam(route: Route): number | null {
  const value = Number(route.params.get('customer'))
  return Number.isInteger(value) && value > 0 ? value : null
}

interface ChatLanguage {
  languageOverride: LanguageCode | null
  onLanguage: (language: LanguageCode) => void
}

function Screen({
  route,
  status,
  onRetry,
  chat,
}: {
  route: Route
  status: SystemStatus
  onRetry: () => void
  chat: ChatLanguage
}) {
  const ledgerMatch = /^\/customers\/(\d+)$/.exec(route.path)
  if (ledgerMatch) return <CustomerLedgerScreen key={ledgerMatch[1]} customerId={Number(ledgerMatch[1])} />

  switch (route.path) {
    case '/sale':
      return <RecordSaleScreen key={route.params.toString()} initialCustomerId={customerIdParam(route)} />
    case '/repayment':
      return <RecordRepaymentScreen key={route.params.toString()} initialCustomerId={customerIdParam(route)} />
    case '/customers':
      return <CustomersScreen />
    case '/customers/new':
      return <RegisterCustomerScreen />
    case '/history':
      return <HistoryScreen />
    case '/purchases':
      return <PurchasesScreen />
    case '/expenses':
      return <ExpensesScreen />
    default:
      return <HomeScreen status={status} onRetry={onRetry} chat={chat} />
  }
}

function HomeScreen({ status, onRetry, chat }: { status: SystemStatus; onRetry: () => void; chat: ChatLanguage }) {
  // Re-mount the dashboard after the chat saves a sale, so today's figures are fresh.
  const [saved, setSaved] = useState(0)
  return (
    <div className="flex flex-col gap-4">
      <ChatScreen
        onSaved={() => setSaved((n) => n + 1)}
        languageOverride={chat.languageOverride}
        onLanguage={chat.onLanguage}
        // The microphone appears only when the backend has a working speech-to-text provider.
        voiceInput={
          status.state === 'ready' &&
          status.capabilities.providers.some((provider) => provider.kind === 'stt' && provider.available)
        }
        // Spoken replies are offered only when the backend has a working text-to-speech provider.
        voiceOutput={
          status.state === 'ready' &&
          status.capabilities.providers.some((provider) => provider.kind === 'tts' && provider.available)
        }
      />
      <DashboardScreen key={saved} />
      <SystemStatusPanel status={status} onRetry={onRetry} />
    </div>
  )
}

export default function App() {
  const [language, setLanguage] = useLanguagePreference()
  const { status, retry } = useSystemStatus()
  const route = useRoute()
  // Round 3 Module 4: nothing but the sign-in screen is shown until GET /auth/me succeeds. The
  // server enforces this on every request; the UI only follows it.
  const { auth, signedIn, signOut, retry: retryAuth } = useAuth()

  // Auto mode follows the language the assistant detected in the conversation, else the default.
  const [detected, setDetected] = useState<LanguageCode | null>(null)
  const uiLanguage =
    language !== 'auto'
      ? language
      : (detected ?? (status.state === 'ready' ? status.capabilities.default_language : 'en'))
  const chat: ChatLanguage = { languageOverride: language === 'auto' ? null : language, onLanguage: setDetected }
  const i18n = makeI18n(uiLanguage)

  return (
    <I18nContext.Provider value={i18n}>
      <div lang={uiLanguage} className="mx-auto flex min-h-svh max-w-3xl flex-col gap-4 px-4 pt-4 pb-24 sm:pt-8">
        <header className="flex flex-wrap items-center justify-between gap-3">
          <a href={href('/')}>
            <h1 className="text-2xl font-bold tracking-tight text-orange-700 dark:text-orange-400">DukaanSaathi</h1>
            <p className="text-sm text-stone-600 dark:text-stone-400">{i18n.t.tagline}</p>
          </a>
          <div className="flex flex-wrap items-center gap-2">
            {auth.state === 'signed-in' ? (
              <>
                <span className="text-sm text-stone-600 dark:text-stone-400" aria-label={i18n.t.auth.shop}>
                  {auth.user.shop_name} · {auth.user.username}
                </span>
                <Button variant="secondary" className="min-h-10 px-3 text-sm" onClick={() => void signOut()}>
                  {i18n.t.auth.signOut}
                </Button>
              </>
            ) : null}
            <LanguageSelector value={language} onChange={setLanguage} />
          </div>
        </header>
        <main>
          {auth.state === 'signed-in' ? (
            // Keyed by user: a different sign-in starts every screen afresh.
            <Screen key={auth.user.user_id} route={route} status={status} onRetry={retry} chat={chat} />
          ) : auth.state === 'signed-out' ? (
            <SignInScreen expired={auth.expired} onSignedIn={signedIn} />
          ) : auth.state === 'error' ? (
            <ErrorBanner error={auth.error}>
              <Button variant="secondary" className="mt-2" onClick={retryAuth}>
                {i18n.t.auth.retry}
              </Button>
            </ErrorBanner>
          ) : (
            <Loading />
          )}
        </main>
      </div>
      {auth.state === 'signed-in' ? <BottomNav currentPath={route.path} /> : null}
    </I18nContext.Provider>
  )
}
