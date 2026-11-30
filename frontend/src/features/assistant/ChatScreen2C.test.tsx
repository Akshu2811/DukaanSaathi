import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import type {
  AssistantConversation,
  AssistantHistoryItem,
  AssistantReply,
  AssistantResult,
} from '../../api/types.ts'
import { apiError, en, mockApi, renderWithI18n } from '../../test/helpers.tsx'
import { ChatScreen } from './ChatScreen.tsx'

const ravi = { id: 1, code: 'C-0001', full_name: 'Ravi Teja', mobile: '9876543210' }
const kumar = { id: 2, code: 'C-0002', full_name: 'Ravi Kumar', mobile: null }

function conversation(overrides: Partial<AssistantConversation> = {}): AssistantConversation {
  return {
    id: 7,
    language: 'en',
    step: 'idle',
    state_version: 0,
    turns: [],
    pending_action: null,
    offer: null,
    proposal: null,
    ...overrides,
  }
}

const turn = (id: number, role: 'user' | 'assistant', text: string) => ({
  id,
  role,
  text,
  source: 'text',
  created_at: '2026-11-28T06:00:00Z',
})

function reply(convo: AssistantConversation, result: AssistantResult | null = null): { body: AssistantReply } {
  return { body: { conversation: convo, transaction: null, customer_balance_paise: null, replayed: false, result } }
}

const answered = conversation({ turns: [turn(1, 'user', 'question'), turn(2, 'assistant', 'answer')] })

const item = (overrides: Partial<AssistantHistoryItem>): AssistantHistoryItem => ({
  id: 1,
  kind: 'sale',
  occurred_at: '2026-11-28T06:00:00Z',
  business_date: '2026-11-28',
  total_paise: 50_000,
  cash_paise: 10_000,
  credit_paise: 40_000,
  repayment_paise: 0,
  balance_delta_paise: 40_000,
  balance_after_paise: 40_000,
  reverses_id: null,
  reversed_by_id: null,
  ...overrides,
})

beforeEach(() => {
  window.localStorage.clear()
})

async function typeAndSend(text: string) {
  await userEvent.type(await screen.findByLabelText(en.chatPlaceholder), text)
  await userEvent.click(screen.getByRole('button', { name: en.chatSend }))
}

/** Every request except opening the conversation and sending chat messages. */
function otherWrites(api: ReturnType<typeof mockApi>) {
  return api.calls.filter(
    (c) => c.method !== 'GET' && c.path !== '/assistant/conversations' && c.path !== '/assistant/conversations/7/messages',
  )
}

