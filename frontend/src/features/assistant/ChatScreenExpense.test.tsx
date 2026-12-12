import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import type { AssistantConversation, AssistantPendingExpense, AssistantReply, Expense } from '../../api/types.ts'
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

const pendingExpense = (method: 'cash' | 'upi' = 'cash'): AssistantPendingExpense => ({
  id: 1, // the same number as a sale or purchase action could have: a separate id space
  status: 'pending',
  expires_at: '2026-12-10T06:10:00Z',
  preview: { category: 'rent', amount_paise: 800_000, paid_method: method, spent_on: '2026-12-10', note: null },
})

const waiting = (method: 'cash' | 'upi' = 'cash') =>
  conversation({
    step: 'awaiting_confirmation',
    turns: [turn(1, 'user', 'rent expense 8000'), turn(2, 'assistant', 'Please check this expense:')],
    pending_expense: pendingExpense(method),
  })

const reply = (c: AssistantConversation, extra: Partial<AssistantReply> = {}): { body: AssistantReply } => ({
  body: { conversation: c, transaction: null, customer_balance_paise: null, replayed: false, result: null, ...extra },
})

const saved: Expense = {
  id: 9,
  kind: 'expense',
  category: 'rent',
  amount_paise: 800_000,
  paid_method: 'cash',
  spent_on: '2026-12-10',
  note: null,
  reverses_id: null,
  reversed_by_id: null,
  reason: null,
  created_at: '2026-12-10T06:01:00Z',
}

beforeEach(() => window.localStorage.clear())

async function say(text: string) {
  await userEvent.type(await screen.findByLabelText(en.chatPlaceholder), text)
  await userEvent.click(screen.getByRole('button', { name: en.chatSend }))
}

describe('ChatScreen expenses (Round 3 Module 3)', () => {
  it('shows the expense preview the server built and saves nothing before Confirm', async () => {
    const api = mockApi({
      'POST /assistant/conversations': { status: 201, body: conversation() },
      'POST /assistant/conversations/7/messages': reply(waiting('upi')),
    })
    renderWithI18n(<ChatScreen />)
    await say('rent expense 8000 upi')
    const card = await screen.findByTestId('assistant-expense-preview')
    expect(screen.getByText(en.checkExpense)).toBeTruthy()
    expect(within(card).getByText(en.expenseCategory_rent)).toBeTruthy()
    expect(within(card).getByText('₹8,000')).toBeTruthy()
    expect(screen.getByText(en.upiNotVerified)).toBeTruthy()
    expect(screen.queryByTestId('assistant-preview')).toBeNull() // no sale card
    expect(screen.queryByTestId('assistant-purchase-preview')).toBeNull()
    expect(api.calls.some((c) => c.path.includes('/confirm'))).toBe(false)
  })

  it('confirms through the expense endpoint only and reports a save once', async () => {
    const onSaved = vi.fn()
    const api = mockApi({
      'POST /assistant/conversations': { status: 201, body: conversation() },
      'POST /assistant/conversations/7/messages': reply(waiting()),
      'POST /assistant/expense-actions/1/confirm': reply(conversation({ turns: [turn(3, 'assistant', 'Saved')] }), {
        expense_result: { expense: saved, replayed: false },
      }),
    })
    renderWithI18n(<ChatScreen onSaved={onSaved} />)
    await say('rent expense 8000 cash')
    await userEvent.click(await screen.findByRole('button', { name: en.confirm }))
    expect(await screen.findByText('Saved')).toBeTruthy()
    expect(api.calls.filter((c) => c.path.endsWith('/confirm')).map((c) => c.path)).toEqual([
      '/assistant/expense-actions/1/confirm',
    ])
    expect(onSaved).toHaveBeenCalledTimes(1)
    expect(screen.queryByTestId('assistant-expense-preview')).toBeNull()
  })

  it('does not report a replayed expense as a new save', async () => {
    const onSaved = vi.fn()
    mockApi({
      'POST /assistant/conversations': { status: 201, body: conversation() },
      'POST /assistant/conversations/7/messages': reply(waiting()),
      'POST /assistant/expense-actions/1/confirm': reply(conversation(), { expense_result: { expense: saved, replayed: true } }),
    })
    renderWithI18n(<ChatScreen onSaved={onSaved} />)
    await say('rent expense 8000 cash')
    await userEvent.click(await screen.findByRole('button', { name: en.confirm }))
    await screen.findByText(en.chatEmpty)
    expect(onSaved).not.toHaveBeenCalled()
  })

  it('cancels through the expense endpoint', async () => {
    const api = mockApi({
      'POST /assistant/conversations': { status: 201, body: conversation() },
      'POST /assistant/conversations/7/messages': reply(waiting()),
      'POST /assistant/expense-actions/1/cancel': reply(conversation({ turns: [turn(3, 'assistant', 'Cancelled')] })),
    })
    renderWithI18n(<ChatScreen />)
    await say('rent expense 8000 cash')
    await userEvent.click(await screen.findByRole('button', { name: en.cancel }))
    expect(await screen.findByText('Cancelled')).toBeTruthy()
    expect(api.calls.filter((c) => c.path.endsWith('/cancel')).map((c) => c.path)).toEqual([
      '/assistant/expense-actions/1/cancel',
    ])
  })
})
