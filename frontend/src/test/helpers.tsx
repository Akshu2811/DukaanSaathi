import { render } from '@testing-library/react'
import type { ReactElement } from 'react'
import { vi } from 'vitest'
import type { Customer, IdentifyResponse, LanguageCode } from '../api/types.ts'
import { I18nContext, makeI18n } from '../i18n/useI18n.ts'
import { UI_STRINGS } from '../i18n/strings.ts'

export const en = UI_STRINGS.en

export function renderWithI18n(ui: ReactElement, language: LanguageCode = 'en') {
  return render(<I18nContext.Provider value={makeI18n(language)}>{ui}</I18nContext.Provider>)
}

type Reply = { status?: number; body: unknown }
type Route = Reply | ((body: unknown) => Reply)

export interface RecordedCall {
  method: string
  path: string
  body: unknown
}

/**
 * Replaces fetch with a router keyed by "METHOD /path" (without /api or the query string).
 * Every request is recorded, so tests can assert exactly what was sent, and what wasn't.
 */
export function mockApi(routes: Record<string, Route>) {
  const calls: RecordedCall[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = new URL(String(input), 'http://localhost')
      const method = (init?.method ?? 'GET').toUpperCase()
      const path = url.pathname.replace(/^\/api/, '')
      const body: unknown = init?.body ? JSON.parse(String(init.body)) : undefined
      calls.push({ method, path, body })
      const route = routes[`${method} ${path}`]
      const reply: Reply = !route
        ? { status: 500, body: { error: { code: 'UNKNOWN', message: `No mock for ${method} ${path}` } } }
        : typeof route === 'function'
          ? route(body)
          : route
      return new Response(JSON.stringify(reply.body), {
        status: reply.status ?? 200,
        headers: { 'Content-Type': 'application/json' },
      })
    }),
  )
  return {
    calls,
    to: (key: string) => calls.filter((c) => `${c.method} ${c.path}` === key),
  }
}

/** A POST /customers/identify reply with every field present. */
export function identifyReply(overrides: Partial<IdentifyResponse>): Reply {
  return {
    body: {
      status: 'not_found',
      customer: null,
      matched_via: null,
      candidates: [],
      requires_explicit_selection: false,
      not_found_at: null,
      suggestions: [],
      ...overrides,
    },
  }
}

export function apiError(status: number, code: string, details: Record<string, unknown> = {}): Reply {
  return { status, body: { error: { code, message: code, details } } }
}

export function makeCustomer(overrides: Partial<Customer> = {}): Customer {
  const first = overrides.first_name ?? 'Ramesh'
  const last = overrides.last_name ?? 'Kumar'
  const id = overrides.id ?? 1
  return {
    id,
    code: `C-${String(id).padStart(4, '0')}`,
    first_name: first,
    last_name: last,
    full_name: `${first} ${last}`,
    mobile: null,
    is_active: true,
    created_at: '2026-11-28T06:00:00Z',
    aliases: [],
    name_needs_review: false,
    ...overrides,
  }
}
