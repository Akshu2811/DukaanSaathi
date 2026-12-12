import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it } from 'vitest'
import App from './App.tsx'
import { UI_STRINGS } from './i18n/strings.ts'
import { mockApi } from './test/helpers.tsx'

const capabilities = { languages: [], default_language: 'en', typed_input: true, providers: [] }
const health = {
  status: 'ok',
  app: 'DukaanSaathi',
  version: '0.1.0',
  database: { ok: true, revision: 'x', head_revision: 'x', migrations_current: true, error: null },
}
const summary = {
  date: '2026-11-28', timezone: 'Asia/Kolkata', total_sales_paise: 0, cash_sales_paise: 0, credit_given_paise: 0,
  sale_count: 0, repayments_paise: 0, repayment_count: 0, reversal_count: 0, reversed_sales_paise: 0,
  reversed_cash_sales_paise: 0, reversed_credit_paise: 0, reversed_repayments_paise: 0, net_sales_paise: 0,
  net_cash_sales_paise: 0, net_credit_given_paise: 0, net_repayments_paise: 0, cash_collected_paise: 0,
  outstanding_end_of_day_paise: 0, current_outstanding_paise: 0, customers_with_outstanding: 0,
}
const empty = (language: string) => ({
  id: 7, language, step: 'idle', state_version: 0, turns: [], pending_action: null, offer: null,
})

function routes(conversationLanguage: string) {
  return mockApi({
    'GET /health': { body: health },
    'GET /capabilities': { body: capabilities },
    'GET /auth/me': { body: { user_id: 1, username: 'ramesh', shop_id: 1, shop_name: 'My Shop' } },
    'GET /reports/daily': { body: summary },
    'GET /reports/outstanding': { body: [] },
    'POST /assistant/conversations': { status: 201, body: empty(conversationLanguage) },
    'POST /assistant/conversations/7/messages': {
      body: { conversation: empty(conversationLanguage), transaction: null, customer_balance_paise: null, replayed: false },
    },
  })
}

beforeEach(() => {
  window.localStorage.clear()
  window.location.hash = '#/assistant' // the chat has its own screen since the Round 3 redesign
})

describe('App language selection', () => {
  it('in Auto mode the UI follows the language detected in the conversation', async () => {
    routes('te')
    render(<App />)
    // The conversation is Telugu, so the chat's Send button shows in Telugu.
    expect(await screen.findByRole('button', { name: UI_STRINGS.te.chatSend })).toBeTruthy()
  })

  it('a manual choice is sent to the assistant and used for the UI', async () => {
    const api = routes('en')
    render(<App />)
    await screen.findByRole('button', { name: UI_STRINGS.en.chatSend })
    await userEvent.selectOptions(screen.getByRole('combobox'), 'hi')
    const input = await screen.findByLabelText(UI_STRINGS.hi.chatPlaceholder)
    await userEvent.type(input, 'Ramesh took goods worth 500 on credit')
    await userEvent.click(screen.getByRole('button', { name: UI_STRINGS.hi.chatSend }))
    await waitFor(() => expect(api.to('POST /assistant/conversations/7/messages')).toHaveLength(1))
    expect(api.to('POST /assistant/conversations/7/messages')[0].body).toEqual({
      text: 'Ramesh took goods worth 500 on credit',
      language_override: 'hi',
    })
  })

  it('Auto mode sends no override', async () => {
    const api = routes('en')
    render(<App />)
    const input = await screen.findByLabelText(UI_STRINGS.en.chatPlaceholder)
    await userEvent.type(input, 'रमेश ने 500 का सामान लिया')
    await userEvent.click(screen.getByRole('button', { name: UI_STRINGS.en.chatSend }))
    await waitFor(() => expect(api.to('POST /assistant/conversations/7/messages')).toHaveLength(1))
    expect(api.to('POST /assistant/conversations/7/messages')[0].body).toEqual({ text: 'रमेश ने 500 का सामान लिया' })
  })
})
