import { screen, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import type { DailySummary } from '../../api/types.ts'
import { en, mockApi, renderWithI18n } from '../../test/helpers.tsx'
import { DashboardScreen } from './DashboardScreen.tsx'

function summary(overrides: Partial<DailySummary> = {}): DailySummary {
  return {
    date: '2026-11-28',
    timezone: 'Asia/Kolkata',
    total_sales_paise: 60_000,
    cash_sales_paise: 30_000,
    upi_sales_paise: 0,
    credit_given_paise: 30_000,
    sale_count: 2,
    repayments_paise: 5_000,
    cash_repayments_paise: 5_000,
    upi_repayments_paise: 0,
    repayment_count: 1,
    reversal_count: 1,
    reversed_sales_paise: 50_000,
    reversed_cash_sales_paise: 20_000,
    reversed_upi_sales_paise: 0,
    reversed_credit_paise: 30_000,
    reversed_repayments_paise: 0,
    reversed_cash_repayments_paise: 0,
    reversed_upi_repayments_paise: 0,
    net_sales_paise: 10_000,
    net_cash_sales_paise: 10_000,
    net_upi_sales_paise: 0,
    net_credit_given_paise: 0,
    net_repayments_paise: 5_000,
    net_cash_repayments_paise: 5_000,
    net_upi_repayments_paise: 0,
    cash_collected_paise: 15_000,
    upi_collected_paise: 0,
    total_collected_paise: 15_000,
    outstanding_end_of_day_paise: 12_000,
    current_outstanding_paise: 12_000,
    customers_with_outstanding: 2,
    ...overrides,
  }
}

describe('DashboardScreen', () => {
  it('shows reversals as their own category, never as negative sales', async () => {
    mockApi({ 'GET /reports/daily': { body: summary() }, 'GET /reports/outstanding': { body: [] } })
    renderWithI18n(<DashboardScreen />)

    const report = await screen.findByTestId('daily-summary')
    const sales = within(report).getByLabelText(en.salesSection)
    expect(within(sales).getByText('₹600')).toBeTruthy() // gross sales, untouched by the reversal
    const reversals = within(report).getByTestId('reversals')
    expect(within(reversals).getByText(en.reversedSales)).toBeTruthy()
    expect(within(reversals).getByText('₹500')).toBeTruthy()
    expect(within(reversals).getByText(en.reversalCount(1))).toBeTruthy()
    expect(within(report).getByText(en.netSales)).toBeTruthy()
    expect(within(report).getByText('₹100')).toBeTruthy()
    expect(report.textContent).not.toContain('−₹') // no unexplained negative amounts
  })

  it('labels cash collected as not cash in hand and shows current outstanding', async () => {
    mockApi({ 'GET /reports/daily': { body: summary() }, 'GET /reports/outstanding': { body: [] } })
    renderWithI18n(<DashboardScreen />)
    const report = await screen.findByTestId('daily-summary')
    expect(within(report).getByText(en.totalCashCollected)).toBeTruthy()
    expect(within(report).getByText(en.cashCollectedNote)).toBeTruthy()
    expect(within(report).getByText(en.currentOutstanding)).toBeTruthy()
    expect(within(report).getByText('₹120')).toBeTruthy()
  })

  it('says when there were no reversals', async () => {
    mockApi({
      'GET /reports/daily': { body: summary({ reversal_count: 0, reversed_sales_paise: 0 }) },
      'GET /reports/outstanding': { body: [] },
    })
    renderWithI18n(<DashboardScreen />)
    expect(await screen.findByText(en.noReversals)).toBeTruthy()
  })
})
