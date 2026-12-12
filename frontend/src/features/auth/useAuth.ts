import { useCallback, useEffect, useState } from 'react'
import { ApiError, getMe, onSignedOut, signOut as apiSignOut } from '../../api/client.ts'
import type { SignedInUser } from '../../api/types.ts'
import { forgetConversationId } from '../../lib/conversationStorage.ts'

/**
 * Who is signed in (Round 3, Module 4). The backend decides: this only asks GET /auth/me and
 * listens for any 401. Hiding screens here is not the security; every endpoint checks the
 * session on the server.
 */
export type AuthState =
  | { state: 'checking' }
  | { state: 'error'; error: unknown }
  | { state: 'signed-out'; expired: boolean }
  | { state: 'signed-in'; user: SignedInUser }

export function useAuth() {
  const [auth, setAuth] = useState<AuthState>({ state: 'checking' })
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    getMe(controller.signal)
      .then((user) => setAuth({ state: 'signed-in', user }))
      .catch((error: unknown) => {
        if (controller.signal.aborted) return
        if (error instanceof ApiError && error.status === 401) setAuth({ state: 'signed-out', expired: false })
        else setAuth({ state: 'error', error })
      })
    return () => controller.abort()
  }, [attempt])

  // A business request answered 401: the session ended (expired, revoked or signed out elsewhere).
  useEffect(
    () =>
      onSignedOut(() =>
        setAuth((current) => (current.state === 'signed-in' ? { state: 'signed-out', expired: true } : current)),
      ),
    [],
  )

  const signedIn = useCallback((user: SignedInUser) => setAuth({ state: 'signed-in', user }), [])

  const signOut = useCallback(async () => {
    try {
      await apiSignOut()
    } catch {
      // Signed out locally either way; the server session expires on its own.
    }
    forgetConversationId()
    setAuth({ state: 'signed-out', expired: false })
  }, [])

  const retry = useCallback(() => {
    setAuth({ state: 'checking' })
    setAttempt((n) => n + 1)
  }, [])

  return { auth, signedIn, signOut, retry }
}
