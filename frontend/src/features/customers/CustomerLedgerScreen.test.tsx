import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import type { LedgerEntry } from '../../api/types.ts'
import { en, makeCustomer, mockApi, renderWithI18n } from '../../test/helpers.tsx'
import { CustomerLedgerScreen } from './CustomerLedgerScreen.tsx'

const brief = { id: 1, code: 'C-0001', full_name: 'Ramesh Kumar', mobile: null }

function entry(overrides: Partial<LedgerEntry>): LedgerEntry {
  return {
    id: 1,
    kind: 'sale',
    customer: brief,
    total_paise: 0,
    cash_paise: 0,
    upi_paise: 0,
    credit_paise: 0,
    repayment_paise: 0,
    repayment_method: null,
    balance_delta_paise: 0,
    note: null,
    reason: null,
    reverses_id: null,
    reversed_by_id: null,
    occurred_at: '2026-11-28T06:00:00Z',
    created_at: '2026-11-28T06:00:00Z',
    balance_after_paise: 0,
    ...overrides,
  }
}

describe('CustomerLedgerScreen', () => {
  it('shows the server balance and each transaction separately', async () => {
    let reversed = false
    const api = mockApi({
      'GET /customers/1': () => ({ body: { ...makeCustomer({ id: 1 }), balance_paise: reversed ? 50_000 : 35_000 } }),
      'GET /customers/1/ledger': () => ({
        body: {
          customer: brief,
          balance_paise: reversed ? 50_000 : 35_000,
          entries: [
            ...(reversed
              ? [entry({ id: 4, kind: 'reversal', reverses_id: 3, reason: 'Wrong customer', repayment_paise: -15_000, balance_delta_paise: 15_000, balance_after_paise: 50_000 })]
              : []),
            entry({ id: 3, kind: 'repayment', reversed_by_id: reversed ? 4 : null, repayment_paise: 15_000, balance_delta_paise: -15_000, balance_after_paise: 35_000 }),
            entry({ id: 2, total_paise: 50_000, cash_paise: 0, credit_paise: 50_000, balance_delta_paise: 50_000, balance_after_paise: 50_000 }),
          ],
        },
      }),
      'POST /ledger/transactions/3/reversal/preview': {
        body: { original: entry({ id: 3 }), balance_before_paise: 35_000, balance_after_paise: 50_000 },
      },
      'POST /ledger/transactions/3/reversal': () => {
        reversed = true
        return { status: 201, body: { transaction: entry({ id: 4, kind: 'reversal' }), customer_balance_paise: 50_000, replayed: false } }
      },
    })
    renderWithI18n(<CustomerLedgerScreen customerId={1} />)

    expect((await screen.findByTestId('ledger-balance')).textContent).toBe('₹350')
    const repayment = screen.getByTestId('tx-3')
    expect(within(repayment).getByText(en.kindRepayment)).toBeTruthy()
    expect(within(screen.getByTestId('tx-2')).getByText(en.kindSale)).toBeTruthy()

    // A reversal needs a reason, a review and an explicit confirmation.
    await userEvent.click(within(repayment).getByRole('button', { name: en.reverse }))
    await userEvent.type(within(repayment).getByLabelText(en.reverseReason), 'Wrong customer')
    await userEvent.click(within(repayment).getByRole('button', { name: en.review }))
    expect(api.to('POST /ledger/transactions/3/reversal')).toHaveLength(0)
    await userEvent.click(await within(repayment).findByRole('button', { name: en.reverseConfirm }))

    expect(api.to('POST /ledger/transactions/3/reversal')[0].body).toMatchObject({
      reason: 'Wrong customer',
      confirmed: true,
    })
    // The balance is reloaded from the server after the reversal; the UI never computes it.
    await waitFor(() => expect(screen.getByTestId('ledger-balance').textContent).toBe('₹500'))
    // A reversal row shows the negated amount of what it reversed.
    expect(within(screen.getByTestId('tx-4')).getByText('−₹150')).toBeTruthy()
    expect(within(screen.getByTestId('tx-3')).getByText(en.reversed)).toBeTruthy()
  })
})
