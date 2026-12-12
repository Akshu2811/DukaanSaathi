import { useEffect, useState } from 'react'
import type { LanguagePreference } from '../api/types.ts'

const STORAGE_KEY = 'dukaansaathi.language'
const VALID: LanguagePreference[] = ['auto', 'te', 'hi', 'en', 'kn']

function readStored(): LanguagePreference {
  try {
    const value = window.localStorage.getItem(STORAGE_KEY)
    return VALID.includes(value as LanguagePreference) ? (value as LanguagePreference) : 'auto'
  } catch {
    return 'auto'
  }
}

/** The shopkeeper's language choice. It is a per-device convenience, so localStorage is enough. */
export function useLanguagePreference() {
  const [preference, setPreference] = useState<LanguagePreference>(readStored)

  useEffect(() => {
    try {
      window.localStorage.setItem(STORAGE_KEY, preference)
    } catch {
      // Storage can be blocked (private mode). The choice still works for this session.
    }
  }, [preference])

  return [preference, setPreference] as const
}
