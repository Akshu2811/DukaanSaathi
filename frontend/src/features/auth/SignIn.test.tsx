import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it } from 'vitest'
import App from '../../App.tsx'
import { UI_STRINGS } from '../../i18n/strings.ts'
import { mockApi } from '../../test/helpers.tsx'

const en = UI_STRINGS.en
const health = {
  status: 'ok', app: 'DukaanSaathi', version: '0.1.0',
  database: { ok: true, revision: 'x', head_revision: 'x', migrations_current: true, error: null },
}
const capabilities = { languages: [], default_language: 'en', typed_input: true, providers: [] }
const summary = {
  date: '2026-11-28', timezone: 'Asia/Kolkata', total_sales_paise: 0, cash_sales_paise: 0, credit_given_paise: 0,
  sale_count: 0, repayments_paise: 0, repayment_count: 0, reversal_count: 0, reversed_sales_paise: 0,
  reversed_cash_sales_paise: 0, reversed_credit_paise: 0, reversed_repayments_paise: 0, net_sales_paise: 0,
  net_cash_sales_paise: 0, net_credit_given_paise: 0, net_repayments_paise: 0, cash_collected_paise: 0,
  outstanding_end_of_day_paise: 0, current_outstanding_paise: 0, customers_with_outstanding: 0,
}
const me = { user_id: 3, username: 'ramesh', shop_id: 1, shop_name: 'Lakshmi Stores' }
const conversation = { id: 7, language: 'en', step: 'idle', state_version: 0, turns: [], pending_action: null, offer: null }
const unauthorized = { status: 401, body: { error: { code: 'NOT_AUTHENTICATED', message: 'Please sign in.', details: {} } } }

/** The backend, with a session flag the routes read and change. */
function backend(signedIn: boolean, login: (body: unknown) => { status?: number; body: unknown } = () => ({ body: me })) {
  const session = { signedIn }
  const api = mockApi({
    'GET /health': { body: health },
    'GET /capabilities': { body: capabilities },
    'GET /auth/me': () => (session.signedIn ? { body: me } : unauthorized),
    'POST /auth/login': (body) => {
      const reply = login(body)
      if ((reply.status ?? 200) === 200) session.signedIn = true
      return reply
    },
    'POST /auth/logout': () => {
      session.signedIn = false
      return { status: 204, body: null }
    },
    'GET /reports/daily': () => (session.signedIn ? { body: summary } : unauthorized),
    'GET /reports/outstanding': () => (session.signedIn ? { body: [] } : unauthorized),
    'POST /assistant/conversations': () => (session.signedIn ? { status: 201, body: conversation } : unauthorized),
    'GET /assistant/conversations/7': () => (session.signedIn ? { body: conversation } : unauthorized),
    'GET /ledger/transactions': () => (session.signedIn ? { body: [] } : unauthorized),
  })
  return { api, session }
}

const businessCalls = (api: ReturnType<typeof mockApi>) =>
  api.calls.filter((c) => !['/health', '/capabilities', '/auth/me', '/auth/login', '/auth/logout'].includes(c.path))

beforeEach(() => {
  window.localStorage.clear()
  window.location.hash = '#/'
})

