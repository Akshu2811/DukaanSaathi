import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import type { AssistantPendingAction, DailySummary, Transaction } from '../../api/types.ts'
import { en, identifyReply, makeCustomer, mockApi, renderWithI18n } from '../../test/helpers.tsx'
import { PendingActionCard } from '../assistant/PendingActionCard.tsx'
import { DashboardScreen } from '../dashboard/DashboardScreen.tsx'
import { RecordRepaymentScreen } from './RecordRepaymentScreen.tsx'
import { breakdown } from '../../lib/breakdown.ts'
import { RecordSaleScreen } from './RecordSaleScreen.tsx'
import { TransactionRow } from './TransactionRow.tsx'

// Milestone 2U: UPI is a payment method the shopkeeper declares. It is never shown as verified.

const ravi = makeCustomer({ id: 1, first_name: 'Ravi', last_name: 'Teja' })
const brief = { id: 1, code: 'C-0001', full_name: 'Ravi Teja', mobile: null }

function tx(overrides: Partial<Transaction>): Transaction {
  return {
    id: 5,
    kind: 'sale',
    customer: brief,
    total_paise: 100_000,
    cash_paise: 30_000,
    upi_paise: 40_000,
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
    ...overrides,
  }
}

async function selectRavi() {
  await userEvent.type(screen.getByLabelText(en.enterFirstName), 'Ravi{Enter}')
  await screen.findByTestId('selected-customer')
}

describe('breakdown (live check while typing)', () => {
  it('shows what is left as udhaar, in integer paise', () => {
    expect(breakdown('1000', '300', '400', '', false)).toEqual({ remaining: 30_000, creditGiven: false, problem: null })
    expect(breakdown('0.30', '0.10', '0.20', '', false)?.remaining).toBe(0) // no float error
  })

  it('flags a breakdown that cannot be saved', () => {
    expect(breakdown('1000', '700', '400', '', false)?.problem).toBe('over')
    expect(breakdown('1000', '300', '400', '200', false)?.problem).toBe('short')
    expect(breakdown('1000', '300', '400', '300', false)?.problem).toBeNull()
    expect(breakdown('1000', '300', '400', '', true)?.problem).toBe('walkInCredit')
    expect(breakdown('1000', '600', '400', '', true)?.problem).toBeNull()
  })

  it('waits for a total and valid numbers', () => {
    expect(breakdown('', '300', '', '', false)).toBeNull()
    expect(breakdown('100', 'abc', '', '', false)).toBeNull()
  })
})

describe('RecordSaleScreen with UPI', () => {
  it('sends cash, UPI and udhaar and shows the server preview', async () => {
    const api = mockApi({
      'POST /customers/identify': identifyReply({ status: 'matched', customer: ravi }),
      'POST /ledger/sales/preview': {
        body: {
          customer: brief, total_paise: 100_000, cash_paise: 30_000, upi_paise: 40_000, credit_paise: 30_000,
          note: null, balance_before_paise: 0, balance_after_paise: 30_000,
        },
      },
    })
    renderWithI18n(<RecordSaleScreen />)
    await selectRavi()
    await userEvent.type(screen.getByLabelText(en.totalAmount), '1000')
    await userEvent.type(screen.getByLabelText(en.cashReceived), '300')
    await userEvent.type(screen.getByLabelText(en.upiReceived), '400')
    expect(screen.getByTestId('sale-breakdown').textContent).toBe(en.breakdownToCredit('₹300'))
    await userEvent.type(screen.getByLabelText(`${en.creditAmount} (${en.optional})`), '300')
    expect(screen.getByTestId('sale-breakdown').textContent).toBe(en.breakdownBalanced)
    await userEvent.click(screen.getByRole('button', { name: en.review }))

    expect(api.to('POST /ledger/sales/preview')[0].body).toMatchObject({
      total_paise: 100_000, cash_paise: 30_000, upi_paise: 40_000, credit_paise: 30_000,
    })
    const card = await screen.findByTestId('sale-preview')
    expect(within(card).getByText(en.upi)).toBeTruthy()
    expect(within(card).getByText('₹400')).toBeTruthy()
    expect(screen.getByText(en.upiNotVerified)).toBeTruthy()
    expect(api.to('POST /ledger/sales')).toHaveLength(0) // nothing saved before Confirm
  })

  it('does not allow an invalid breakdown to be submitted', async () => {
    const api = mockApi({ 'POST /customers/identify': identifyReply({ status: 'matched', customer: ravi }) })
    renderWithI18n(<RecordSaleScreen />)
    await selectRavi()
    await userEvent.type(screen.getByLabelText(en.totalAmount), '1000')
    await userEvent.type(screen.getByLabelText(en.cashReceived), '700')
    await userEvent.type(screen.getByLabelText(en.upiReceived), '400')
    expect(screen.getByTestId('sale-breakdown').textContent).toBe(en.breakdownOver('₹100'))
    const review = screen.getByRole('button', { name: en.review })
    expect(review.hasAttribute('disabled')).toBe(true)
    await userEvent.click(review)
    expect(api.to('POST /ledger/sales/preview')).toHaveLength(0)
  })

  it('"All UPI" puts the whole total in UPI', async () => {
    const api = mockApi({
      'POST /ledger/sales/preview': {
        body: {
          customer: null, total_paise: 25_000, cash_paise: 0, upi_paise: 25_000, credit_paise: 0, note: null,
          balance_before_paise: null, balance_after_paise: null,
        },
      },
    })
    renderWithI18n(<RecordSaleScreen />)
    await userEvent.click(screen.getByLabelText(en.walkIn))
    await userEvent.type(screen.getByLabelText(en.totalAmount), '250')
    await userEvent.click(screen.getByRole('button', { name: en.fullyUpi }))
    expect((screen.getByLabelText(en.upiReceived) as HTMLInputElement).value).toBe('250')
    await userEvent.click(screen.getByRole('button', { name: en.review }))
    expect(api.to('POST /ledger/sales/preview')[0].body).toMatchObject({ cash_paise: 0, upi_paise: 25_000 })
  })
})

