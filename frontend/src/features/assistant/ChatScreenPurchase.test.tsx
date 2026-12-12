import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import type { AssistantConversation, AssistantPendingPurchase, AssistantReply, Purchase } from '../../api/types.ts'
import { en, mockApi, renderWithI18n } from '../../test/helpers.tsx'
import { ChatScreen } from './ChatScreen.tsx'

const conversation = (overrides: Partial<AssistantConversation> = {}): AssistantConversation => ({
  id: 7,
  language: 'en',
  step: 'idle',
  state_version: 0,
  turns: [],
  pending_action: null,
  offer: null,
  proposal: null,
  ...overrides,
})
const turn = (id: number, role: 'user' | 'assistant', text: string) => ({
  id,
  role,
  text,
  source: 'text',
  created_at: '2026-12-10T06:00:00Z',
})
const product = { id: 3, code: 'P-0003', name: 'Rice', unit: 'kg' }

const pendingPurchase = (method: 'cash' | 'upi' | null = 'cash'): AssistantPendingPurchase => ({
  id: 1, // the same number as a sale action could have: purchase ids are a separate space
  status: 'pending',
  expires_at: '2026-12-10T06:10:00Z',
  preview: {
    supplier_name: 'Sharma Traders',
    purchased_on: '2026-12-10',
    total_paise: 40_000,
    paid_paise: method ? 20_000 : 0,
    paid_method: method,
    payment_status: method ? 'partial' : 'unpaid',
    outstanding_paise: method ? 20_000 : 40_000,
    lines: [
      { product, quantity_milli: 10_000, line_total_paise: 40_000, track_stock: true, stock_before_milli: 10_000, stock_after_milli: 20_000 },
    ],
  },
})

const waiting = (method: 'cash' | 'upi' | null = 'cash') =>
  conversation({
    step: 'awaiting_confirmation',
    turns: [turn(1, 'user', 'I bought 10 kg rice'), turn(2, 'assistant', 'Please check this purchase:')],
    pending_purchase: pendingPurchase(method),
  })

const reply = (c: AssistantConversation, extra: Partial<AssistantReply> = {}): { body: AssistantReply } => ({
  body: { conversation: c, transaction: null, customer_balance_paise: null, replayed: false, result: null, ...extra },
})

const saved: Purchase = {
  id: 9,
  kind: 'purchase',
  supplier_name: 'Sharma Traders',
  purchased_on: '2026-12-10',
  total_paise: 40_000,
  paid_paise: 20_000,
  paid_method: 'cash',
  payment_status: 'partial',
  outstanding_paise: 20_000,
  note: null,
  reverses_id: null,
  reversed_by_id: null,
  reason: null,
  created_at: '2026-12-10T06:01:00Z',
  lines: [],
}

beforeEach(() => window.localStorage.clear())

async function say(text: string) {
  await userEvent.type(await screen.findByLabelText(en.chatPlaceholder), text)
  await userEvent.click(screen.getByRole('button', { name: en.chatSend }))
}

describe('ChatScreen purchases (Round 3 Module 2)', () => {
  it('shows the purchase preview the server built and saves nothing before Confirm', async () => {
    const api = mockApi({
      'POST /assistant/conversations': { status: 201, body: conversation() },
      'POST /assistant/conversations/7/messages': reply(waiting('upi')),
    })
    renderWithI18n(<ChatScreen />)
    await say('I bought 10 kg rice')
    const card = await screen.findByTestId('assistant-purchase-preview')
    expect(screen.getByText(en.checkPurchase)).toBeTruthy()
    expect(within(card).getByText('Sharma Traders')).toBeTruthy()
    expect(within(card).getByText(/Rice 10 kg/)).toBeTruthy()
    expect(within(card).getByText(`${en.stockAfter}: 20 kg`)).toBeTruthy()
    expect(screen.getByText(en.upiNotVerified)).toBeTruthy()
    expect(screen.queryByTestId('assistant-preview')).toBeNull() // no sale card
    expect(api.calls.some((c) => c.path.includes('/confirm'))).toBe(false)
  })

  it('confirms through the purchase endpoint, never the sale one, and reports a save once', async () => {
    const onSaved = vi.fn()
    const api = mockApi({
      'POST /assistant/conversations': { status: 201, body: conversation() },
      'POST /assistant/conversations/7/messages': reply(waiting()),
      'POST /assistant/purchase-actions/1/confirm': reply(conversation({ turns: [turn(3, 'assistant', 'Saved')] }), {
        purchase_result: { purchase: saved, replayed: false },
      }),
    })
    renderWithI18n(<ChatScreen onSaved={onSaved} />)
    await say('I bought 10 kg rice')
    await userEvent.click(await screen.findByRole('button', { name: en.confirm }))
    expect(await screen.findByText('Saved')).toBeTruthy()
    const confirms = api.calls.filter((c) => c.path.endsWith('/confirm'))
    expect(confirms.map((c) => c.path)).toEqual(['/assistant/purchase-actions/1/confirm'])
    expect(onSaved).toHaveBeenCalledTimes(1)
    expect(screen.queryByTestId('assistant-purchase-preview')).toBeNull()
  })

  it('does not report a replayed purchase as a new save', async () => {
    const onSaved = vi.fn()
    mockApi({
      'POST /assistant/conversations': { status: 201, body: conversation() },
      'POST /assistant/conversations/7/messages': reply(waiting()),
      'POST /assistant/purchase-actions/1/confirm': reply(conversation(), { purchase_result: { purchase: saved, replayed: true } }),
    })
    renderWithI18n(<ChatScreen onSaved={onSaved} />)
    await say('I bought 10 kg rice')
    await userEvent.click(await screen.findByRole('button', { name: en.confirm }))
    await screen.findByText(en.chatEmpty)
    expect(onSaved).not.toHaveBeenCalled()
  })

  it('cancels through the purchase endpoint', async () => {
    const api = mockApi({
      'POST /assistant/conversations': { status: 201, body: conversation() },
      'POST /assistant/conversations/7/messages': reply(waiting(null)),
      'POST /assistant/purchase-actions/1/cancel': reply(conversation({ turns: [turn(3, 'assistant', 'Cancelled')] })),
    })
    renderWithI18n(<ChatScreen />)
    await say('I bought 10 kg rice')
    await userEvent.click(await screen.findByRole('button', { name: en.cancel }))
    expect(await screen.findByText('Cancelled')).toBeTruthy()
    expect(api.calls.filter((c) => c.path.endsWith('/cancel')).map((c) => c.path)).toEqual([
      '/assistant/purchase-actions/1/cancel',
    ])
  })
})
