/** The chat's conversation id on this device (so a page reload keeps the conversation). */

const STORAGE_KEY = 'dukaansaathi.conversation'

export function storedConversationId(): number | null {
  try {
    const value = Number(window.localStorage.getItem(STORAGE_KEY))
    return Number.isInteger(value) && value > 0 ? value : null
  } catch {
    return null
  }
}

export function storeConversationId(id: number): void {
  try {
    window.localStorage.setItem(STORAGE_KEY, String(id))
  } catch {
    // Storage can be blocked; the conversation still works for this page view.
  }
}

/** Forgotten on sign-out, so the next person on this device starts a fresh conversation. */
export function forgetConversationId(): void {
  try {
    window.localStorage.removeItem(STORAGE_KEY)
  } catch {
    // Nothing stored.
  }
}
