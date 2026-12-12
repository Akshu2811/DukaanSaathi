import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import type { Finances } from '../../api/types.ts'
import { en, mockApi, renderWithI18n } from '../../test/helpers.tsx'
import { ExpensesScreen } from './ExpensesScreen.tsx'

const preview = { category: 'rent', amount_paise: 800_050, paid_method: 'cash', spent_on: '2026-11-28', note: 'December rent' }
const saved = {
  expense: { ...preview, id: 9, kind: 'expense', reverses_id: null, reversed_by_id: null, reason: null, created_at: '2026-11-28T06:00:00Z' },
  replayed: false,
}
const zeroCategories = { rent: 0, electricity: 0, salary: 0, transport: 0, maintenance: 0, supplies: 0, other: 0 }
const finances = (overrides: Partial<Finances> = {}): Finances => ({
  from: '2026-11-28',
  to: '2026-11-28',
  timezone: 'Asia/Kolkata',
  cash_collected_paise: 15_000,
  upi_collected_paise: 20_000,
  total_collected_paise: 35_000,
  credit_given_paise: 30_000,
  cash_expenses_paise: 4_000,
  upi_expenses_paise: 1_500,
  total_expenses_paise: 5_500,
  expense_count: 2,
  expenses_by_category: { ...zeroCategories, rent: 4_000, electricity: 1_500 },
  cash_paid_to_suppliers_paise: 6_000,
  upi_paid_to_suppliers_paise: 2_000,
  total_paid_to_suppliers_paise: 8_000,
  purchases_total_paise: 11_000,
  purchases_unpaid_paise: 3_000,
  purchase_count: 2,
  net_cash_movement_paise: 5_000,
  net_upi_movement_paise: 16_500,
  net_total_movement_paise: 21_500,
  customers_owe_paise: 25_000,
  customers_with_outstanding: 1,
  owed_to_suppliers_paise: 3_000,
  ...overrides,
})
const base = { 'GET /expenses': { body: [] }, 'GET /reports/finances': { body: finances() } }

describe('ExpensesScreen', () => {
  it('previews from the server and saves only on Confirm, with an idempotency key', async () => {
    const api = mockApi({ ...base, 'POST /expenses/preview': { body: preview }, 'POST /expenses': { status: 201, body: saved } })
    renderWithI18n(<ExpensesScreen />)
    await userEvent.click(await screen.findByRole('button', { name: en.expenseCategory_rent }))
    await userEvent.type(screen.getByLabelText(en.expenseAmount), '8000.50')
    await userEvent.click(screen.getByRole('radio', { name: en.methodCash }))
    await userEvent.type(screen.getByLabelText(`${en.expenseNote} (${en.optional})`), 'December rent')
    await userEvent.click(screen.getByRole('button', { name: en.review }))

    const card = await screen.findByTestId('expense-preview')
    expect(within(card).getByText('₹8,000.50')).toBeTruthy()
    expect(api.to('POST /expenses')).toHaveLength(0)
    expect(api.to('POST /expenses/preview')[0].body).toEqual({
      category: 'rent',
      amount_paise: 800_050, // integer paise, parsed without floats
      paid_method: 'cash',
      spent_on: null,
      note: 'December rent',
    })
    await userEvent.click(screen.getByRole('button', { name: en.confirm }))
    expect(await screen.findByText(en.expenseSaved)).toBeTruthy()
    const body = api.to('POST /expenses')[0].body as Record<string, unknown>
    expect(body).toMatchObject({ confirmed: true, amount_paise: 800_050, paid_method: 'cash' })
    expect(typeof body.idempotency_key).toBe('string')
  })

  it('never assumes the payment method or the category', async () => {
    const api = mockApi(base)
    renderWithI18n(<ExpensesScreen />)
    await userEvent.type(await screen.findByLabelText(en.expenseAmount), '500')
    await userEvent.click(screen.getByRole('button', { name: en.review }))
    expect(await screen.findByText(en.expenseMethodRequired)).toBeTruthy()
    expect(screen.getByText(en.chooseCategory)).toBeTruthy()
    expect(api.to('POST /expenses/preview')).toHaveLength(0)
  })

  it('shows the server figures, never as cash in hand or profit, and asks for this month by date', async () => {
    const api = mockApi(base)
    renderWithI18n(<ExpensesScreen />)
    const card = await screen.findByTestId('finances')
    expect(within(card).getByText('₹350')).toBeTruthy() // collected
    expect(within(card).getByText('₹55')).toBeTruthy() // expenses
    expect(within(card).getByText('₹215')).toBeTruthy() // recorded in minus out
    expect(screen.getByText(en.netMovementNote)).toBeTruthy()
    expect(screen.getByText(en.notProfitNote)).toBeTruthy()
    expect(api.to('GET /reports/finances')[0].query).toBe('')
    await userEvent.click(screen.getByRole('button', { name: en.financesMonth }))
    await screen.findByTestId('finances')
    expect(api.to('GET /reports/finances').map((c) => c.query)).toContain('?from=2026-11-01&to=2026-11-28')
  })
})
