import { useState } from 'react'
import { LogOut } from 'lucide-react'
import { AppNav } from './components/AppNav.tsx'
import { BrandMark } from './components/BrandMark.tsx'
import { Button, ErrorBanner, Loading } from './components/ui.tsx'
import { LanguageSelector } from './components/LanguageSelector.tsx'
import { ChatScreen } from './features/assistant/ChatScreen.tsx'
import { CustomerLedgerScreen } from './features/customers/CustomerLedgerScreen.tsx'
import { CustomersScreen } from './features/customers/CustomersScreen.tsx'
import { RegisterCustomerScreen } from './features/customers/RegisterCustomerScreen.tsx'
import { SignInScreen } from './features/auth/SignInScreen.tsx'
import { SignUpScreen } from './features/auth/SignUpScreen.tsx'
import { useAuth } from './features/auth/useAuth.ts'
import { DashboardScreen } from './features/dashboard/DashboardScreen.tsx'
import { HistoryScreen } from './features/ledger/HistoryScreen.tsx'
import { RecordRepaymentScreen } from './features/ledger/RecordRepaymentScreen.tsx'
import { RecordSaleScreen } from './features/ledger/RecordSaleScreen.tsx'
import { ExpensesScreen } from './features/expenses/ExpensesScreen.tsx'
import { MoreScreen } from './features/more/MoreScreen.tsx'
import { ProductDetailScreen } from './features/products/ProductDetailScreen.tsx'
import { ProductFormScreen } from './features/products/ProductFormScreen.tsx'
import { ProductsScreen } from './features/products/ProductsScreen.tsx'
import { PurchasesScreen } from './features/purchases/PurchasesScreen.tsx'
import { VoiceStatesPreview } from './features/voice/VoiceStatesPreview.tsx'
import { useLanguagePreference } from './hooks/useLanguagePreference.ts'
import { useSystemStatus, type SystemStatus } from './hooks/useSystemStatus.ts'
import type { LanguageCode, LanguagePreference } from './api/types.ts'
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

/** What the More page needs from the app: the one language choice, and sign-out. */
interface Preferences {
  language: LanguagePreference
  onLanguage: (language: LanguagePreference) => void
  onSignOut: () => void
}

function Screen({
  route,
  status,
  onRetry,
  chat,
  preferences,
}: {
  route: Route
  status: SystemStatus
  onRetry: () => void
  chat: ChatLanguage
  preferences: Preferences
}) {
  const ledgerMatch = /^\/customers\/(\d+)$/.exec(route.path)
  if (ledgerMatch) return <CustomerLedgerScreen key={ledgerMatch[1]} customerId={Number(ledgerMatch[1])} />

  const productMatch = /^\/products\/(\d+)(\/edit)?$/.exec(route.path)
  if (productMatch) {
    const id = Number(productMatch[1])
    return productMatch[2] ? <ProductFormScreen key={`edit-${id}`} productId={id} /> : <ProductDetailScreen key={id} productId={id} />
  }

  switch (route.path) {
    case '/products':
      return <ProductsScreen />
    case '/products/new':
      return <ProductFormScreen key="new" />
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
    case '/assistant':
      return (
        <ChatScreen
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
      )
    case '/more':
      return <MoreScreen status={status} onRetry={onRetry} {...preferences} />
    case '/dev/voice':
      // Development only: fixed sample states of the voice controls, for reviewing their styling.
      return import.meta.env.DEV ? <VoiceStatesPreview /> : <DashboardScreen />
    default:
      // The dashboard loads its figures each time it opens, so it is current after the assistant saves.
      return <DashboardScreen />
  }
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
  // Only a language the backend supports is sent to the assistant. Kannada is for the screens
  // only, so with Kannada chosen the assistant detects the language of each message, as in Auto.
  const chat: ChatLanguage = {
    languageOverride: language === 'auto' || language === 'kn' ? null : language,
    onLanguage: setDetected,
  }
  const i18n = makeI18n(uiLanguage)
  const languageSelector = <LanguageSelector value={language} onChange={setLanguage} />
  // Sign-up is offered only where the server says it is turned on; otherwise accounts are made
  // with the server's script and this screen never appears.
  const [signingUp, setSigningUp] = useState(false)
  const signupOffered = status.state === 'ready' && status.capabilities.signup_enabled === true

  if (auth.state !== 'signed-in') {
    return (
      <I18nContext.Provider value={i18n}>
        <div lang={uiLanguage} className="relative min-h-dvh">
          <div className="absolute top-4 right-4 z-10">{languageSelector}</div>
          <main>
            {auth.state === 'signed-out' && signingUp && signupOffered ? (
              <SignUpScreen
                onSignedIn={(user) => {
                  setSigningUp(false)
                  signedIn(user)
                }}
                onBack={() => setSigningUp(false)}
              />
            ) : auth.state === 'signed-out' ? (
              <SignInScreen
                expired={auth.expired}
                onSignedIn={signedIn}
                onCreateAccount={signupOffered ? () => setSigningUp(true) : undefined}
              />
            ) : (
              <div className="mx-auto flex min-h-dvh max-w-md flex-col justify-center px-4">
                {auth.state === 'error' ? (
                  <ErrorBanner error={auth.error}>
                    <Button variant="secondary" className="mt-2" onClick={retryAuth}>
                      {i18n.t.auth.retry}
                    </Button>
                  </ErrorBanner>
                ) : (
                  <Loading />
                )}
              </div>
            )}
          </main>
        </div>
      </I18nContext.Provider>
    )
  }

  // The assistant fills the screen and keeps its message box in view; other screens scroll.
  const fullHeight = route.path === '/assistant'
  return (
    <I18nContext.Provider value={i18n}>
      <div lang={uiLanguage} className="relative lg:pl-60">
        {/* The flowing colour behind every screen. Background only. */}
        <span aria-hidden data-decor="flow-bg" className="flow-bg" />
        <div
          className={`relative mx-auto flex w-full max-w-5xl flex-col px-4 pb-[calc(5.75rem+env(safe-area-inset-bottom))] sm:px-6 lg:px-8 lg:pb-8 ${
            fullHeight ? 'h-dvh' : 'min-h-dvh'
          }`}
        >
          <header className="flex items-center gap-2 py-3 lg:py-5">
            <a href={href('/')} className="flex items-center gap-2 lg:hidden">
              <BrandMark />
              <h1 className="sr-only">DukaanSaathi</h1>
            </a>
            <span className="mr-auto min-w-0 truncate text-sm font-medium text-muted" aria-label={i18n.t.auth.shop}>
              {auth.user.shop_name} · {auth.user.username}
            </span>
            {languageSelector}
            {/* On a phone, sign-out is on the More page, which leaves room for the shop's name here. */}
            <span className="hidden lg:block">
              <Button variant="secondary" className="min-h-11 px-3 text-sm" onClick={() => void signOut()}>
                <LogOut aria-hidden className="size-4" />
                {i18n.t.auth.signOut}
              </Button>
            </span>
          </header>
          <main className={fullHeight ? 'flex min-h-0 flex-1 flex-col' : 'flex-1'}>
            {/* Keyed by user: a different sign-in starts every screen afresh. */}
            <Screen
              key={auth.user.user_id}
              route={route}
              status={status}
              onRetry={retry}
              chat={chat}
              preferences={{ language, onLanguage: setLanguage, onSignOut: () => void signOut() }}
            />
          </main>
        </div>
      </div>
      <AppNav currentPath={route.path} />
    </I18nContext.Provider>
  )
}
