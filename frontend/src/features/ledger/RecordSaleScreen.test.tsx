import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import type { Transaction } from '../../api/types.ts'
import { apiError, en, makeCustomer, mockApi, renderWithI18n, identifyReply } from '../../test/helpers.tsx'
import { RecordSaleScreen } from './RecordSaleScreen.tsx'

const ramesh = makeCustomer({ id: 1 })
const brief = { id: 1, code: 'C-0001', full_name: 'Ramesh Kumar', mobile: null }

function saleTx(overrides: Partial<Transaction> = {}): Transaction {
  return {
    id: 10,
    kind: 'sale',
    customer: brief,
    total_paise: 50_000,
    cash_paise: 20_000,
    upi_paise: 0,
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

const preview = {
  customer: brief,
  total_paise: 50_000,
  cash_paise: 20_000,
  upi_paise: 0,
  credit_paise: 30_000,
  note: null,
  balance_before_paise: 10_000,
  balance_after_paise: 40_000,
}

async function selectRamesh() {
  await userEvent.type(screen.getByLabelText(en.enterFirstName), 'Ramesh{Enter}')
  await screen.findByTestId('selected-customer')
}

describe('RecordSaleScreen', () => {
  it('records a partial cash and credit sale only after explicit confirmation', async () => {
    const api = mockApi({
      'POST /customers/identify': identifyReply({ status: 'matched', customer: ramesh, candidates: [], not_found_at: null }),
      'POST /ledger/sales/preview': { body: preview },
      'POST /ledger/sales': {
        status: 201,
        body: { transaction: saleTx(), customer_balance_paise: 40_000, replayed: false },
      },
    })
    renderWithI18n(<RecordSaleScreen />)
    await selectRamesh()

    await userEvent.type(screen.getByLabelText(en.totalAmount), '500')
    await userEvent.type(screen.getByLabelText(en.cashReceived), '200')
    await userEvent.click(screen.getByRole('button', { name: en.review }))

    // The preview request carries integer paise, and nothing is saved yet.
    expect(api.to('POST /ledger/sales/preview')[0].body).toEqual({
      customer_id: 1,
      total_paise: 50_000,
      cash_paise: 20_000,
      upi_paise: 0, // the UPI box was left empty (2U)
      note: null,
      identity_confirmed: false,
    })
    expect(api.to('POST /ledger/sales')).toHaveLength(0)

    // The credit and the new balance shown come from the server's preview.
    const card = await screen.findByTestId('sale-preview')
    expect(within(card).getByText('₹300')).toBeTruthy()
    expect(within(card).getByText('₹400')).toBeTruthy()

    await userEvent.click(screen.getByRole('button', { name: en.confirm }))

    const [commit] = api.to('POST /ledger/sales')
    expect(commit.body).toMatchObject({
      customer_id: 1,
      total_paise: 50_000,
      cash_paise: 20_000,
      note: null,
      confirmed: true,
    })
    expect((commit.body as { idempotency_key: string }).idempotency_key).toMatch(/^[0-9a-f]{32}$/)
    expect(await screen.findByText(en.saleSaved)).toBeTruthy()
    expect(screen.getByText(en.newBalance)).toBeTruthy()
  })

  it('blocks a walk-in sale that is not paid in full, before calling the API', async () => {
    const api = mockApi({})
    renderWithI18n(<RecordSaleScreen />)
    await userEvent.click(screen.getByLabelText(en.walkIn))
    await userEvent.type(screen.getByLabelText(en.totalAmount), '150')
    await userEvent.type(screen.getByLabelText(en.cashReceived), '50')
    expect(screen.getByTestId('sale-breakdown').textContent).toBe(en.breakdownWalkIn)
    expect(screen.getByRole('button', { name: en.review }).hasAttribute('disabled')).toBe(true)
    expect(api.calls).toHaveLength(0)
  })

  it('shows the server error and saves nothing', async () => {
    const api = mockApi({
      'POST /ledger/sales/preview': apiError(422, 'SALE_TOTAL_NOT_POSITIVE'),
    })
    renderWithI18n(<RecordSaleScreen />)
    await userEvent.click(screen.getByLabelText(en.walkIn))
    await userEvent.type(screen.getByLabelText(en.totalAmount), '0')
    await userEvent.click(screen.getByRole('button', { name: en.review }))

    expect((await screen.findByRole('alert')).textContent).toContain(en.errors.SALE_TOTAL_NOT_POSITIVE)
    expect(api.to('POST /ledger/sales/preview')[0].body).toMatchObject({ customer_id: null })
    expect(api.to('POST /ledger/sales')).toHaveLength(0)
  })

  it('validates amounts locally without calling the API', async () => {
    const api = mockApi({})
    renderWithI18n(<RecordSaleScreen />)
    await userEvent.click(screen.getByLabelText(en.walkIn))
    await userEvent.type(screen.getByLabelText(en.totalAmount), '12.345')
    await userEvent.type(screen.getByLabelText(en.cashReceived), 'abc')
    await userEvent.click(screen.getByRole('button', { name: en.review }))

    expect(screen.getAllByText(en.invalidAmount)).toHaveLength(2)
    expect(api.calls).toHaveLength(0)
  })

  it('requires a customer unless walk-in is chosen', async () => {
    const api = mockApi({})
    renderWithI18n(<RecordSaleScreen />)
    await userEvent.type(screen.getByLabelText(en.totalAmount), '100')
    await userEvent.type(screen.getByLabelText(en.cashReceived), '0')
    await userEvent.click(screen.getByRole('button', { name: en.review }))
    expect(screen.getByText(en.selectCustomerFirst)).toBeTruthy()
    expect(api.calls).toHaveLength(0)
  })

  it('discards the preview when an amount changes after review', async () => {
    mockApi({
      'POST /customers/identify': identifyReply({ status: 'matched', customer: ramesh, candidates: [], not_found_at: null }),
      'POST /ledger/sales/preview': { body: preview },
    })
    renderWithI18n(<RecordSaleScreen />)
    await selectRamesh()
    await userEvent.type(screen.getByLabelText(en.totalAmount), '500')
    await userEvent.type(screen.getByLabelText(en.cashReceived), '200')
    await userEvent.click(screen.getByRole('button', { name: en.review }))
    await screen.findByTestId('sale-preview')

    await userEvent.type(screen.getByLabelText(en.cashReceived), '0')
    expect(screen.queryByTestId('sale-preview')).toBeNull()
    expect(screen.queryByRole('button', { name: en.confirm })).toBeNull()
  })

  it('blocks a customer who shares a full name until the shopkeeper verifies them', async () => {
    const second = makeCustomer({ id: 2, mobile: '9876543210' })
    const api = mockApi({
      'POST /customers/identify': identifyReply({ status: 'matched', customer: second }),
      'POST /ledger/sales/preview': (body) =>
        (body as { identity_confirmed: boolean }).identity_confirmed
          ? { body: { ...preview, customer: { id: 2, code: 'C-0002', full_name: 'Ramesh Kumar', mobile: '9876543210' } } }
          : apiError(422, 'CUSTOMER_VERIFICATION_REQUIRED', { customer_id: 2, duplicate_customer_ids: [1] }),
      'POST /ledger/sales': {
        status: 201,
        body: { transaction: saleTx({ customer: { ...brief, id: 2 } }), customer_balance_paise: 30_000, replayed: false },
      },
    })
    renderWithI18n(<RecordSaleScreen />)
    await selectRamesh()
    await userEvent.type(screen.getByLabelText(en.totalAmount), '500')
    await userEvent.type(screen.getByLabelText(en.cashReceived), '200')
    await userEvent.click(screen.getByRole('button', { name: en.review }))

    // Blocked: a verification card with the code and mobile, no confirm button, nothing saved.
    const verify = await screen.findByTestId('verify-customer')
    expect(verify.textContent).toContain('C-0002')
    expect(verify.textContent).toContain('9876543210')
    expect(screen.queryByRole('button', { name: en.confirm })).toBeNull()
    expect(api.to('POST /ledger/sales')).toHaveLength(0)

    await userEvent.click(screen.getByRole('button', { name: en.verifyConfirm }))
    await screen.findByTestId('sale-preview')
    expect(api.to('POST /ledger/sales/preview')[1].body).toMatchObject({ customer_id: 2, identity_confirmed: true })

    await userEvent.click(screen.getByRole('button', { name: en.confirm }))
    expect(api.to('POST /ledger/sales')[0].body).toMatchObject({ customer_id: 2, identity_confirmed: true })
    expect(await screen.findByText(en.saleSaved)).toBeTruthy()
  })

  it('retries a failed save with the same idempotency key', async () => {
    let attempts = 0
    const api = mockApi({
      'POST /customers/identify': identifyReply({ status: 'matched', customer: ramesh, candidates: [], not_found_at: null }),
      'POST /ledger/sales/preview': { body: preview },
      'POST /ledger/sales': () =>
        ++attempts === 1
          ? apiError(409, 'TRANSACTION_CONFLICT')
          : { status: 201, body: { transaction: saleTx(), customer_balance_paise: 40_000, replayed: false } },
    })
    renderWithI18n(<RecordSaleScreen />)
    await selectRamesh()
    await userEvent.type(screen.getByLabelText(en.totalAmount), '500')
    await userEvent.type(screen.getByLabelText(en.cashReceived), '200')
    await userEvent.click(screen.getByRole('button', { name: en.review }))
    await userEvent.click(await screen.findByRole('button', { name: en.confirm }))
    expect(await screen.findByRole('alert')).toBeTruthy()
    await userEvent.click(screen.getByRole('button', { name: en.confirm }))
    await screen.findByText(en.saleSaved)

    const keys = api.to('POST /ledger/sales').map((c) => (c.body as { idempotency_key: string }).idempotency_key)
    expect(keys).toHaveLength(2)
    expect(keys[0]).toBe(keys[1])
  })
})
