import { createContext, useContext } from 'react'
import { ApiError } from '../api/client.ts'
import type { UiLanguage } from '../api/types.ts'
import { LOCALES, UI_STRINGS, type UiStrings } from './strings.ts'

export interface I18n {
  language: UiLanguage
  locale: string
  t: UiStrings
}

export function makeI18n(language: UiLanguage): I18n {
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

/**
 * Unexpected codes that still say what kind of problem it is, so the shopkeeper knows it is not
 * their input: the server does not offer this action (an older server), or failed while doing it.
 */
const SERVER_PROBLEMS: Record<string, string> = {
  ROUTE_NOT_FOUND: 'SERVER_OUTDATED',
  METHOD_NOT_ALLOWED: 'SERVER_OUTDATED',
  INTERNAL_ERROR: 'SERVER_ERROR',
}

/** Localized message for an error from the API (or anything else that was thrown). */
export function errorMessage(t: UiStrings, error: unknown): string {
  if (error instanceof ApiError && !UNEXPECTED_CODES.has(error.code)) {
    return t.errors[error.code] ?? error.message
  }
  const problem = error instanceof ApiError ? SERVER_PROBLEMS[error.code] : undefined
  if (problem && t.errors[problem]) return t.errors[problem]
  return t.errors.UNKNOWN
}