describe('Sign-in (Round 3, Module 4)', () => {
  it('shows only the sign-in screen and sends no business request while signed out', async () => {
    const { api } = backend(false)
    render(<App />)
    expect(await screen.findByRole('form', { name: en.auth.title })).toBeTruthy()
    expect(screen.queryByRole('navigation')).toBeNull()
    expect(screen.queryByRole('link', { name: en.navAssistant })).toBeNull()
    expect(businessCalls(api)).toEqual([])
    expect(screen.getByRole('button', { name: en.auth.signIn })).toHaveProperty('disabled', true)
  })

  it('signs in with what was typed, then opens the shop', async () => {
    const { api } = backend(false)
    render(<App />)
    await userEvent.type(await screen.findByLabelText(en.auth.username), 'ramesh')
    await userEvent.type(screen.getByLabelText(en.auth.password), 'chai-and-biscuits')
    await userEvent.click(screen.getByRole('button', { name: en.auth.signIn }))
    expect(await screen.findByRole('link', { name: en.navAssistant })).toBeTruthy()
    expect(api.to('POST /auth/login').map((c) => c.body)).toEqual([{ username: 'ramesh', password: 'chai-and-biscuits' }])
    expect(screen.getByText('Lakshmi Stores · ramesh')).toBeTruthy()
    // The password is never stored by the page.
    expect(JSON.stringify(window.localStorage)).not.toContain('chai-and-biscuits')
  })

  it('a wrong password shows the error, clears the password and stays signed out', async () => {
    backend(false, () => ({ status: 401, body: { error: { code: 'LOGIN_FAILED', message: 'x', details: {} } } }))
    render(<App />)
    await userEvent.type(await screen.findByLabelText(en.auth.username), 'ramesh')
    await userEvent.type(screen.getByLabelText(en.auth.password), 'wrong-password')
    await userEvent.click(screen.getByRole('button', { name: en.auth.signIn }))
    expect((await screen.findByRole('alert')).textContent).toBe(en.errors.LOGIN_FAILED)
    expect((screen.getByLabelText(en.auth.password) as HTMLInputElement).value).toBe('')
    expect(screen.queryByRole('link', { name: en.navAssistant })).toBeNull()
  })

  it('a locked account says so', async () => {
    backend(false, () => ({ status: 429, body: { error: { code: 'LOGIN_LOCKED', message: 'x', details: {} } } }))
    render(<App />)
    await userEvent.type(await screen.findByLabelText(en.auth.username), 'ramesh')
    await userEvent.type(screen.getByLabelText(en.auth.password), 'whatever-it-is')
    await userEvent.click(screen.getByRole('button', { name: en.auth.signIn }))
    expect((await screen.findByRole('alert')).textContent).toBe(en.errors.LOGIN_LOCKED)
  })

  it('a busy server says so and leaves the user signed out', async () => {
    backend(false, () => ({ status: 503, body: { error: { code: 'LOGIN_BUSY', message: 'x', details: {} } } }))
    render(<App />)
    await userEvent.type(await screen.findByLabelText(en.auth.username), 'ramesh')
    await userEvent.type(screen.getByLabelText(en.auth.password), 'chai-and-biscuits')
    await userEvent.click(screen.getByRole('button', { name: en.auth.signIn }))
    expect((await screen.findByRole('alert')).textContent).toBe(en.errors.LOGIN_BUSY)
    expect(screen.queryByRole('link', { name: en.navAssistant })).toBeNull()
  })

  it('a 401 from any request returns to sign-in and says the session ended', async () => {
    const { session } = backend(true)
    render(<App />)
    expect(await screen.findByRole('link', { name: en.navAssistant })).toBeTruthy()
    session.signedIn = false // the session expired on the server
    window.location.hash = '#/history'
    expect(await screen.findByText(en.auth.sessionEnded)).toBeTruthy()
    expect(screen.queryByRole('navigation')).toBeNull()
  })

  it('sign out ends the session on the server and forgets the conversation on this device', async () => {
    const { api } = backend(true)
    window.location.hash = '#/assistant' // the conversation starts when the assistant is opened
    render(<App />)
    await screen.findByRole('button', { name: en.chatSend })
    await waitFor(() => expect(window.localStorage.getItem('dukaansaathi.conversation')).toBe('7'))
    await userEvent.click(screen.getByRole('button', { name: en.auth.signOut }))
    expect(await screen.findByRole('form', { name: en.auth.title })).toBeTruthy()
    expect(api.to('POST /auth/logout')).toHaveLength(1)
    expect(window.localStorage.getItem('dukaansaathi.conversation')).toBeNull()
    expect(screen.queryByText(en.auth.sessionEnded)).toBeNull() // signed out on purpose, not expired
  })

  it('when the server cannot be reached it offers to try again', async () => {
    mockApi({
      'GET /health': { body: health },
      'GET /capabilities': { body: capabilities },
      'GET /auth/me': { status: 503, body: { error: { code: 'UNKNOWN', message: 'down', details: {} } } },
    })
    render(<App />)
    expect((await screen.findByRole('alert')).textContent).toContain(en.errors.UNKNOWN)
    expect(screen.getByRole('button', { name: en.auth.retry })).toBeTruthy()
  })
})
