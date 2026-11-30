import { useEffect, useState } from 'react'

export const SPOKEN_REPLIES_KEY = 'dukaansaathi.spokenReplies'

/** OFF unless this browser stored an explicit "on". Anything else (absent, invalid,
 * storage blocked) is OFF. */
function readStored(): boolean {
  try {
    return window.localStorage.getItem(SPOKEN_REPLIES_KEY) === 'on'
  } catch {
    return false
  }
}

/**
 * The shopkeeper's "Spoken replies" choice. OFF by default; only the switch changes it
 * (never the microphone, never a successful reply). Stored per browser profile on this
 * device, like the language choice: not per shop and not synced anywhere. Only "on" / "off"
 * is stored.
 */
export function useSpokenReplies() {
  const [enabled, setEnabled] = useState<boolean>(readStored)

  useEffect(() => {
    try {
      window.localStorage.setItem(SPOKEN_REPLIES_KEY, enabled ? 'on' : 'off')
    } catch {
      // Storage can be blocked (private mode): the choice still works for this page view.
    }
  }, [enabled])

  return [enabled, setEnabled] as const
}
