import { Eye, EyeOff } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { signUp } from '../../api/client.ts'
import type { SignedInUser } from '../../api/types.ts'
import { Button, ErrorBanner, Field, ScreenTitle } from '../../components/ui.tsx'
import { useI18n } from '../../i18n/useI18n.ts'
import { AuthLayout } from './AuthLayout.tsx'

/**
 * Sign-up: a new shop and its owner (POST /auth/register). Shown only when the server says it
 * offers sign-up. Every rule (the username and password rules, unique names, how many shops may
 * be created) is the server's; this form only sends what was typed and shows the server's answer.
 */
export function SignUpScreen({ onSignedIn, onBack }: { onSignedIn: (user: SignedInUser) => void; onBack: () => void }) {
  const { t } = useI18n()
  const [shopName, setShopName] = useState('')
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<unknown>(null)
  const ready = shopName.trim() !== '' && username.trim() !== '' && password !== ''

  async function submit(event: FormEvent) {
    event.preventDefault()
    if (busy || !ready) return
    setBusy(true) // the button stays disabled, so one tap creates at most one shop
    setError(null)
    try {
      const user = await signUp({ shop_name: shopName, username, password })
      setPassword('')
      onSignedIn(user)
    } catch (caught) {
      setError(caught)
      setBusy(false)
    }
  }

  return (
    <AuthLayout>
      <form onSubmit={submit} className="flex flex-col gap-5" aria-label={t.auth.signUpTitle}>
        <div>
          <ScreenTitle>{t.auth.signUpTitle}</ScreenTitle>
          <p className="mt-1 text-sm text-muted">{t.auth.signUpIntro}</p>
        </div>
        <Field
          label={t.auth.shopName}
          name="shop_name"
          autoComplete="organization"
          maxLength={100}
          value={shopName}
          onChange={(event) => setShopName(event.target.value)}
          required
        />
        <Field
          label={t.auth.username}
          hint={t.auth.usernameHint}
          name="username"
          autoComplete="username"
          autoCapitalize="none"
          spellCheck={false}
          maxLength={32}
          value={username}
          onChange={(event) => setUsername(event.target.value)}
          required
        />
        <Field
          label={t.auth.password}
          hint={t.auth.passwordHint}
          name="password"
          type={showPassword ? 'text' : 'password'}
          autoComplete="new-password"
          value={password}
          onChange={(event) => setPassword(event.target.value)}
          required
          trailing={
            <button
              type="button"
              aria-label={showPassword ? t.hidePassword : t.showPassword}
              aria-pressed={showPassword}
              onClick={() => setShowPassword((shown) => !shown)}
              className="flex size-11 items-center justify-center rounded-lg text-muted hover:text-ink"
            >
              {showPassword ? <EyeOff aria-hidden className="size-5" /> : <Eye aria-hidden className="size-5" />}
            </button>
          }
        />
        <ErrorBanner error={error} />
        <Button type="submit" disabled={busy || !ready}>
          {busy ? t.auth.creatingAccount : t.auth.createAccount}
        </Button>
      </form>
      <button
        type="button"
        onClick={onBack}
        className="mt-5 flex min-h-11 w-full items-center justify-center rounded-xl text-sm font-semibold text-brand-fg hover:bg-sunken"
      >
        {t.auth.haveAccount}
      </button>
    </AuthLayout>
  )
}
