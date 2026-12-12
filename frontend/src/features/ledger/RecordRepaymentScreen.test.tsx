import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { apiError, en, makeCustomer, mockApi, renderWithI18n, identifyReply } from '../../test/helpers.tsx'
import { RecordRepaymentScreen } from './RecordRepaymentScreen.tsx'

const lakshmi = makeCustomer({ id: 7, first_name: 'Lakshmi', last_name: 'Devi' })
const brief = { id: 7, code: 'C-0007', full_name: 'Lakshmi Devi', mobile: null }

const baseRoutes = {
  'POST /customers/identify': identifyReply({ status: 'matched', customer: lakshmi, candidates: [], not_found_at: null }),
  'GET /customers/7': { body: { ...lakshmi, balance_paise: 40_000 } },
}

async function selectLakshmi() {
  await userEvent.type(screen.getByLabelText(en.enterFirstName), 'Lakshmi{Enter}')
  await screen.findByTestId('selected-customer')
}

describe('RecordRepaymentScreen', () => {
  it('shows the server balance and records a confirmed repayment', async () => {
    const api = mockApi({
      ...baseRoutes,
      'POST /ledger/repayments/preview': {
        body: {
          customer: brief,
          amount_paise: 15_000,
          note: null,
          balance_before_paise: 40_000,
          balance_after_paise: 25_000,
        },
      },
      'POST /ledger/repayments': {
        status: 201,
        body: {
          transaction: {
            id: 11,
            kind: 'repayment',
            customer: brief,
            total_paise: 0,
            cash_paise: 0,
            credit_paise: 0,
            repayment_paise: 15_000,
            balance_delta_paise: -15_000,
            note: null,
            reason: null,
            reverses_id: null,
            reversed_by_id: null,
            occurred_at: '2026-11-28T06:00:00Z',
            created_at: '2026-11-28T06:00:00Z',
          },
          customer_balance_paise: 25_000,
          replayed: false,
        },
      },
    })
    renderWithI18n(<RecordRepaymentScreen />)
    await selectLakshmi()
    expect(await screen.findByText('₹400')).toBeTruthy() // current balance, from GET /customers/7

    await userEvent.type(screen.getByLabelText(en.amountReceived), '150')
    await userEvent.click(screen.getByRole('radio', { name: en.methodCash }))
    await userEvent.click(screen.getByRole('button', { name: en.review }))
    expect(api.to('POST /ledger/repayments/preview')[0].body).toMatchObject({ method: 'cash' })
    const card = await screen.findByTestId('repayment-preview')
    expect(within(card).getByText('₹250')).toBeTruthy()
    expect(api.to('POST /ledger/repayments')).toHaveLength(0)

    await userEvent.click(screen.getByRole('button', { name: en.confirm }))
    expect(api.to('POST /ledger/repayments')[0].body).toMatchObject({
      customer_id: 7,
      amount_paise: 15_000,
      method: 'cash',
      confirmed: true,
    })
    expect(await screen.findByText(en.repaymentSaved)).toBeTruthy()
  })

  it('rejects an overpayment clearly and never saves it', async () => {
    const api = mockApi({
      ...baseRoutes,
      'POST /ledger/repayments/preview': apiError(422, 'REPAYMENT_EXCEEDS_BALANCE', {
        balance_paise: 40_000,
        amount_paise: 50_000,
        excess_paise: 10_000,
      }),
    })
    renderWithI18n(<RecordRepaymentScreen />)
    await selectLakshmi()
    await userEvent.type(screen.getByLabelText(en.amountReceived), '500')
    await userEvent.click(screen.getByRole('radio', { name: en.methodCash }))
    await userEvent.click(screen.getByRole('button', { name: en.review }))

    const alert = await screen.findByRole('alert')
    expect(alert.textContent).toContain(en.errors.REPAYMENT_EXCEEDS_BALANCE)
    expect(alert.textContent).toContain('₹400')
    expect(screen.queryByRole('button', { name: en.confirm })).toBeNull()
    expect(api.to('POST /ledger/repayments')).toHaveLength(0)
  })

  it('requires a customer before reviewing', async () => {
    const api = mockApi({})
    renderWithI18n(<RecordRepaymentScreen />)
    await userEvent.type(screen.getByLabelText(en.amountReceived), '100')
    await userEvent.click(screen.getByRole('button', { name: en.review }))
    expect(screen.getByText(en.selectCustomerFirst)).toBeTruthy()
    expect(api.calls).toHaveLength(0)
  })

  describe('payment method is never assumed (QA D-01)', () => {
    it('starts with neither Cash nor UPI selected', async () => {
      mockApi(baseRoutes)
      renderWithI18n(<RecordRepaymentScreen />)
      expect((screen.getByRole('radio', { name: en.methodCash }) as HTMLInputElement).checked).toBe(false)
      expect((screen.getByRole('radio', { name: en.methodUpi }) as HTMLInputElement).checked).toBe(false)
    })

    it('refuses to review until a method is chosen, and sends nothing', async () => {
      const api = mockApi(baseRoutes)
      renderWithI18n(<RecordRepaymentScreen />)
      await selectLakshmi()
      await userEvent.type(screen.getByLabelText(en.amountReceived), '150')
      await userEvent.click(screen.getByRole('button', { name: en.review }))
      expect(await screen.findByText(en.expenseMethodRequired)).toBeTruthy()
      expect(api.to('POST /ledger/repayments/preview')).toHaveLength(0)
      expect(api.to('POST /ledger/repayments')).toHaveLength(0)
    })

    it('clears the message once a method is chosen and sends exactly that method', async () => {
      const api = mockApi({
        ...baseRoutes,
        'POST /ledger/repayments/preview': (body) => ({
          body: {
            customer: brief, amount_paise: 15_000, method: (body as { method: string }).method, note: null,
            balance_before_paise: 40_000, balance_after_paise: 25_000,
          },
        }),
      })
      renderWithI18n(<RecordRepaymentScreen />)
      await selectLakshmi()
      await userEvent.type(screen.getByLabelText(en.amountReceived), '150')
      await userEvent.click(screen.getByRole('button', { name: en.review }))
      await screen.findByText(en.expenseMethodRequired)
      await userEvent.click(screen.getByRole('radio', { name: en.methodUpi }))
      expect(screen.queryByText(en.expenseMethodRequired)).toBeNull()
      await userEvent.click(screen.getByRole('button', { name: en.review }))
      await screen.findByTestId('repayment-preview')
      const sent = api.to('POST /ledger/repayments/preview')
      expect(sent).toHaveLength(1)
      expect(sent[0].body).toMatchObject({ amount_paise: 15_000, method: 'upi' })
    })
  })
})
