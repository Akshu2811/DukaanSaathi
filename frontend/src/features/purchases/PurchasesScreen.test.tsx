import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { apiError, en, mockApi, renderWithI18n } from '../../test/helpers.tsx'
import { PurchasesScreen } from './PurchasesScreen.tsx'

const rice = { id: 3, code: 'P-0003', name: 'Rice', unit: 'kg', is_active: true, track_stock: true, whole_units_only: false, stock_milli: 2_000 }
const preview = {
  supplier_name: 'Sharma Traders',
  purchased_on: '2026-11-28',
  total_paise: 50_000,
  paid_paise: 20_000,
  paid_method: 'cash',
  payment_status: 'partial',
  outstanding_paise: 30_000,
  note: null,
  lines: [{ product: rice, quantity_milli: 10_000, line_total_paise: 50_000, track_stock: true, stock_before_milli: 2_000, stock_after_milli: 12_000 }],
}
const saved = {
  purchase: { ...preview, id: 9, kind: 'purchase', reverses_id: null, reversed_by_id: null, reason: null, created_at: '2026-11-28T06:00:00Z',
    lines: [{ id: 1, product: rice, quantity_milli: 10_000, line_total_paise: 50_000, movement_id: 4 }] },
  replayed: false,
}
const base = { 'GET /products': { body: [rice] }, 'GET /purchases': { body: [] } }

async function fillRice() {
  await userEvent.selectOptions(await screen.findByLabelText(en.product), '3')
  await userEvent.type(screen.getByLabelText(en.quantity), '10')
  await userEvent.type(screen.getByLabelText(en.lineTotal), '500')
}

describe('PurchasesScreen', () => {
  it('previews from the server, saves only on confirm, with one idempotency key', async () => {
    const api = mockApi({ ...base, 'POST /purchases/preview': { body: preview }, 'POST /purchases': { status: 201, body: saved } })
    renderWithI18n(<PurchasesScreen />)
    await fillRice()
    await userEvent.type(screen.getByLabelText(`${en.supplier} (${en.optional})`), 'Sharma Traders')
    await userEvent.type(screen.getByLabelText(en.amountPaidNow), '200')
    await userEvent.click(screen.getByRole('radio', { name: en.methodCash }))
    await userEvent.click(screen.getByRole('button', { name: en.review }))

    const card = await screen.findByTestId('purchase-preview')
    expect(within(card).getByText(en.purchaseStatus_partial)).toBeTruthy()
    expect(within(card).getByText('₹300')).toBeTruthy() // outstanding, from the server
    expect(within(card).getByText(/12 kg/)).toBeTruthy()
    expect(api.to('POST /purchases')).toHaveLength(0)
    expect(api.to('POST /purchases/preview')[0].body).toEqual({
      lines: [{ product_id: 3, quantity_milli: 10_000, line_total_paise: 50_000 }],
      paid_paise: 20_000,
      paid_method: 'cash',
      supplier_name: 'Sharma Traders',
      purchased_on: null,
      note: null,
    })

    await userEvent.click(screen.getByRole('button', { name: en.confirm }))
    expect(await screen.findByText(en.purchaseSaved)).toBeTruthy()
    const body = api.to('POST /purchases')[0].body as Record<string, unknown>
    expect(body).toMatchObject({ confirmed: true, paid_paise: 20_000 })
    expect(typeof body.idempotency_key).toBe('string')
  })

  it('never assumes a payment method when something was paid', async () => {
    const api = mockApi(base)
    renderWithI18n(<PurchasesScreen />)
    await fillRice()
    await userEvent.type(screen.getByLabelText(en.amountPaidNow), '200')
    await userEvent.click(screen.getByRole('button', { name: en.review }))
    expect(await screen.findByText(en.paidMethodRequired)).toBeTruthy()
    expect(api.to('POST /purchases/preview')).toHaveLength(0)
  })

  it('sends an unpaid purchase with no method and rejects a bad quantity', async () => {
    const api = mockApi({ ...base, 'POST /purchases/preview': { body: { ...preview, paid_paise: 0, paid_method: null, payment_status: 'unpaid', outstanding_paise: 50_000 } } })
    renderWithI18n(<PurchasesScreen />)
    await userEvent.selectOptions(await screen.findByLabelText(en.product), '3')
    await userEvent.type(screen.getByLabelText(en.quantity), '1.2345')
    await userEvent.type(screen.getByLabelText(en.lineTotal), '500')
    await userEvent.click(screen.getByRole('button', { name: en.review }))
    expect(await screen.findByText(en.invalidQuantity)).toBeTruthy()
    expect(api.to('POST /purchases/preview')).toHaveLength(0)

    await userEvent.clear(screen.getByLabelText(en.quantity))
    await userEvent.type(screen.getByLabelText(en.quantity), '10')
    await userEvent.click(screen.getByRole('button', { name: en.review }))
    await screen.findByTestId('purchase-preview')
    expect(api.to('POST /purchases/preview')[0].body).toMatchObject({ paid_paise: 0, paid_method: null })
  })

  it('shows the backend error and saves nothing', async () => {
    const api = mockApi({ ...base, 'POST /purchases/preview': apiError(422, 'PURCHASE_DATE_IN_FUTURE') })
    renderWithI18n(<PurchasesScreen />)
    await fillRice()
    await userEvent.click(screen.getByRole('button', { name: en.review }))
    expect(await screen.findByText(en.errors.PURCHASE_DATE_IN_FUTURE)).toBeTruthy()
    expect(api.to('POST /purchases')).toHaveLength(0)
  })

  it('asks for products first when there are none', async () => {
    mockApi({ 'GET /products': { body: [] }, 'GET /purchases': { body: [] } })
    renderWithI18n(<PurchasesScreen />)
    expect(await screen.findByText(en.noProducts)).toBeTruthy()
  })
})