describe('ChatScreen read-only answers (2C)', () => {
  it('shows a balance exactly as the backend computed it', async () => {
    const api = mockApi({
      'POST /assistant/conversations': { status: 201, body: conversation() },
      'POST /assistant/conversations/7/messages': reply(answered, {
        type: 'balance',
        customer: ravi,
        balance_paise: 30_050,
      }),
    })
    renderWithI18n(<ChatScreen />)
    await typeAndSend('How much does Ravi owe me?')
    const card = await screen.findByTestId('assistant-result')
    expect(within(card).getByText(en.owes('₹300.50'))).toBeTruthy()
    expect(within(card).getByText('Ravi Teja · C-0001 · 9876543210')).toBeTruthy()
    expect(otherWrites(api)).toEqual([]) // a question never confirms or saves anything
  })

  it('shows a zero balance', async () => {
    mockApi({
      'POST /assistant/conversations': { status: 201, body: conversation() },
      'POST /assistant/conversations/7/messages': reply(answered, { type: 'balance', customer: kumar, balance_paise: 0 }),
    })
    renderWithI18n(<ChatScreen />)
    await typeAndSend('How much does Ravi Kumar owe me?')
    expect(await screen.findByText(en.noBalance)).toBeTruthy()
  })

  it('lists the history rows from the backend', async () => {
    mockApi({
      'POST /assistant/conversations': { status: 201, body: conversation() },
      'POST /assistant/conversations/7/messages': reply(answered, {
        type: 'history',
        customer: ravi,
        balance_paise: 30_000,
        total_count: 14,
        transactions: [
          item({ id: 3, kind: 'repayment', repayment_paise: 10_000, balance_delta_paise: -10_000, balance_after_paise: 30_000 }),
          item({ id: 1, reversed_by_id: 9 }),
        ],
      }),
    })
    renderWithI18n(<ChatScreen />)
    await typeAndSend("Show Ravi's history")
    const rows = within(await screen.findByTestId('assistant-history')).getAllByRole('listitem')
    expect(rows).toHaveLength(2)
    expect(within(rows[0]).getByText('₹100')).toBeTruthy()
    expect(within(rows[0]).getByText('₹300')).toBeTruthy()
    expect(within(rows[1]).getByText(en.reversed)).toBeTruthy()
    expect(screen.getByText(en.historyLatest(2, 14))).toBeTruthy()
  })

  it('shows an empty history', async () => {
    mockApi({
      'POST /assistant/conversations': { status: 201, body: conversation() },
      'POST /assistant/conversations/7/messages': reply(answered, {
        type: 'history',
        customer: ravi,
        balance_paise: 0,
        total_count: 0,
        transactions: [],
      }),
    })
    renderWithI18n(<ChatScreen />)
    await typeAndSend("Show Ravi's history")
    const card = await screen.findByTestId('assistant-result')
    expect(within(card).getByText(en.noTransactions)).toBeTruthy()
    expect(screen.queryByTestId('assistant-history')).toBeNull()
  })

  it("shows today's summary with cash collected, not cash in hand", async () => {
    mockApi({
      'POST /assistant/conversations': { status: 201, body: conversation() },
      'POST /assistant/conversations/7/messages': reply(answered, {
        type: 'summary',
        date: '2026-11-28',
        sales_paise: 62_000,
        cash_sales_paise: 22_000,
        upi_sales_paise: 0,
        credit_given_paise: 40_000,
        repayments_paise: 10_000,
        cash_repayments_paise: 4_000,
        upi_repayments_paise: 6_000,
        cash_collected_paise: 26_000,
        upi_collected_paise: 6_000,
        total_collected_paise: 32_000,
        sale_count: 2,
        repayment_count: 1,
        reversal_count: 0,
        current_outstanding_paise: 30_000,
        customers_with_outstanding: 1,
      }),
    })
    renderWithI18n(<ChatScreen />)
    await typeAndSend('How much did I sell today?')
    const card = await screen.findByTestId('assistant-result')
    expect(within(card).getByText(en.summaryTitle('28/11/2026'))).toBeTruthy()
    expect(within(card).getByText('₹620')).toBeTruthy()
    expect(within(card).getByText(en.totalCashCollected)).toBeTruthy()
    expect(within(card).getByText('₹260')).toBeTruthy() // cash only
    expect(within(card).getByText(en.upiCollected)).toBeTruthy()
    expect(within(card).getByText('₹60')).toBeTruthy()
    expect(within(card).getByText('₹320')).toBeTruthy() // cash + UPI
  })

  it('clears the previous answer on the next reply', async () => {
    let first = true
    mockApi({
      'POST /assistant/conversations': { status: 201, body: conversation() },
      'POST /assistant/conversations/7/messages': () => {
        const r = first ? reply(answered, { type: 'balance', customer: ravi, balance_paise: 100 }) : reply(answered)
        first = false
        return r
      },
    })
    renderWithI18n(<ChatScreen />)
    await typeAndSend('How much does Ravi owe me?')
    await screen.findByTestId('assistant-result')
    await typeAndSend('hello')
    await waitFor(() => expect(screen.queryByTestId('assistant-result')).toBeNull())
  })

  it('shows a working state while the backend answers, then the error if it fails', async () => {
    let release: (r: Response) => void = () => {}
    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const path = new URL(String(input), 'http://localhost').pathname
        if (path === '/api/assistant/conversations' && init?.method === 'POST') {
          return new Response(JSON.stringify(conversation()), { status: 201, headers: { 'Content-Type': 'application/json' } })
        }
        return new Promise<Response>((resolve) => {
          release = resolve
        })
      }),
    )
    renderWithI18n(<ChatScreen />)
    await typeAndSend('How much does Ravi owe me?')
    expect(await screen.findByText(en.chatThinking)).toBeTruthy()
    expect(screen.getByRole('button', { name: en.chatSend }).hasAttribute('disabled')).toBe(true)
    release(
      new Response(JSON.stringify({ error: { code: 'NETWORK_ERROR', message: 'x' } }), {
        status: 503,
        headers: { 'Content-Type': 'application/json' },
      }),
    )
    expect(await screen.findByText(en.errors.NETWORK_ERROR)).toBeTruthy()
    expect(screen.queryByText(en.chatThinking)).toBeNull()
    expect(screen.queryByTestId('assistant-result')).toBeNull()
  })
})

