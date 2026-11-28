import type { LanguagePreference } from '../api/types.ts'
import { useI18n } from '../i18n/useI18n.ts'

interface Props {
  value: LanguagePreference
  onChange: (value: LanguagePreference) => void
}

// Language names are always shown in their own script, so every shopkeeper can find theirs.
const OPTIONS: { value: Exclude<LanguagePreference, 'auto'>; label: string }[] = [
  { value: 'te', label: 'తెలుగు' },
  { value: 'hi', label: 'हिन्दी' },
  { value: 'en', label: 'English' },
]

export function LanguageSelector({ value, onChange }: Props) {
  const { t } = useI18n()
  return (
    <label className="flex items-center gap-2 text-sm">
      <span className="text-stone-600 dark:text-stone-400">{t.language}</span>
      <select
        value={value}
        onChange={(event) => onChange(event.target.value as LanguagePreference)}
        className="min-h-11 rounded-lg border border-stone-300 bg-white px-3 text-base dark:border-stone-700 dark:bg-stone-900"
      >
        <option value="auto">{t.autoDetect}</option>
        {OPTIONS.map((option) => (
          <option key={option.value} value={option.value}>
            {option.label}
          </option>
        ))}
      </select>
    </label>
  )
}