describe('RecordSaleScreen walk-in with a hidden udhaar amount', () => {
  it('ignores udhaar typed before Walk-in, and uses it again when Walk-in is unticked', async () => {
    const api = mockApi({
      'POST /customers/identify': identifyReply({ status: 'matched', customer: ravi }),
      'POST /ledger/sales/preview': (body) => {
        const b = body as { total_paise: number; cash_paise: number; upi_paise: number; customer_id: number | null }
        return {
          body: {
            customer: b.customer_id ? brief : null, total_paise: b.total_paise, cash_paise: b.cash_paise,
            upi_paise: b.upi_paise, credit_paise: b.total_paise - b.cash_paise - b.upi_paise, note: null,
            balance_before_paise: null, balance_after_paise: null,
          },
        }
      },
    })
    renderWithI18n(<RecordSaleScreen />)
    await selectRavi()
    await userEvent.type(screen.getByLabelText(en.totalAmount), '1000')
    await userEvent.type(screen.getByLabelText(en.cashReceived), '600')
    await userEvent.type(screen.getByLabelText(en.upiReceived), '400')
    await userEvent.type(screen.getByLabelText(`${en.creditAmount} (${en.optional})`), '200')
    expect(screen.getByTestId('sale-breakdown').textContent).toBe(en.breakdownOver('₹200')) // udhaar counts

    // Walk-in: the udhaar box is hidden and its stale 200 is ignored.
    await userEvent.click(screen.getByLabelText(en.walkIn))
    expect(screen.queryByLabelText(`${en.creditAmount} (${en.optional})`)).toBeNull()
    expect(screen.getByTestId('sale-breakdown').textContent).toBe(en.breakdownBalanced)
    const review = screen.getByRole('button', { name: en.review })
    expect(review.hasAttribute('disabled')).toBe(false)
    await userEvent.click(review)
    const sent = api.to('POST /ledger/sales/preview')[0].body as Record<string, unknown>
    expect(sent).toMatchObject({ customer_id: null, total_paise: 100_000, cash_paise: 60_000, upi_paise: 40_000 })
    expect(sent.credit_paise ?? 0).toBe(0) // never a non-zero credit for a walk-in sale
    await screen.findByTestId('sale-preview')

    // Untick Walk-in: the udhaar box returns with its value, and it counts again.
    await userEvent.click(screen.getByLabelText(en.walkIn))
    expect(screen.queryByTestId('sale-preview')).toBeNull() // the reviewed preview is discarded
    expect((screen.getByLabelText(`${en.creditAmount} (${en.optional})`) as HTMLInputElement).value).toBe('200')
    expect(screen.getByTestId('sale-breakdown').textContent).toBe(en.breakdownOver('₹200'))
    expect(screen.getByRole('button', { name: en.review }).hasAttribute('disabled')).toBe(true)
    expect(api.to('POST /ledger/sales')).toHaveLength(0)
  })
})

