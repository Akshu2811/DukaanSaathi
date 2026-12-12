import { useState, type FormEvent } from 'react'
import { signIn } from '../../api/client.ts'
import type { SignedInUser } from '../../api/types.ts'
import { Button, Card, ErrorBanner, Field, ScreenTitle } from '../../components/ui.tsx'
import { useI18n } from '../../i18n/useI18n.ts'

/** Username and password for the shop owner's account (created with scripts/manage_users.py). */
export function SignInScreen({ expired, onSignedIn }: { expired: boolean; onSignedIn: (user: SignedInUser) => void }) {
  const { t } = useI18n()
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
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
    <Card>
      <form onSubmit={submit} className="flex flex-col gap-4" aria-label={t.auth.title}>
        <ScreenTitle>{t.auth.title}</ScreenTitle>
        {expired && !error ? <p className="text-stone-600 dark:text-stone-400">{t.auth.sessionEnded}</p> : null}
        <p className="text-sm text-stone-600 dark:text-stone-400">{t.auth.intro}</p>
        <Field
          label={t.auth.username}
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
          name="password"
          type="password"
          autoComplete="current-password"
          value={password}
          onChange={(event) => setPassword(event.target.value)}
          required
        />
        <ErrorBanner error={error} />
        <Button type="submit" disabled={busy || !username.trim() || !password}>
          {busy ? t.auth.signingIn : t.auth.signIn}
        </Button>
      </form>
    </Card>
  )
}
