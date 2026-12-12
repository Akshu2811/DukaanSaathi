import type { LanguagePreference } from '../api/types.ts'

// Language names are always shown in their own script, so every shopkeeper can find theirs.
export const LANGUAGE_OPTIONS: { value: Exclude<LanguagePreference, 'auto'>; label: string }[] = [
  { value: 'te', label: 'తెలుగు' },
  { value: 'hi', label: 'हिन्दी' },
  { value: 'en', label: 'English' },
  { value: 'kn', label: 'ಕನ್ನಡ' },
]
