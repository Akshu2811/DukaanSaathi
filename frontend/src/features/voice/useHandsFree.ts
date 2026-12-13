import { useEffect, useState } from 'react'

export const HANDS_FREE_KEY = 'dukaansaathi.handsFree'

function readStored(): boolean {
  try {
    return window.localStorage.getItem(HANDS_FREE_KEY) === 'on'
  } catch {
    return false
  }
}

/**
 * The shopkeeper's "Hands-free" choice. OFF by default; only its switch changes it. While it is
 * on, what the shopkeeper says is sent without a tap, every reply (a preview included) is read
 * aloud, and the microphone opens again when the assistant has asked something. Nothing is
 * saved differently: a sale, payment, purchase or expense still needs an explicit "yes".
 * Stored per browser profile on this device, like the spoken-replies choice.
 */
export function useHandsFree() {
  const [enabled, setEnabled] = useState<boolean>(readStored)

  useEffect(() => {
    try {
      window.localStorage.setItem(HANDS_FREE_KEY, enabled ? 'on' : 'off')
    } catch {
      // Storage can be blocked (private mode): the choice still works for this page view.
    }
  }, [enabled])

  return [enabled, setEnabled] as const
}