describe('RecordRepaymentScreen with UPI', () => {
  const routes = {
    'POST /customers/identify': identifyReply({ status: 'matched', customer: ravi }),
    'GET /customers/1': { body: { ...ravi, balance_paise: 100_000 } },
  }

  it('sends the chosen method and shows it in the preview', async () => {
    const api = mockApi({
      ...routes,
      'POST /ledger/repayments/preview': (body) => ({
        body: {
          customer: brief, amount_paise: 50_000, method: (body as { method: string }).method, note: null,
          balance_before_paise: 100_000, balance_after_paise: 50_000,
        },
      }),
    })
    renderWithI18n(<RecordRepaymentScreen />)
    await selectRavi()
    await userEvent.type(screen.getByLabelText(en.amountReceived), '500')
    expect((screen.getByRole('radio', { name: en.methodCash }) as HTMLInputElement).checked).toBe(false)
    await userEvent.click(screen.getByRole('radio', { name: en.methodUpi }))
    await userEvent.click(screen.getByRole('button', { name: en.review }))

    expect(api.to('POST /ledger/repayments/preview')[0].body).toMatchObject({ amount_paise: 50_000, method: 'upi' })
    const card = await screen.findByTestId('repayment-preview')
    expect(within(card).getByText(en.methodUpi)).toBeTruthy()
    expect(screen.getByText(en.upiNotVerified)).toBeTruthy()
    expect(api.to('POST /ledger/repayments')).toHaveLength(0)
  })

  it('changing the method discards a reviewed preview', async () => {
    mockApi({
      ...routes,
      'POST /ledger/repayments/preview': {
        body: {
          customer: brief, amount_paise: 50_000, method: 'cash', note: null,
          balance_before_paise: 100_000, balance_after_paise: 50_000,
        },
      },
    })
    renderWithI18n(<RecordRepaymentScreen />)
    await selectRavi()
    await userEvent.type(screen.getByLabelText(en.amountReceived), '500')
    await userEvent.click(screen.getByRole('radio', { name: en.methodCash }))
    await userEvent.click(screen.getByRole('button', { name: en.review }))
    await screen.findByTestId('repayment-preview')
    await userEvent.click(screen.getByRole('radio', { name: en.methodUpi }))
    expect(screen.queryByTestId('repayment-preview')).toBeNull() // what is confirmed is what was shown
  })
})

describe('UPI in transaction history and reports', () => {
  it('shows the UPI part of a sale and the method of a repayment', () => {
    renderWithI18n(
      <ul>
        <TransactionRow tx={tx({})} onChanged={() => {}} />
        <TransactionRow
          tx={tx({ id: 6, kind: 'repayment', total_paise: 0, cash_paise: 0, upi_paise: 0, credit_paise: 0,
            repayment_paise: 20_000, repayment_method: 'upi', balance_delta_paise: -20_000 })}
          onChanged={() => {}}
        />
      </ul>,
    )
    const split = screen.getByTestId('tx-5-split')
    expect(split.textContent).toContain(en.upi)
    expect(split.textContent).toContain('₹400')
    expect(screen.getByTestId('tx-6-method').textContent).toBe(en.methodUpi)
  })

  it('a cash-only sale shows no UPI part', () => {
    renderWithI18n(
      <ul>
        <TransactionRow tx={tx({ upi_paise: 0, cash_paise: 70_000 })} onChanged={() => {}} />
      </ul>,
    )
    expect(screen.getByTestId('tx-5-split').textContent).not.toContain(en.upi)
  })

  it('the dashboard separates cash and UPI collections', async () => {
    const summary: Partial<DailySummary> = {
      date: '2026-11-28', timezone: 'Asia/Kolkata', total_sales_paise: 310_000, cash_sales_paise: 80_000,
      upi_sales_paise: 110_000, credit_given_paise: 120_000, sale_count: 4, repayments_paise: 35_000,
      cash_repayments_paise: 10_000, upi_repayments_paise: 25_000, repayment_count: 2, reversal_count: 0,
      reversed_sales_paise: 0, reversed_cash_sales_paise: 0, reversed_upi_sales_paise: 0, reversed_credit_paise: 0,
      reversed_repayments_paise: 0, reversed_cash_repayments_paise: 0, reversed_upi_repayments_paise: 0,
      net_sales_paise: 310_000, net_cash_sales_paise: 80_000, net_upi_sales_paise: 110_000,
      net_credit_given_paise: 120_000, net_repayments_paise: 35_000, net_cash_repayments_paise: 10_000,
      net_upi_repayments_paise: 25_000, cash_collected_paise: 90_000, upi_collected_paise: 135_000,
      total_collected_paise: 225_000, outstanding_end_of_day_paise: 85_000, current_outstanding_paise: 85_000,
      customers_with_outstanding: 2,
    }
    mockApi({ 'GET /reports/daily': { body: summary }, 'GET /reports/outstanding': { body: [] } })
    renderWithI18n(<DashboardScreen />)
    const report = await screen.findByTestId('daily-summary')
    for (const [label, value] of [
      [en.upiSales, '₹1,100'],
      [en.totalCashCollected, '₹900'],
      [en.upiCollected, '₹1,350'],
      [en.totalCollected, '₹2,250'],
      [en.upiRepayments, '₹250'],
    ]) {
      const stat = within(report).getByText(label).closest('div') as HTMLElement
      expect(within(stat).getByText(value)).toBeTruthy()
    }
  })

  it("the assistant's preview shows UPI and says it is not verified", () => {
    const action: AssistantPendingAction = {
      id: 3,
      kind: 'repayment',
      status: 'pending',
      preview: { customer: brief, amount_paise: 50_000, method: 'upi', balance_before_paise: 100_000, balance_after_paise: 50_000 },
      evidence: { repayment: { paise: 50_000, source: 'explicit', text: 'paid 500 through UPI' } },
      expires_at: '2026-11-28T06:10:00Z',
    }
    renderWithI18n(<PendingActionCard action={action} busy={false} onConfirm={() => {}} onCancel={() => {}} />)
    expect(screen.getByText(en.receivedByUpi)).toBeTruthy()
    expect(screen.getByText(en.upiNotVerified)).toBeTruthy()
  })
})
