import { Globe } from 'lucide-react'
import type { LanguagePreference } from '../api/types.ts'
import { LANGUAGE_OPTIONS } from '../i18n/languages.ts'
import { useI18n } from '../i18n/useI18n.ts'

interface Props {
  value: LanguagePreference
  onChange: (value: LanguagePreference) => void
}

export function LanguageSelector({ value, onChange }: Props) {
  const { t } = useI18n()
  return (
    <label className="relative flex items-center text-sm">
      <span className="sr-only">{t.language}</span>
      <Globe aria-hidden className="pointer-events-none absolute left-2.5 size-4 text-muted sm:left-3" />
      <select
        value={value}
        onChange={(event) => onChange(event.target.value as LanguagePreference)}
        className="min-h-11 w-36 rounded-xl border border-line bg-surface pr-1 pl-8 text-sm font-medium text-ink sm:w-auto sm:pr-2 sm:pl-9"
      >
        <option value="auto">{t.autoDetect}</option>
        {LANGUAGE_OPTIONS.map((option) => (
          <option key={option.value} value={option.value}>
            {option.label}
          </option>
        ))}
      </select>
    </label>
  )
}
