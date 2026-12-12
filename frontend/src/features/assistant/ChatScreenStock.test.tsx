import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it } from 'vitest'
import type { AssistantConversation, AssistantReply, AssistantResult, AssistantStockItem } from '../../api/types.ts'
import { formatQuantity } from '../../lib/quantity.ts'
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
const answered = conversation({ turns: [turn(1, 'user', 'question'), turn(2, 'assistant', 'answer')] })
const reply = (result: AssistantResult): { body: AssistantReply } => ({
  body: { conversation: answered, transaction: null, customer_balance_paise: null, replayed: false, result },
})
const product = (overrides: Partial<AssistantStockItem>): AssistantStockItem => ({
  id: 1,
  code: 'P-0001',
  name: 'Maggi',
  unit: 'packet',
  track_stock: true,
  stock_milli: 4000,
  stock_status: 'low',
  low_stock_threshold_milli: 5000,
  ...overrides,
})

beforeEach(() => window.localStorage.clear())

async function ask(text: string) {
  await userEvent.type(await screen.findByLabelText(en.chatPlaceholder), text)
  await userEvent.click(screen.getByRole('button', { name: en.chatSend }))
  return screen.findByTestId('assistant-result')
}

function setup(result: AssistantResult) {
  return mockApi({
    'POST /assistant/conversations': { status: 201, body: conversation() },
    'POST /assistant/conversations/7/messages': reply(result),
  })
}

describe('formatQuantity', () => {
  it('formats integer thousandths without float maths', () => {
    expect(formatQuantity(4000)).toBe('4')
    expect(formatQuantity(25_500)).toBe('25.5')
    expect(formatQuantity(1)).toBe('0.001')
    expect(formatQuantity(-1250)).toBe('−1.25')
  })
})

describe('ChatScreen stock answers (Round 3 Module 1)', () => {
  it('shows one product exactly as the backend sent it', async () => {
    const api = setup({
      type: 'stock',
      query: 'Maggi',
      total_count: 1,
      products: [product({})],
      suggestions: [],
    })
    renderWithI18n(<ChatScreen />)
    const card = await ask('How many Maggi packets are left?')
    expect(within(card).getByText(en.stockTitle)).toBeTruthy()
    expect(within(card).getByText('4 packet')).toBeTruthy()
    expect(within(card).getByText(en.stockStatus.low)).toBeTruthy()
    // A question never confirms or saves anything.
    expect(api.calls.filter((c) => c.method !== 'GET' && !c.path.startsWith('/assistant/conversations'))).toEqual([])
  })

  it('lists low and out-of-stock products', async () => {
    setup({
      type: 'low_stock',
      total_count: 2,
      products: [product({ id: 2, name: 'Eggs', unit: 'piece', stock_milli: 0, stock_status: 'out' }), product({})],
    })
    renderWithI18n(<ChatScreen />)
    const card = await ask('Which products are running low?')
    const rows = within(within(card).getByTestId('assistant-stock')).getAllByRole('listitem')
    expect(rows).toHaveLength(2)
    expect(within(rows[0]).getByText(en.stockStatus.out)).toBeTruthy()
  })

  it('says when nothing is low', async () => {
    setup({ type: 'low_stock', total_count: 0, products: [] })
    renderWithI18n(<ChatScreen />)
    const card = await ask('Which products are running low?')
    expect(within(card).getByText(en.stockNoneLow)).toBeTruthy()
  })

  it('shows an untracked product without a quantity', async () => {
    setup({
      type: 'stock',
      query: 'Matchbox',
      total_count: 1,
      products: [product({ name: 'Matchbox', unit: 'box', track_stock: false, stock_milli: null, stock_status: 'untracked' })],
      suggestions: [],
    })
    renderWithI18n(<ChatScreen />)
    const card = await ask('Matchbox stock')
    expect(within(card).getByText(en.stockStatus.untracked)).toBeTruthy()
    expect(within(card).queryByText(/^\d.* box$/)).toBeNull()
  })

  it('offers suggestions for an unknown name but chooses none', async () => {
    setup({
      type: 'stock',
      query: 'Magi',
      total_count: 0,
      products: [],
      suggestions: [{ id: 1, code: 'P-0001', name: 'Maggi', unit: 'packet' }],
    })
    renderWithI18n(<ChatScreen />)
    const card = await ask('Magi stock')
    expect(within(card).getByText(en.stockNoMatch)).toBeTruthy()
    expect(within(card).getByText(`${en.stockSuggestions} Maggi`)).toBeTruthy()
    expect(within(card).queryByTestId('assistant-stock')).toBeNull()
  })
})
