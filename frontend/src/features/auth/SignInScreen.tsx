import { Eye, EyeOff, LockKeyhole, UserRound } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { signIn } from '../../api/client.ts'
import type { SignedInUser } from '../../api/types.ts'
import { Button, ErrorBanner, Field } from '../../components/ui.tsx'
import { useI18n } from '../../i18n/useI18n.ts'
import { AuthLayout } from './AuthLayout.tsx'

/** Username and password for the shop owner's account (created with scripts/manage_users.py). */
export function SignInScreen({
  expired,
  onSignedIn,
  onCreateAccount,
}: {
  expired: boolean
  onSignedIn: (user: SignedInUser) => void
  /** Opens sign-up. Given only when the server offers it. */
  onCreateAccount?: () => void
}) {
  const { t } = useI18n()
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<unknown>(null)

  async function submit(event: FormEvent) {
    event.preventDefault()
    if (busy || !username.trim() || !password) return
    setBusy(true)
    setError(null)
    try {
      const user = await signIn(username, password)
      setPassword('')
      onSignedIn(user)
    } catch (caught) {
      setPassword('') // never keep a rejected password in the form
      setError(caught)
      setBusy(false)
    }
  }

  return (
    <AuthLayout>
      <form onSubmit={submit} className="flex flex-col gap-5" aria-label={t.auth.title}>
        <div>
          <h2 className="text-3xl font-bold tracking-tight">{t.auth.welcome}</h2>
          <p className="mt-1.5 text-muted">{t.auth.title}</p>
        </div>
        {expired && !error ? (
          <p className="rounded-xl border border-warning/50 bg-warning-soft p-3 text-sm text-warning">
            {t.auth.sessionEnded}
          </p>
        ) : null}
        <Field
          label={t.auth.username}
          leading={<UserRound className="size-5" />}
          placeholder={t.auth.usernamePlaceholder}
          name="username"
          autoComplete="username"
          autoCapitalize="none"
          spellCheck={false}
          value={username}
          onChange={(event) => setUsername(event.target.value)}
          required
        />
        <Field
          label={t.auth.password}
          leading={<LockKeyhole className="size-5" />}
          placeholder={t.auth.passwordPlaceholder}
          name="password"
          type={showPassword ? 'text' : 'password'}
          autoComplete="current-password"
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
        <Button type="submit" disabled={busy || !username.trim() || !password}>
          {busy ? t.auth.signingIn : t.auth.signIn}
        </Button>
      </form>
      {onCreateAccount ? (
        <button
          type="button"
          onClick={onCreateAccount}
          className="mt-5 flex min-h-11 w-full items-center justify-center rounded-xl text-sm font-semibold text-brand-fg hover:bg-sunken"
        >
          {t.auth.noAccount}
        </button>
      ) : null}
    </AuthLayout>
  )
}