describe('ChatScreen spellings (2C)', () => {
  const aliasProposal = conversation({
    step: 'confirming_alias',
    turns: [turn(1, 'user', 'we call him Ravi anna'), turn(2, 'assistant', 'Should I remember "Ravi"?')],
    offer: { offer_id: '7-4', type: 'remember_alias', customers: [ravi] },
    proposal: {
      kind: 'alias',
      customer: ravi,
      aliases: [{ name_part: 'first', alias: 'Raviteja' }],
      shared_with: [kumar],
    },
  })

  it('asks before remembering, and Yes sends the offered customer', async () => {
    const api = mockApi({
      'POST /assistant/conversations': { status: 201, body: conversation() },
      'POST /assistant/conversations/7/messages': (body) =>
        (body as { text?: string }).text ? reply(aliasProposal) : reply(answered),
    })
    renderWithI18n(<ChatScreen />)
    await typeAndSend('we call him Raviteja')
    const card = await screen.findByTestId('assistant-proposal')
    expect(within(card).getByText(en.rememberText('Raviteja', 'Ravi Teja (C-0001)'))).toBeTruthy()
    expect(within(card).getByText(en.sharedName('Ravi Kumar (C-0002)'))).toBeTruthy()
    expect(screen.queryByTestId('assistant-candidates')).toBeNull() // not shown as customer cards
    expect(api.to('POST /assistant/conversations/7/messages')).toHaveLength(1) // nothing saved yet

    await userEvent.click(within(card).getByRole('button', { name: en.rememberYes }))
    expect(api.to('POST /assistant/conversations/7/messages')[1].body).toEqual({
      selection: { offer_id: '7-4', type: 'remember_alias', customer_id: 1 },
    })
    await waitFor(() => expect(screen.queryByTestId('assistant-proposal')).toBeNull())
    expect(otherWrites(api)).toEqual([])
  })

  it('No declines without a customer id', async () => {
    const api = mockApi({
      'POST /assistant/conversations': { status: 201, body: aliasProposal },
      'POST /assistant/conversations/7/messages': reply(answered),
    })
    renderWithI18n(<ChatScreen />)
    const card = await screen.findByTestId('assistant-proposal')
    await userEvent.click(within(card).getByRole('button', { name: en.no }))
    expect(api.to('POST /assistant/conversations/7/messages')[0].body).toEqual({
      selection: { offer_id: '7-4', type: 'decline' },
    })
  })

  it('a stale card shows the error and reloads the conversation', async () => {
    const api = mockApi({
      'POST /assistant/conversations': { status: 201, body: aliasProposal },
      'POST /assistant/conversations/7/messages': apiError(409, 'SELECTION_STALE'),
      'GET /assistant/conversations/7': { body: answered },
    })
    renderWithI18n(<ChatScreen />)
    const card = await screen.findByTestId('assistant-proposal')
    await userEvent.click(within(card).getByRole('button', { name: en.rememberYes }))
    expect(await screen.findByText(en.errors.SELECTION_STALE)).toBeTruthy()
    await waitFor(() => expect(screen.queryByTestId('assistant-proposal')).toBeNull())
    expect(api.to('GET /assistant/conversations/7')).toHaveLength(1)
  })

  it('still shows suggestion cards for a spelling the backend could not match', async () => {
    mockApi({
      'POST /assistant/conversations': {
        status: 201,
        body: conversation({ step: 'identifying', offer: { offer_id: '7-2', type: 'suggestion', customers: [ravi] } }),
      },
    })
    renderWithI18n(<ChatScreen />)
    const cards = await screen.findByTestId('assistant-suggestions')
    expect(within(cards).getByText('Ravi Teja')).toBeTruthy()
    expect(screen.queryByTestId('assistant-proposal')).toBeNull()
  })
})

