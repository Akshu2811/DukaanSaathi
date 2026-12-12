import { createContext, useContext } from 'react'
import { ApiError } from '../api/client.ts'
import type { LanguageCode } from '../api/types.ts'
import { LOCALES, UI_STRINGS, type UiStrings } from './strings.ts'

export interface I18n {
  language: LanguageCode
  locale: string
  t: UiStrings
}

export function makeI18n(language: LanguageCode): I18n {
  return { language, locale: LOCALES[language], t: UI_STRINGS[language] }
}

export const I18nContext = createContext<I18n>(makeI18n('en'))

export function useI18n(): I18n {
  return useContext(I18nContext)
}

/** Backend codes that mean "unexpected", not something the shopkeeper did: the general message. */
const UNEXPECTED_CODES = new Set([
  'INTERNAL_ERROR',
  'ROUTE_NOT_FOUND',
  'METHOD_NOT_ALLOWED',
  'BAD_REQUEST',
  'HTTP_ERROR',
])

/** Localized message for an error from the API (or anything else that was thrown). */
export function errorMessage(t: UiStrings, error: unknown): string {
  if (error instanceof ApiError && !UNEXPECTED_CODES.has(error.code)) {
    return t.errors[error.code] ?? error.message
  }
  return t.errors.UNKNOWN
}
