import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it } from 'vitest'
import App from './App.tsx'
import type { AssistantConversation, AssistantPendingAction } from './api/types.ts'
import { AppNav } from './components/AppNav.tsx'
import { Decor, Storefront } from './components/Decor.tsx'
import { ChatScreen } from './features/assistant/ChatScreen.tsx'
import { SignInScreen } from './features/auth/SignInScreen.tsx'
import { DashboardScreen } from './features/dashboard/DashboardScreen.tsx'
import { UI_STRINGS } from './i18n/strings.ts'
import { en, mockApi, renderWithI18n } from './test/helpers.tsx'

// Round 3 redesign: the navigation, the example commands, the password switch, and a preview
// that is still waiting after leaving the assistant and coming back.

const health = {
  status: 'ok',
  app: 'DukaanSaathi',
  version: '0.1.0',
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

function conversation(overrides: Partial<AssistantConversation> = {}): AssistantConversation {
  return { id: 7, language: 'en', step: 'idle', state_version: 0, turns: [], pending_action: null, offer: null, ...overrides }
}

const pendingSale: AssistantPendingAction = {
  id: 5,
  kind: 'sale',
  status: 'pending',
  preview: {
    customer: { id: 1, code: 'C-0001', full_name: 'Ramesh Kumar', mobile: null },
    total_paise: 50_000,
    cash_paise: 20_000,
    credit_paise: 30_000,
    balance_before_paise: 0,
    balance_after_paise: 30_000,
  },
  evidence: {
    total: { paise: 50_000, source: 'explicit', text: 'bought goods for 500' },
    cash: { paise: 20_000, source: 'explicit', text: 'paid 200 cash' },
    credit: { paise: 30_000, source: 'derived', text: 'total − cash' },
  },
  expires_at: '2026-11-28T06:10:00Z',
}

beforeEach(() => {
  window.localStorage.clear()
  window.location.hash = '#/'
})

describe('Navigation', () => {
  const hrefs = () => screen.getAllByRole('link').map((link) => link.getAttribute('href'))

  it('links only to screens that exist, each once', () => {
    renderWithI18n(<AppNav currentPath="/" />)
    expect(screen.getByRole('navigation', { name: en.mainNav })).toBeTruthy()
    const targets = hrefs().filter((target) => target !== '#/') // the brand also links home
    expect(targets.toSorted()).toEqual(
      ['#/assistant', '#/customers', '#/expenses', '#/history', '#/more', '#/products', '#/purchases', '#/repayment', '#/sale'].toSorted(),
    )
  })

  it('marks only the current screen', () => {
    const { unmount } = renderWithI18n(<AppNav currentPath="/customers/12" />)
    expect(screen.getByRole('link', { name: en.navCustomers }).getAttribute('aria-current')).toBe('page')
    expect(screen.getByRole('link', { name: en.navHome }).getAttribute('aria-current')).toBeNull()
    unmount()
    renderWithI18n(<AppNav currentPath="/more" />)
    expect(screen.getByRole('link', { name: en.navMore }).getAttribute('aria-current')).toBe('page')
    expect(screen.getByRole('link', { name: en.navHistory }).getAttribute('aria-current')).toBeNull()
  })

  it('home shows the dashboard with a way into the assistant, and one language box and shop name', async () => {
    mockApi({
      'GET /health': { body: health },
      'GET /capabilities': { body: capabilities },
      'GET /auth/me': { body: me },
      'GET /reports/daily': { body: summary },
      'GET /reports/outstanding': { body: [] },
    })
    render(<App />)
    expect(await screen.findByTestId('daily-summary')).toBeTruthy()
    expect(screen.getByRole('link', { name: new RegExp(en.askTitle) }).getAttribute('href')).toBe('#/assistant')
    expect(screen.queryByRole('button', { name: en.chatSend })).toBeNull() // the chat is on its own screen
    expect(screen.getAllByRole('combobox')).toHaveLength(1)
    expect(screen.getAllByText('Lakshmi Stores · ramesh')).toHaveLength(1)
  })

  it('the More page lists the remaining screens', async () => {
    mockApi({
      'GET /health': { body: health },
      'GET /capabilities': { body: capabilities },
      'GET /auth/me': { body: me },
    })
    window.location.hash = '#/more'
    render(<App />)
    await screen.findByRole('heading', { name: en.moreTitle }) // after the sign-in check
    const page = screen.getByRole('main')
    const targets = within(page)
      .getAllByRole('link')
      .map((link) => link.getAttribute('href'))
    expect(targets).toEqual(['#/repayment', '#/products', '#/purchases', '#/expenses', '#/history', '#/customers/new'])
  })
})

describe('Assistant example commands', () => {
  it('an example fills the message box and sends nothing until Send is tapped', async () => {
    const api = mockApi({
      'POST /assistant/conversations': { status: 201, body: conversation() },
      'POST /assistant/conversations/7/messages': {
        body: { conversation: conversation(), transaction: null, customer_balance_paise: null, replayed: false },
      },
    })
    renderWithI18n(<ChatScreen />)
    const example = en.examples[0]
    await userEvent.click(await screen.findByRole('button', { name: example }))
    expect((screen.getByLabelText(en.chatPlaceholder) as HTMLInputElement).value).toBe(example)
    expect(api.to('POST /assistant/conversations/7/messages')).toHaveLength(0)

    await userEvent.click(screen.getByRole('button', { name: en.chatSend }))
    await waitFor(() => expect(api.to('POST /assistant/conversations/7/messages')).toHaveLength(1))
    expect(api.to('POST /assistant/conversations/7/messages')[0].body).toEqual({ text: example })
  })
})

describe('Sign-in password switch', () => {
  it('shows and hides what was typed without changing or sending it', async () => {
    const api = mockApi({})
    renderWithI18n(<SignInScreen expired={false} onSignedIn={() => {}} />)
    const password = screen.getByLabelText(en.auth.password) as HTMLInputElement
    await userEvent.type(password, 'chai-and-biscuits')
    expect(password.type).toBe('password')

    await userEvent.click(screen.getByRole('button', { name: en.showPassword }))
    expect(password.type).toBe('text')
    expect(password.value).toBe('chai-and-biscuits')

    await userEvent.click(screen.getByRole('button', { name: en.hidePassword }))
    expect(password.type).toBe('password')
    expect(api.calls).toHaveLength(0) // the switch is not a submit button
  })
})

describe('A preview waiting in the assistant', () => {
  it('is still waiting, and still unsaved, after going to another screen and back', async () => {
    window.localStorage.setItem('dukaansaathi.conversation', '7')
    const api = mockApi({
      'GET /health': { body: health },
      'GET /capabilities': { body: capabilities },
      'GET /auth/me': { body: me },
      'GET /reports/daily': { body: summary },
      'GET /reports/outstanding': { body: [] },
      'GET /assistant/conversations/7': { body: conversation({ step: 'confirming', pending_action: pendingSale }) },
    })
    window.location.hash = '#/assistant'
    render(<App />)
    expect(await screen.findByTestId('assistant-preview')).toBeTruthy()
    expect(screen.getByText(en.awaitingConfirm)).toBeTruthy()

    window.location.hash = '#/'
    expect(await screen.findByTestId('daily-summary')).toBeTruthy()
    expect(screen.queryByTestId('assistant-preview')).toBeNull()

    window.location.hash = '#/assistant'
    const preview = await screen.findByTestId('assistant-preview')
    expect(within(preview).getByText('₹500')).toBeTruthy()
    expect(screen.getByRole('button', { name: en.confirm })).toBeTruthy()
    expect(screen.getByRole('button', { name: en.cancel })).toBeTruthy()
    // Nothing was confirmed, cancelled or re-created by the navigation.
    expect(api.calls.filter((call) => call.method !== 'GET')).toHaveLength(0)
  })
})

describe('Language preference', () => {
  const conversationRoutes = {
    'GET /health': { body: health },
    'GET /capabilities': { body: capabilities },
    'GET /auth/me': { body: me },
    'POST /assistant/conversations': { status: 201, body: conversation() },
    'POST /assistant/conversations/7/messages': {
      body: { conversation: conversation(), transaction: null, customer_balance_paise: null, replayed: false },
    },
  }

  it('Kannada changes the screens only: it is never sent to the assistant as a language', async () => {
    window.localStorage.setItem('dukaansaathi.language', 'kn')
    const api = mockApi(conversationRoutes)
    window.location.hash = '#/assistant'
    render(<App />)
    const kn = UI_STRINGS.kn
    await userEvent.type(await screen.findByLabelText(kn.chatPlaceholder), 'Ramesh paid 200 cash')
    await userEvent.click(screen.getByRole('button', { name: kn.chatSend }))
    await waitFor(() => expect(api.to('POST /assistant/conversations/7/messages')).toHaveLength(1))
    // No language_override: the backend supports Telugu, Hindi and English, and detects the message's own.
    expect(api.to('POST /assistant/conversations/7/messages')[0].body).toEqual({ text: 'Ramesh paid 200 cash' })
  })

  it('the More page changes the same one language choice as the header box', async () => {
    mockApi(conversationRoutes)
    window.location.hash = '#/more'
    render(<App />)
    const choices = await screen.findByRole('radiogroup', { name: en.interfaceLanguage })
    expect(within(choices).getAllByRole('radio').map((radio) => radio.textContent)).toEqual([
      en.autoDetect,
      'తెలుగు',
      'हिन्दी',
      'English',
      'ಕನ್ನಡ',
    ])
    await userEvent.click(within(choices).getByRole('radio', { name: 'हिन्दी' }))
    expect(await screen.findByRole('heading', { name: UI_STRINGS.hi.moreTitle })).toBeTruthy()
    expect(screen.getAllByRole('combobox')).toHaveLength(1)
    expect((screen.getByRole('combobox') as HTMLSelectElement).value).toBe('hi')
    expect(window.localStorage.getItem('dukaansaathi.language')).toBe('hi')
  })
})

describe('Sign-up', () => {
  const unauthorized = { status: 401, body: { error: { code: 'NOT_AUTHENTICATED', message: 'Please sign in.', details: {} } } }
  const newOwner = { user_id: 9, username: 'lakshmi', shop_id: 4, shop_name: 'Lakshmi Stores' }

  function server(signupEnabled: boolean, register: () => { status?: number; body: unknown }) {
    const session = { signedIn: false }
    return mockApi({
      'GET /health': { body: health },
      'GET /capabilities': { body: { ...capabilities, signup_enabled: signupEnabled } },
      'GET /auth/me': () => (session.signedIn ? { body: newOwner } : unauthorized),
      'POST /auth/register': () => {
        const reply = register()
        if ((reply.status ?? 200) < 300) session.signedIn = true
        return reply
      },
      'GET /reports/daily': { body: summary },
      'GET /reports/outstanding': { body: [] },
    })
  }

  async function fillIn() {
    await userEvent.type(screen.getByLabelText(en.auth.shopName), 'Lakshmi Stores')
    await userEvent.type(screen.getByLabelText(en.auth.username), 'lakshmi')
    await userEvent.type(screen.getByLabelText(en.auth.password), 'chai-and-biscuits')
  }

  it('is not offered when the server has sign-up turned off', async () => {
    const api = server(false, () => ({ status: 201, body: newOwner }))
    render(<App />)
    await screen.findByRole('form', { name: en.auth.title })
    await waitFor(() => expect(api.to('GET /capabilities')).toHaveLength(1))
    expect(screen.queryByRole('button', { name: en.auth.noAccount })).toBeNull()
  })

  it('sends exactly what was typed, once, and opens the new shop', async () => {
    const api = server(true, () => ({ status: 201, body: newOwner }))
    render(<App />)
    await userEvent.click(await screen.findByRole('button', { name: en.auth.noAccount }))
    await screen.findByRole('form', { name: en.auth.signUpTitle })
    expect(screen.getByRole('button', { name: en.auth.createAccount })).toHaveProperty('disabled', true)
    expect(api.to('POST /auth/register')).toHaveLength(0) // nothing is sent before the button

    await fillIn()
    await userEvent.click(screen.getByRole('button', { name: en.auth.createAccount }))
    expect(await screen.findByRole('link', { name: en.navAssistant })).toBeTruthy()
    expect(screen.getByText('Lakshmi Stores · lakshmi')).toBeTruthy()
    expect(api.to('POST /auth/register')).toHaveLength(1)
    expect(api.to('POST /auth/register')[0].body).toEqual({
      shop_name: 'Lakshmi Stores',
      username: 'lakshmi',
      password: 'chai-and-biscuits',
    })
  })

  it("shows the server's refusal, keeps the form, and can go back to sign-in", async () => {
    server(true, () => ({ status: 409, body: { error: { code: 'USERNAME_TAKEN', message: 'x', details: {} } } }))
    render(<App />)
    await userEvent.click(await screen.findByRole('button', { name: en.auth.noAccount }))
    await fillIn()
    await userEvent.click(screen.getByRole('button', { name: en.auth.createAccount }))
    expect((await screen.findByRole('alert')).textContent).toBe(en.errors.USERNAME_TAKEN)
    expect((screen.getByLabelText(en.auth.shopName) as HTMLInputElement).value).toBe('Lakshmi Stores')
    expect(screen.queryByRole('navigation')).toBeNull() // not signed in

    await userEvent.click(screen.getByRole('button', { name: en.auth.haveAccount }))
    expect(await screen.findByRole('form', { name: en.auth.title })).toBeTruthy()
  })
})

describe('Decorative artwork', () => {
  it('is hidden from screen readers and carries the class that refuses clicks', () => {
    const { container } = renderWithI18n(
      <div>
        <Decor kind="rings" />
        <Decor kind="dots" />
        <Storefront />
      </div>,
    )
    const art = [...container.querySelectorAll('[data-decor]')]
    expect(art.map((node) => node.getAttribute('data-decor'))).toEqual(['rings', 'dots', 'storefront'])
    for (const node of art) {
      expect(node.getAttribute('aria-hidden')).toBe('true')
      expect(node.getAttribute('class')).toMatch(/\bdeco\b|pointer-events-none/)
    }
    expect(screen.queryByRole('img')).toBeNull() // the storefront has no accessible name to announce
  })

  it('sign-in shows the brand lines and the storefront without adding anything to the form', () => {
    mockApi({})
    const { container } = renderWithI18n(<SignInScreen expired={false} onSignedIn={() => {}} />)
    expect(screen.getAllByText(en.brandLine3).length).toBeGreaterThan(0)
    expect(container.querySelector('[data-decor="storefront"]')).toBeTruthy()
    const form = screen.getByRole('form', { name: en.auth.title })
    expect(within(form).getAllByRole('textbox')).toHaveLength(1) // username; the password box is not a textbox
    expect(form.querySelector('[data-decor]')).toBeNull()
  })

  it('the dashboard keeps the artwork out of the figures', async () => {
    mockApi({ 'GET /reports/daily': { body: summary }, 'GET /reports/outstanding': { body: [] } })
    renderWithI18n(<DashboardScreen />)
    const report = await screen.findByTestId('daily-summary')
    for (const node of report.querySelectorAll('[data-decor]')) {
      expect(node.textContent).toBe('')
      expect(node.getAttribute('aria-hidden')).toBe('true')
    }
    expect(within(report).getByText(en.totalSales)).toBeTruthy()
  })
})