describe('ChatScreen new customers (2C)', () => {
  const registration = (overrides: Partial<Extract<AssistantConversation['proposal'], { kind: 'registration' }>> = {}) =>
    conversation({
      step: 'confirming_registration',
      offer: { offer_id: '7-3', type: 'confirm_registration', customers: [] },
      proposal: {
        kind: 'registration',
        awaiting: null,
        first_name: 'Suresh',
        last_name: 'Reddi',
        mobile: null,
        native_first_name: 'సురేష్',
        native_last_name: 'రెడ్డి',
        same_name: [],
        ...overrides,
      },
    })

  it('shows the proposal and registers only on Yes', async () => {
    const api = mockApi({
      'POST /assistant/conversations': { status: 201, body: registration() },
      'POST /assistant/conversations/7/messages': reply(answered),
    })
    renderWithI18n(<ChatScreen />)
    const card = await screen.findByTestId('assistant-proposal')
    expect(within(card).getByText('Suresh')).toBeTruthy()
    expect(within(card).getByText('Reddi')).toBeTruthy()
    expect(within(card).getByText(en.noMobile)).toBeTruthy()
    expect(within(card).getByText(en.fromSpelling('సురేష్ రెడ్డి'))).toBeTruthy()
    expect(api.calls.filter((c) => c.method === 'POST' && c.path === '/customers')).toEqual([])

    await userEvent.click(within(card).getByRole('button', { name: en.registerYes }))
    expect(api.to('POST /assistant/conversations/7/messages')[0].body).toEqual({
      selection: { offer_id: '7-3', type: 'confirm_registration' },
    })
    expect(api.calls.filter((c) => c.path === '/customers')).toEqual([]) // the chat registers, not the screen
  })

  it('lists existing customers with the same name', async () => {
    mockApi({ 'POST /assistant/conversations': { status: 201, body: registration({ same_name: [ravi] }) } })
    renderWithI18n(<ChatScreen />)
    const card = await screen.findByTestId('assistant-proposal')
    expect(within(card).getByText(en.sameNameExists)).toBeTruthy()
    expect(within(card).getByText('Ravi Teja · C-0001 · 9876543210')).toBeTruthy()
  })

  it('updates the card from the server after a surname answer, and registers only on Yes', async () => {
    const asking = {
      ...registration({ first_name: 'Demo', last_name: null, native_first_name: null, native_last_name: null, awaiting: 'surname' }),
      step: 'registering',
      offer: null,
      turns: [turn(1, 'user', 'Add a new customer named Demo Customer'), turn(2, 'assistant', "What is Demo's surname?")],
    }
    const proposed = registration({ first_name: 'Demo', last_name: 'Customer', native_first_name: null, native_last_name: null })
    const api = mockApi({
      'POST /assistant/conversations': { status: 201, body: asking },
      'POST /assistant/conversations/7/messages': reply(proposed),
    })
    renderWithI18n(<ChatScreen />)
    let card = await screen.findByTestId('assistant-proposal')
    expect(within(card).getByText(en.awaitingDetails)).toBeTruthy()
    expect(within(card).queryByText('Customer')).toBeNull()

    await userEvent.type(screen.getByLabelText(en.chatPlaceholder), 'Customer')
    await userEvent.click(screen.getByRole('button', { name: en.chatSend }))
    expect(api.to('POST /assistant/conversations/7/messages')[0].body).toEqual({ text: 'Customer' })
    card = await screen.findByTestId('assistant-proposal')
    await within(card).findByText('Customer') // the server's updated proposal, not a local guess
    expect(within(card).getByText('Demo')).toBeTruthy()
    expect(within(card).getByText(en.noMobile)).toBeTruthy()
    expect(api.calls.filter((c) => c.path === '/customers')).toEqual([]) // nothing registered yet
    expect(within(card).getByRole('button', { name: en.registerYes })).toBeTruthy()
  })

  it('has no Yes button while details are still being asked', async () => {
    mockApi({
      'POST /assistant/conversations': {
        status: 201,
        body: { ...registration({ awaiting: 'mobile' }), step: 'registering', offer: null },
      },
    })
    renderWithI18n(<ChatScreen />)
    const card = await screen.findByTestId('assistant-proposal')
    expect(within(card).getByText(en.awaitingDetails)).toBeTruthy()
    expect(within(card).queryByRole('button')).toBeNull()
  })
})
