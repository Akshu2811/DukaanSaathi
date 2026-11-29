import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import type { AssistantConversation, AssistantPendingAction, Transaction } from '../../api/types.ts'
import { apiError, en, mockApi, renderWithI18n } from '../../test/helpers.tsx'
import { ChatScreen } from './ChatScreen.tsx'

const ramesh = { id: 1, code: 'C-0001', full_name: 'Ramesh Kumar', mobile: null }

function conversation(overrides: Partial<AssistantConversation> = {}): AssistantConversation {
  return { id: 7, language: 'en', step: 'idle', state_version: 0, turns: [], pending_action: null, offer: null, ...overrides }
}

const action: AssistantPendingAction = {
  id: 5,
  kind: 'sale',
  status: 'pending',
  preview: {
    customer: ramesh,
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

const tx: Transaction = {
  id: 11,
  kind: 'sale',
  customer: ramesh,
  total_paise: 50_000,
  cash_paise: 20_000,
  upi_paise: 0,
  credit_paise: 30_000,
  repayment_paise: 0,
  repayment_method: null,
  balance_delta_paise: 30_000,
  note: null,
  reason: null,
  reverses_id: null,
  reversed_by_id: null,
  occurred_at: '2026-11-28T06:00:00Z',
  created_at: '2026-11-28T06:00:00Z',
}

const turn = (id: number, role: 'user' | 'assistant', text: string) => ({
  id,
  role,
  text,
  source: 'text',
  created_at: '2026-11-28T06:00:00Z',
})

const withPreview = conversation({
  step: 'awaiting_confirmation',
  turns: [turn(1, 'user', 'Ramesh bought goods for 500, paid 200 cash'), turn(2, 'assistant', 'Please check this sale')],
  pending_action: action,
})

beforeEach(() => {
  window.localStorage.clear()
})

async function typeAndSend(text: string) {
  await userEvent.type(await screen.findByLabelText(en.chatPlaceholder), text)
  await userEvent.click(screen.getByRole('button', { name: en.chatSend }))
}

describe('ChatScreen', () => {
  it('previews a typed sale with evidence and saves only on Confirm', async () => {
    const api = mockApi({
      'POST /assistant/conversations': { status: 201, body: conversation() },
      'POST /assistant/conversations/7/messages': { body: { conversation: withPreview, transaction: null, customer_balance_paise: null, replayed: false } },
      'POST /assistant/actions/5/confirm': {
        body: {
          conversation: conversation({ turns: [...withPreview.turns, turn(3, 'user', '[Confirm]'), turn(4, 'assistant', 'Saved.')] }),
          transaction: tx,
          customer_balance_paise: 30_000,
          replayed: false,
        },
      },
    })
    const onSaved = vi.fn()
    renderWithI18n(<ChatScreen onSaved={onSaved} />)
    await typeAndSend('Ramesh bought goods for 500, paid 200 cash')

    expect(api.to('POST /assistant/conversations/7/messages')[0].body).toEqual({
      text: 'Ramesh bought goods for 500, paid 200 cash',
    })
    const preview = await screen.findByTestId('assistant-preview')
    expect(within(preview).getByText('₹500')).toBeTruthy()
    expect(within(preview).getByText(en.fromWords('bought goods for 500'))).toBeTruthy()
    expect(within(preview).getByText(en.calculated)).toBeTruthy()
    expect(api.to('POST /assistant/actions/5/confirm')).toHaveLength(0) // nothing saved yet

    await userEvent.click(screen.getByRole('button', { name: en.confirm }))
    expect(api.to('POST /assistant/actions/5/confirm')).toHaveLength(1)
    await waitFor(() => expect(screen.queryByTestId('assistant-preview')).toBeNull())
    expect(onSaved).toHaveBeenCalledTimes(1)
  })

  it('sends a selection-only request when a candidate card is tapped', async () => {
    const reddy = { id: 2, code: 'C-0002', full_name: 'Ramesh Reddy', mobile: '9876543210' }
    const withOffer = conversation({
      step: 'identifying',
      turns: [turn(1, 'user', 'Ramesh bought for 500'), turn(2, 'assistant', 'There are 2 customers named Ramesh.')],
      offer: { offer_id: '7-1', type: 'candidate', customers: [ramesh, reddy] },
    })
    const api = mockApi({
      'POST /assistant/conversations': { status: 201, body: conversation() },
      'POST /assistant/conversations/7/messages': (body) =>
        (body as { text?: string }).text
          ? { body: { conversation: withOffer, transaction: null, customer_balance_paise: null, replayed: false } }
          : { body: { conversation: withPreview, transaction: null, customer_balance_paise: null, replayed: false } },
    })
    renderWithI18n(<ChatScreen />)
    await typeAndSend('Ramesh bought for 500')
    await userEvent.click(await screen.findByRole('button', { name: /Ramesh Reddy/ }))

    expect(api.to('POST /assistant/conversations/7/messages')[1].body).toEqual({
      selection: { offer_id: '7-1', type: 'candidate', customer_id: 2 },
    })
  })

  it('verifies a namesake with a selection of type verify_namesake', async () => {
    const second = { id: 3, code: 'C-0003', full_name: 'Ramesh Kumar', mobile: '9876543210' }
    const verifying = conversation({
      step: 'verifying',
      turns: [turn(1, 'assistant', 'More than one customer is named Ramesh Kumar.')],
      offer: { offer_id: '7-4', type: 'verify_namesake', customers: [second] },
    })
    window.localStorage.setItem('dukaansaathi.conversation', '7')
    const api = mockApi({
      'GET /assistant/conversations/7': { body: verifying },
      'POST /assistant/conversations/7/messages': { body: { conversation: withPreview, transaction: null, customer_balance_paise: null, replayed: false } },
    })
    renderWithI18n(<ChatScreen />)
    const card = await screen.findByTestId('assistant-verify')
    expect(card.textContent).toContain('C-0003')
    expect(screen.queryByTestId('assistant-preview')).toBeNull()
    await userEvent.click(screen.getByRole('button', { name: en.verifyConfirm }))
    expect(api.to('POST /assistant/conversations/7/messages')[0].body).toEqual({
      selection: { offer_id: '7-4', type: 'verify_namesake', customer_id: 3 },
    })
    expect(api.to('POST /assistant/conversations')).toHaveLength(0) // the stored conversation was reused
  })

  it('cancels without saving', async () => {
    window.localStorage.setItem('dukaansaathi.conversation', '7')
    const api = mockApi({
      'GET /assistant/conversations/7': { body: withPreview },
      'POST /assistant/actions/5/cancel': {
        body: { conversation: conversation({ turns: [turn(9, 'assistant', 'Cancelled. Nothing was saved.')] }), transaction: null, customer_balance_paise: null, replayed: false },
      },
    })
    renderWithI18n(<ChatScreen />)
    await screen.findByTestId('assistant-preview')
    await userEvent.click(screen.getByRole('button', { name: en.cancel }))
    expect(api.to('POST /assistant/actions/5/cancel')).toHaveLength(1)
    expect(api.to('POST /assistant/actions/5/confirm')).toHaveLength(0)
    expect(await screen.findByText('Cancelled. Nothing was saved.')).toBeTruthy()
  })

  it('shows an expired preview error and reloads the conversation', async () => {
    window.localStorage.setItem('dukaansaathi.conversation', '7')
    let loads = 0
    const api = mockApi({
      'GET /assistant/conversations/7': () => {
        loads += 1
        return { body: loads === 1 ? withPreview : conversation({ turns: [turn(9, 'assistant', 'That preview expired')] }) }
      },
      'POST /assistant/actions/5/confirm': apiError(409, 'ACTION_EXPIRED'),
    })
    const onSaved = vi.fn()
    renderWithI18n(<ChatScreen onSaved={onSaved} />)
    await screen.findByTestId('assistant-preview')
    await userEvent.click(screen.getByRole('button', { name: en.confirm }))

    expect((await screen.findByRole('alert')).textContent).toContain(en.errors.ACTION_EXPIRED)
    await waitFor(() => expect(screen.queryByTestId('assistant-preview')).toBeNull())
    expect(api.to('GET /assistant/conversations/7')).toHaveLength(2)
    expect(onSaved).not.toHaveBeenCalled()
  })

  it('does not report a replayed confirmation as a new save', async () => {
    window.localStorage.setItem('dukaansaathi.conversation', '7')
    mockApi({
      'GET /assistant/conversations/7': { body: withPreview },
      'POST /assistant/actions/5/confirm': { body: { conversation: conversation(), transaction: tx, customer_balance_paise: 30_000, replayed: true } },
    })
    const onSaved = vi.fn()
    renderWithI18n(<ChatScreen onSaved={onSaved} />)
    await screen.findByTestId('assistant-preview')
    await userEvent.click(screen.getByRole('button', { name: en.confirm }))
    await waitFor(() => expect(screen.queryByTestId('assistant-preview')).toBeNull())
    expect(onSaved).not.toHaveBeenCalled()
  })

  it('sends the manual language choice with typed messages and card taps', async () => {
    const withOffer = conversation({
      language: 'te',
      offer: { offer_id: '7-2', type: 'suggestion', customers: [ramesh] },
      turns: [turn(1, 'assistant', 'సురేష్ పేరుతో కస్టమర్ కనిపించలేదు.')],
    })
    const api = mockApi({
      'POST /assistant/conversations': { status: 201, body: conversation() },
      'POST /assistant/conversations/7/messages': (body) =>
        (body as { text?: string }).text
          ? { body: { conversation: withOffer, transaction: null, customer_balance_paise: null, replayed: false } }
          : { body: { conversation: withPreview, transaction: null, customer_balance_paise: null, replayed: false } },
    })
    renderWithI18n(<ChatScreen languageOverride="te" />)
    await typeAndSend('Ramesh took goods worth 500 on credit')
    expect(api.to('POST /assistant/conversations/7/messages')[0].body).toEqual({
      text: 'Ramesh took goods worth 500 on credit',
      language_override: 'te',
    })

    // A suggestion card is labelled as a possible match and only used after an explicit tap.
    expect(await screen.findByText(en.chooseSuggestion)).toBeTruthy()
    expect(screen.queryByTestId('assistant-preview')).toBeNull()
    await userEvent.click(within(screen.getByTestId('assistant-suggestions')).getByRole('button', { name: /Ramesh Kumar/ }))
    expect(api.to('POST /assistant/conversations/7/messages')[1].body).toEqual({
      selection: { offer_id: '7-2', type: 'suggestion', customer_id: 1 },
      language_override: 'te',
    })
  })

  it('reports the conversation language so Auto mode can follow it', async () => {
    window.localStorage.setItem('dukaansaathi.conversation', '7')
    mockApi({ 'GET /assistant/conversations/7': { body: conversation({ language: 'hi' }) } })
    const onLanguage = vi.fn()
    renderWithI18n(<ChatScreen onLanguage={onLanguage} />)
    await waitFor(() => expect(onLanguage).toHaveBeenCalledWith('hi'))
  })

  it('previews a payment and saves it only on Confirm', async () => {
    window.localStorage.setItem('dukaansaathi.conversation', '7')
    const payment: AssistantPendingAction = {
      id: 9,
      kind: 'repayment',
      status: 'pending',
      preview: { customer: ramesh, amount_paise: 20_000, method: 'cash', balance_before_paise: 50_000, balance_after_paise: 30_000 },
      evidence: { repayment: { paise: 20_000, source: 'explicit', text: '200 కట్టాడు' } },
      expires_at: '2026-11-28T06:10:00Z',
    }
    const api = mockApi({
      'GET /assistant/conversations/7': { body: conversation({ language: 'te', step: 'awaiting_confirmation', pending_action: payment }) },
      'POST /assistant/actions/9/confirm': {
        body: { conversation: conversation({ language: 'te' }), transaction: { ...tx, kind: 'repayment' }, customer_balance_paise: 30_000, replayed: false },
      },
    })
    renderWithI18n(<ChatScreen />)
    const card = await screen.findByTestId('assistant-preview')
    expect(screen.getByText(en.checkPayment)).toBeTruthy()
    expect(within(card).getByText(en.receivedInCash)).toBeTruthy()
    expect(within(card).getByText('₹200')).toBeTruthy()
    expect(within(card).getByText(en.fromWords('200 కట్టాడు'))).toBeTruthy()
    expect(within(card).getByText('₹300')).toBeTruthy() // balance after, from the server
    expect(api.to('POST /assistant/actions/9/confirm')).toHaveLength(0)
    await userEvent.click(screen.getByRole('button', { name: en.confirm }))
    expect(api.to('POST /assistant/actions/9/confirm')).toHaveLength(1)
  })

  it('starts a new conversation on request', async () => {
    window.localStorage.setItem('dukaansaathi.conversation', '7')
    const api = mockApi({
      'GET /assistant/conversations/7': { body: withPreview },
      'POST /assistant/conversations': { status: 201, body: conversation({ id: 8 }) },
    })
    renderWithI18n(<ChatScreen />)
    await screen.findByTestId('assistant-preview')
    await userEvent.click(screen.getByRole('button', { name: en.chatNew }))
    await waitFor(() => expect(screen.queryByTestId('assistant-preview')).toBeNull())
    expect(api.to('POST /assistant/conversations')).toHaveLength(1)
    expect(window.localStorage.getItem('dukaansaathi.conversation')).toBe('8')
  })
})
