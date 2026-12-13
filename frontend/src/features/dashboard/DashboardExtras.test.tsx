import { screen, waitFor, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import type { BrainSummary } from '../../api/types.ts'
import { en, mockApi, renderWithI18n } from '../../test/helpers.tsx'
import { RecentActivity, StockCards, WeekAndExpenses } from './DashboardExtras.tsx'

const D = en.dash

function brain(overrides: Partial<BrainSummary['money']> = {}, best: BrainSummary['best_sellers']['items'] = []): BrainSummary {
  return {
    period: { kind: 'week', from: '2026-12-07', to: '2026-12-12', days: 6 },
    sales: { net_sales_paise: 50_000, sale_count: 1, net_repayments_paise: 10_000 },
    money: {
      cash_collected_paise: 20_000, upi_collected_paise: 10_000, total_collected_paise: 30_000, cash_expenses_paise: 0,
      upi_expenses_paise: 0, total_expenses_paise: 0, expense_count: 0, total_paid_to_suppliers_paise: 0, purchase_count: 0,
      ...overrides,
    },
    best_sellers: { items: best, sales_without_product_lines: 1 },
  }
}

const smart = (products: unknown[] = [], tracked = 0) => ({
  body: { as_of: '2026-12-12', summary: { tracked_products: tracked, low_stock: 0, out_of_stock: 0, reorder_recommended: 0 }, products },
})

describe('This week and expenses today', () => {
  it('shows the week’s figures as the backend sent them, and never profit or cash in hand', async () => {
    mockApi({
      'GET /business-brain/summary': {
        body: brain({ total_expenses_paise: 20_000, cash_expenses_paise: 20_000, expense_count: 1, total_paid_to_suppliers_paise: 40_000 }),
      },
    })
    const { container } = renderWithI18n(<WeekAndExpenses />)
    const week = await screen.findByTestId('week-card')
    expect(await within(week).findByText('₹500')).toBeTruthy()
    expect(within(week).getByText('₹300')).toBeTruthy() // money collected
    expect(within(week).getByText('₹400')).toBeTruthy() // paid to suppliers
    expect(within(week).getByText(D.salesCount(1))).toBeTruthy()
    expect(D.salesCount(1)).toBe('1 sale')
    expect(container.textContent).not.toMatch(/profit|cash in hand/i)
  })

  it('says when no expense was recorded today', async () => {
    mockApi({ 'GET /business-brain/summary': { body: brain() } })
    renderWithI18n(<WeekAndExpenses />)
    expect(await screen.findByText(D.noExpensesToday)).toBeTruthy()
  })

  it('leaves the cards out when the request fails, without an alert', async () => {
    const api = mockApi({})
    const { container } = renderWithI18n(<WeekAndExpenses />)
    await waitFor(() => expect(api.calls).toHaveLength(2))
    await waitFor(() => expect(container.textContent).toBe(''))
    expect(screen.queryByRole('alert')).toBeNull()
  })
})

describe('Stock cards', () => {
  it('invites adding products when the shop counts none', async () => {
    mockApi({
      'GET /products/low-stock': { body: [] },
      'GET /smartstock/overview': smart(),
      'GET /business-brain/summary': { body: brain() },
    })
    renderWithI18n(<StockCards />)
    expect(await screen.findByText(D.lowStockNoProducts)).toBeTruthy()
    expect(await screen.findByText(D.bestNone)).toBeTruthy()
    expect(await screen.findByText(D.restockNone)).toBeTruthy()
  })

  it('lists low stock, best sellers and the backend’s reorder quantity', async () => {
    mockApi({
      'GET /products/low-stock': {
        body: [{ id: 2, code: 'P-0002', name: 'Sugar', unit: 'kg', stock_milli: 2500, stock_status: 'low', is_active: true, aliases: [] }],
      },
      'GET /smartstock/overview': smart(
        [
          {
            product_id: 2, code: 'P-0002', name: 'Sugar', unit: 'kg', stock_milli: 2500, low_stock_threshold_milli: 5000,
            stock_status: 'low', stockout: { state: 'estimated', days_remaining: 2, estimated_date: null, explanation: 'x' },
            reorder: { state: 'recommended', quantity_milli: 2500, explanation: 'y' },
          },
        ],
        1,
      ),
      'GET /business-brain/summary': {
        body: brain({}, [{ rank: 1, product_id: 1, name: 'Maggi', unit: 'packet', quantity_milli: 6000, sales_paise: 9000 }]),
      },
    })
    renderWithI18n(<StockCards />)
    const low = await screen.findByTestId('low-stock-card')
    expect(await within(low).findByText('Sugar')).toBeTruthy()
    expect(within(low).getByText('2.5 kg')).toBeTruthy()
    const best = screen.getByTestId('best-sellers-card')
    expect(await within(best).findByText('Maggi')).toBeTruthy()
    expect(within(best).getByText('₹90')).toBeTruthy()
    const restock = screen.getByTestId('restock-card')
    expect(await within(restock).findByText(D.reorder('2.5', 'kg'))).toBeTruthy()
    expect(within(restock).getByText(en.products.estimate)).toBeTruthy()
  })
})

describe('Recent activity', () => {
  it('lists the latest entries with their amounts', async () => {
    const tx = {
      id: 3, kind: 'repayment', customer: { id: 3, code: 'C-0003', full_name: 'Ramesh Seth', mobile: null }, total_paise: 0,
      cash_paise: 0, upi_paise: 0, credit_paise: 0, repayment_paise: 10_000, repayment_method: 'upi', balance_delta_paise: -10_000,
      note: null, reason: null, reverses_id: null, reversed_by_id: null, occurred_at: '2026-12-12T06:00:00Z', created_at: '2026-12-12T06:00:00Z',
    }
    const api = mockApi({
      'GET /ledger/transactions': { body: [tx, { ...tx, id: 2, kind: 'sale', customer: null, total_paise: 50_000, repayment_paise: 0 }] },
    })
    renderWithI18n(<RecentActivity />)
    const card = await screen.findByTestId('recent-activity')
    expect(await within(card).findByText('Ramesh Seth')).toBeTruthy()
    expect(within(card).getByText('₹100')).toBeTruthy()
    expect(within(card).getByText(en.walkInSale)).toBeTruthy()
    expect(within(card).getByText('₹500')).toBeTruthy()
    expect(api.calls[0].query).toBe('?limit=5')
  })

  it('says when nothing is recorded yet', async () => {
    mockApi({ 'GET /ledger/transactions': { body: [] } })
    renderWithI18n(<RecentActivity />)
    expect(await screen.findByText(D.noActivity)).toBeTruthy()
  })
})
