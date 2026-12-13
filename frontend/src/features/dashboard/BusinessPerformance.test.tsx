import { fireEvent, screen, waitFor, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import type { MonthlyPerformance, PerformanceMonth } from '../../api/types.ts'
import { en, mockApi, renderWithI18n } from '../../test/helpers.tsx'
import { BusinessPerformance } from './BusinessPerformance.tsx'

const P = en.perf
const ROUTE = 'GET /business-performance/monthly'

function month(name: string, overrides: Partial<PerformanceMonth> = {}): PerformanceMonth {
  return {
    month: name, from: `${name}-01`, to: `${name}-28`, days: 28, days_in_month: 30, is_current: false,
    sales: { net_sales_paise: 0, gross_sales_paise: 0, reversed_sales_paise: 0, sale_count: 0, reversal_count: 0, credit_paise: 0 },
    cost_of_goods_paise: 0, known_cost_of_goods_paise: 0, gross_profit_paise: 0,
    expenses: { total_paise: 0, count: 0, by_category: {} }, total_costs_paise: 0, net_profit_paise: 0,
    profit_known: true, result: 'no_activity',
    cost_coverage: { sales_without_cost_paise: 0, sales_without_products: 0, lines_without_cost: 0, products_without_cost: [] },
    purchases_paise: 0,
    ...overrides,
  }
}

const profitable = month('2026-11', {
  is_current: true, days: 13, days_in_month: 30,
  sales: { net_sales_paise: 300_000, gross_sales_paise: 300_000, reversed_sales_paise: 0, sale_count: 12, reversal_count: 0, credit_paise: 50_000 },
  cost_of_goods_paise: 200_000, known_cost_of_goods_paise: 200_000, gross_profit_paise: 100_000,
  expenses: { total_paise: 40_000, count: 2, by_category: { rent: 40_000 } }, total_costs_paise: 240_000,
  net_profit_paise: 60_000, result: 'profit', purchases_paise: 150_000,
})

function report(overrides: Partial<MonthlyPerformance> = {}, selected: PerformanceMonth = profitable): MonthlyPerformance {
  return {
    timezone: 'Asia/Kolkata', today: '2026-11-13', selected,
    comparison: {
      basis: 'same_days', month: '2026-10', from: '2026-10-01', to: '2026-10-13', net_sales_paise: 200_000,
      sales_change_paise: 100_000, sales_change_percent: 50, expenses_paise: 40_000, net_profit_paise: 10_000, profit_known: true,
    },
    reasons: [
      { code: 'sales_up', effect: 'helped', current_paise: 300_000, previous_paise: 200_000, change_paise: 100_000, percent: 50 },
      { code: 'expenses_up', effect: 'hurt', change_paise: 5_000, category: 'maintenance' },
      { code: 'top_product', effect: 'helped', product: 'Rice', profit_paise: 70_000 },
    ],
    months: [
      month('2026-09', { sales: { ...profitable.sales, net_sales_paise: 250_000 }, total_costs_paise: 270_000, net_profit_paise: -20_000, result: 'loss' }),
      month('2026-10', { sales: { ...profitable.sales, net_sales_paise: 280_000 }, total_costs_paise: 260_000, net_profit_paise: 20_000, result: 'profit' }),
      { ...profitable },
    ],
    ...overrides,
  }
}

describe('My Business Performance', () => {
  it('shows the backend’s sales, costs and profit with plain labels', async () => {
    const api = mockApi({ [ROUTE]: { body: report() } })
    renderWithI18n(<BusinessPerformance />)
    const sales = await screen.findByTestId('perf-sales')
    expect(within(sales).getByText('₹3,000')).toBeTruthy()
    expect(within(sales).getByTestId('perf-sales-change').textContent).toBe(P.salesUp('₹1,000', 50, true))
    expect(within(sales).getByText(P.udhaarPart('₹500'))).toBeTruthy()

    const costs = screen.getByTestId('perf-costs')
    expect(within(costs).getByText(P.productCost)).toBeTruthy()
    expect(within(costs).getByText('₹2,000')).toBeTruthy()
    expect(within(costs).getByText(P.otherExpenses)).toBeTruthy()
    expect(within(costs).getByText('₹400')).toBeTruthy()
    expect(within(costs).getByText('₹2,400')).toBeTruthy()
    expect(within(costs).getByText(P.stockBought('₹1,500'))).toBeTruthy()

    const profit = screen.getByTestId('perf-profit')
    expect(within(profit).getByText(P.earned)).toBeTruthy()
    expect(within(profit).getByText('₹600')).toBeTruthy()
    expect(within(profit).getByText(P.result.profit)).toBeTruthy()

    expect(screen.getByText(P.monthNotOver(13, 30))).toBeTruthy()
    expect(screen.getByTestId('perf-month').textContent).toBe('November 2026')
    expect(api.to(ROUTE)[0].query).toBe('')
    expect(api.calls.every((c) => c.method === 'GET')).toBe(true)
  })

  it('compares the months and explains the result from the backend’s reasons', async () => {
    mockApi({ [ROUTE]: { body: report() } })
    renderWithI18n(<BusinessPerformance />)
    const months = await screen.findByTestId('perf-months')
    expect(within(months).getAllByRole('listitem')).toHaveLength(3)
    expect(within(screen.getByTestId('perf-month-2026-09')).getByText('−₹200')).toBeTruthy()
    expect(within(screen.getByTestId('perf-month-2026-11')).getByText(P.soFar)).toBeTruthy()

    const why = screen.getByTestId('perf-reasons')
    expect(within(why).getByText(P.whyProfit)).toBeTruthy()
    expect(within(why).getByText(P.reason.salesUp('₹1,000', 50, true))).toBeTruthy()
    expect(within(why).getByText(P.reason.expensesUp('₹50', en.expenseCategory_maintenance))).toBeTruthy()
    expect(within(why).getByText(P.reason.topProduct('Rice', '₹700'))).toBeTruthy()
  })

  it('shows a loss as money lost and asks why it was a loss', async () => {
    const loss = month('2026-11', { ...profitable, net_profit_paise: -35_000, result: 'loss' })
    mockApi({ [ROUTE]: { body: report({ reasons: [] }, loss) } })
    renderWithI18n(<BusinessPerformance />)
    const profit = await screen.findByTestId('perf-profit')
    expect(within(profit).getByText(P.lost)).toBeTruthy()
    expect(within(profit).getByText('₹350')).toBeTruthy()
    expect(within(profit).getByText(P.result.loss)).toBeTruthy()
    expect(screen.getByText(P.whyLoss)).toBeTruthy()
    expect(screen.getByText(P.noReasons)).toBeTruthy()
  })

  it('never shows a profit the backend could not work out', async () => {
    const unknown = month('2026-11', {
      ...profitable, cost_of_goods_paise: null, gross_profit_paise: null, total_costs_paise: null, net_profit_paise: null,
      profit_known: false, result: 'unknown',
      cost_coverage: { sales_without_cost_paise: 13_000, sales_without_products: 1, lines_without_cost: 1, products_without_cost: ['Soap'] },
    })
    mockApi({ [ROUTE]: { body: report({ reasons: [{ code: 'costs_unknown', effect: 'info' }] }, unknown) } })
    renderWithI18n(<BusinessPerformance />)
    const profit = await screen.findByTestId('perf-profit')
    expect(within(profit).getByText(P.unknownProfit('₹130'))).toBeTruthy()
    expect(within(profit).getByText(P.unknownSales(1))).toBeTruthy()
    expect(within(profit).getByText(P.unknownProducts('Soap'))).toBeTruthy()
    expect(within(profit).queryByText(P.earned)).toBeNull()
    expect(within(screen.getByTestId('perf-costs')).getAllByText(P.notKnown)).toHaveLength(2)
    expect(screen.getByText(P.whyOther)).toBeTruthy()
    expect(screen.getByText(P.reason.costsUnknown)).toBeTruthy()
  })

  it('moves between months and never past the current one', async () => {
    const api = mockApi({ [ROUTE]: { body: report() } })
    renderWithI18n(<BusinessPerformance />)
    await screen.findByTestId('perf-sales')
    expect((screen.getByRole('button', { name: P.nextMonth }) as HTMLButtonElement).disabled).toBe(true)
    fireEvent.click(screen.getByRole('button', { name: P.previousMonth }))
    await waitFor(() => expect(api.to(ROUTE)).toHaveLength(2))
    expect(api.to(ROUTE)[1].query).toBe('?month=2026-10')
  })

  it('says when nothing was recorded', async () => {
    const empty = month('2026-11', { is_current: true })
    mockApi({
      [ROUTE]: { body: report({ reasons: [], comparison: { ...report().comparison, net_sales_paise: 0, sales_change_paise: 0, sales_change_percent: null } }, empty) },
    })
    renderWithI18n(<BusinessPerformance />)
    const sales = await screen.findByTestId('perf-sales')
    expect(within(sales).getByText(P.salesSame(true))).toBeTruthy()
    expect(within(screen.getByTestId('perf-reasons')).getByText(P.result.no_activity)).toBeTruthy()
  })

  it('leaves the section out when the request fails, without an alert', async () => {
    const api = mockApi({})
    const { container } = renderWithI18n(<BusinessPerformance />)
    await waitFor(() => expect(api.calls).toHaveLength(1))
    await waitFor(() => expect(container.textContent).toBe(''))
    expect(screen.queryByRole('alert')).toBeNull()
  })
})
