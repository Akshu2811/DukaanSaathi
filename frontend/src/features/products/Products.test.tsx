import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it } from 'vitest'
import type { Product, StockMovement } from '../../api/types.ts'
import { apiError, en, mockApi, renderWithI18n } from '../../test/helpers.tsx'
import { ProductDetailScreen } from './ProductDetailScreen.tsx'
import { ProductFormScreen } from './ProductFormScreen.tsx'
import { ProductsScreen } from './ProductsScreen.tsx'
import { paiseToInput, parseCountToMilli } from './productText.ts'

const P = en.products

function product(overrides: Partial<Product> = {}): Product {
  return {
    id: 1, code: 'P-0001', name: 'Maggi', unit: 'packet', sku: null, category: null, whole_units_only: true,
    selling_price_paise: 1400, cost_price_paise: null, track_stock: true, low_stock_threshold_milli: 10_000,
    is_active: true, aliases: [], stock_milli: 44_000, stock_status: 'ok', ...overrides,
  }
}

function movement(overrides: Partial<StockMovement> = {}): StockMovement {
  return {
    id: 3, product_id: 1, kind: 'opening', quantity_delta_milli: 44_000, counted_milli: null, reason: null,
    reverses_id: null, reversed_by_id: null, stock_after_milli: 44_000, created_at: '2026-12-01T05:00:00Z', ...overrides,
  }
}

const brief = { id: 1, code: 'P-0001', name: 'Maggi', unit: 'packet' }
const history = (movements: StockMovement[]) => ({ body: { product: brief, stock_milli: 44_000, movements } })
const notEligible = apiError(409, 'SMARTSTOCK_NOT_ELIGIBLE')

beforeEach(() => {
  window.location.hash = '#/products'
})

describe('helpers', () => {
  it('parses counts (zero allowed) and formats paise without float math', () => {
    expect(parseCountToMilli('0')).toBe(0)
    expect(parseCountToMilli('2.5')).toBe(2500)
    expect(parseCountToMilli('-1')).toBeNull()
    expect(parseCountToMilli('1.2345')).toBeNull()
    expect(paiseToInput(1400)).toBe('14')
    expect(paiseToInput(1450)).toBe('14.50')
    expect(paiseToInput(null)).toBe('')
  })
})

describe('Products list', () => {
  it('shows the stock and status the backend sent', async () => {
    mockApi({
      'GET /products': {
        body: [product(), product({ id: 2, code: 'P-0002', name: 'Sugar', unit: 'kg', stock_milli: 2500, stock_status: 'low' })],
      },
    })
    renderWithI18n(<ProductsScreen />)
    const list = await screen.findByTestId('product-list')
    expect(within(list).getByText('Maggi')).toBeTruthy()
    expect(within(list).getByText('44 packet')).toBeTruthy()
    expect(within(list).getByText('2.5 kg')).toBeTruthy()
    expect(within(list).getByText(P.status.low)).toBeTruthy()
    expect(screen.getByRole('link', { name: P.add }).getAttribute('href')).toBe('#/products/new')
  })

  it('says so when there are no products, and searches through the API', async () => {
    const api = mockApi({ 'GET /products': { body: [] } })
    renderWithI18n(<ProductsScreen />)
    expect(await screen.findByText(P.none)).toBeTruthy()
    await userEvent.type(screen.getByLabelText(P.search), 'mag')
    await waitFor(() => expect(api.calls.some((c) => c.query === '?q=mag')).toBe(true))
    expect(await screen.findByText(P.noMatch)).toBeTruthy()
  })
})

describe('Add a product', () => {
  it('pre-selects no unit and saves nothing until the form is complete', async () => {
    const api = mockApi({ 'POST /products': { status: 201, body: product({ id: 9 }) } })
    renderWithI18n(<ProductFormScreen />)
    expect((screen.getByRole('combobox') as HTMLSelectElement).value).toBe('')
    await userEvent.click(screen.getByRole('button', { name: en.save }))
    expect(screen.getByText(P.nameRequired)).toBeTruthy()
    expect(screen.getByText(P.unitRequired)).toBeTruthy()
    expect(api.to('POST /products')).toHaveLength(0)
  })

  it('sends integer paise and thousandths, then opens the product', async () => {
    const api = mockApi({ 'POST /products': { status: 201, body: product({ id: 9 }) } })
    renderWithI18n(<ProductFormScreen />)
    await userEvent.type(screen.getByLabelText(P.name), 'Maggi')
    await userEvent.selectOptions(screen.getByRole('combobox'), 'packet')
    await userEvent.type(screen.getByLabelText(new RegExp(`^${P.sellingPrice.replace(/[()]/g, '\\$&')}`)), '14.50')
    await userEvent.type(screen.getByLabelText(new RegExp(`^${P.lowLevel}`)), '10')
    await userEvent.click(screen.getByRole('button', { name: en.save }))
    await waitFor(() => expect(api.to('POST /products')).toHaveLength(1))
    expect(api.to('POST /products')[0].body).toEqual({
      name: 'Maggi', unit: 'packet', selling_price_paise: 1450, cost_price_paise: null, track_stock: true,
      low_stock_threshold_milli: 10_000,
    })
    await waitFor(() => expect(window.location.hash).toBe('#/products/9'))
  })

  it('shows the backend refusal for a repeated name', async () => {
    mockApi({ 'POST /products': apiError(409, 'PRODUCT_NAME_EXISTS') })
    renderWithI18n(<ProductFormScreen />)
    await userEvent.type(screen.getByLabelText(P.name), 'Maggi')
    await userEvent.selectOptions(screen.getByRole('combobox'), 'packet')
    await userEvent.click(screen.getByRole('button', { name: en.save }))
    expect((await screen.findByRole('alert')).textContent).toContain(en.errors.PRODUCT_NAME_EXISTS)
  })
})

describe('Product page', () => {
  it('opening stock: preview first, saved only on confirm, with an idempotency key', async () => {
    const preview = {
      product: brief, kind: 'opening', delta_milli: 50_000, counted_milli: null, stock_before_milli: 0,
      stock_after_milli: 50_000, reason: null, reverses_id: null,
    }
    const api = mockApi({
      'GET /products/1': { body: product({ stock_milli: 0, stock_status: 'out' }) },
      'GET /products/1/movements': history([]),
      'GET /smartstock/products/1': notEligible,
      'POST /inventory/adjustments/preview': { body: preview },
      'POST /inventory/adjustments': { status: 201, body: { movement: movement(), stock_milli: 50_000, replayed: false } },
    })
    renderWithI18n(<ProductDetailScreen productId={1} />)
    expect(await screen.findByText(P.openingTitle)).toBeTruthy()
    await userEvent.type(screen.getByLabelText(new RegExp(`^${P.openingQty}`)), '50')
    await userEvent.click(screen.getByRole('button', { name: en.review }))
    const shown = await screen.findByTestId('stock-preview')
    expect(within(shown).getByText('+50 packet')).toBeTruthy()
    expect(api.to('POST /inventory/adjustments')).toHaveLength(0) // nothing saved by the preview

    await userEvent.click(screen.getByRole('button', { name: en.confirm }))
    await waitFor(() => expect(api.to('POST /inventory/adjustments')).toHaveLength(1))
    const sent = api.to('POST /inventory/adjustments')[0].body as Record<string, unknown>
    expect(sent).toMatchObject({ product_id: 1, kind: 'opening', quantity_milli: 50_000, confirmed: true })
    expect(String(sent.idempotency_key).length).toBeGreaterThanOrEqual(8)
  })

  it('a correction needs a reason, and cancel saves nothing', async () => {
    const api = mockApi({
      'GET /products/1': { body: product() },
      'GET /products/1/movements': history([movement()]),
      'GET /smartstock/products/1': notEligible,
      'POST /inventory/adjustments/preview': {
        body: {
          product: brief, kind: 'adjustment', delta_milli: -2000, counted_milli: 42_000, stock_before_milli: 44_000,
          stock_after_milli: 42_000, reason: 'damaged', reverses_id: null,
        },
      },
    })
    renderWithI18n(<ProductDetailScreen productId={1} />)
    expect(await screen.findByText(P.correctTitle)).toBeTruthy()
    await userEvent.type(screen.getByLabelText(new RegExp(`^${P.countedQty}`)), '42')
    await userEvent.click(screen.getByRole('button', { name: en.review }))
    expect(screen.getByText(P.reasonRequired)).toBeTruthy()
    expect(api.to('POST /inventory/adjustments/preview')).toHaveLength(0)

    await userEvent.type(screen.getByLabelText(P.reason), 'damaged')
    await userEvent.click(screen.getByRole('button', { name: en.review }))
    expect(within(await screen.findByTestId('stock-preview')).getByText('−2 packet')).toBeTruthy()
    expect(api.to('POST /inventory/adjustments/preview')[0].body).toEqual({
      product_id: 1, kind: 'adjustment', counted_milli: 42_000, reason: 'damaged',
    })
    await userEvent.click(screen.getByRole('button', { name: en.cancel }))
    expect(screen.queryByTestId('stock-preview')).toBeNull()
    expect(api.to('POST /inventory/adjustments')).toHaveLength(0)
  })

  it('offers undo only for opening and correction entries', async () => {
    mockApi({
      'GET /products/1': { body: product() },
      'GET /products/1/movements': history([
        movement({ id: 5, kind: 'sale', quantity_delta_milli: -6000, stock_after_milli: 44_000 }),
        movement({ id: 4, kind: 'adjustment', quantity_delta_milli: -1000, reason: 'damaged', reversed_by_id: 6 }),
        movement({ id: 3 }),
      ]),
      'GET /smartstock/products/1': notEligible,
    })
    renderWithI18n(<ProductDetailScreen productId={1} />)
    await screen.findByTestId('movement-list')
    const undo = (id: number) => within(screen.getByTestId(`movement-${id}`)).queryByRole('button', { name: P.undo })
    expect(undo(3)).toBeTruthy() // opening
    expect(undo(4)).toBeNull() // already undone
    expect(undo(5)).toBeNull() // a sale is reversed in History, not here
    expect(within(screen.getByTestId('movement-4')).getByText(P.undone)).toBeTruthy()
  })

  it('saves another name only after an explicit yes', async () => {
    const api = mockApi({
      'GET /products/1': { body: product() },
      'GET /products/1/movements': history([movement()]),
      'GET /smartstock/products/1': notEligible,
      'POST /products/1/aliases': { status: 201, body: { id: 1, alias: 'noodles', script: 'latin', language: 'en', created_at: 'x' } },
    })
    renderWithI18n(<ProductDetailScreen productId={1} />)
    await userEvent.type(await screen.findByLabelText(P.nameLabel), 'noodles')
    await userEvent.click(screen.getByRole('button', { name: P.nameAdd }))
    expect(screen.getByText(P.nameConfirm('noodles', 'Maggi'))).toBeTruthy()
    expect(api.to('POST /products/1/aliases')).toHaveLength(0)
    await userEvent.click(screen.getByRole('button', { name: P.yesSave }))
    await waitFor(() => expect(api.to('POST /products/1/aliases')).toHaveLength(1))
    expect(api.to('POST /products/1/aliases')[0].body).toEqual({ alias: 'noodles', confirmed: true })
  })

  it('shows the stock outlook in the backend’s own words, marked as an estimate', async () => {
    mockApi({
      'GET /products/1': { body: product() },
      'GET /products/1/movements': history([movement()]),
      'GET /smartstock/products/1': {
        body: {
          product_id: 1, code: 'P-0001', name: 'Maggi', unit: 'packet', stock_milli: 44_000, low_stock_threshold_milli: 10_000,
          stock_status: 'above_threshold',
          stockout: { state: 'estimated', days_remaining: 73, estimated_date: '2027-02-21', explanation: 'Estimate: lasts about 73 more day(s).' },
          reorder: { state: 'not_needed', quantity_milli: 0, explanation: 'Stock is above the low-stock threshold.' },
        },
      },
    })
    renderWithI18n(<ProductDetailScreen productId={1} />)
    expect(await screen.findByText('Estimate: lasts about 73 more day(s).')).toBeTruthy()
    expect(screen.getByText(P.estimate)).toBeTruthy()
  })

  it('removes a product only after asking', async () => {
    const api = mockApi({
      'GET /products/1': { body: product() },
      'GET /products/1/movements': history([movement()]),
      'GET /smartstock/products/1': notEligible,
      'PATCH /products/1': { body: product({ is_active: false }) },
    })
    renderWithI18n(<ProductDetailScreen productId={1} />)
    await userEvent.click(await screen.findByRole('button', { name: P.remove }))
    expect(screen.getByText(P.removeAsk)).toBeTruthy()
    expect(api.to('PATCH /products/1')).toHaveLength(0)
    await userEvent.click(screen.getByRole('button', { name: P.yesRemove }))
    await waitFor(() => expect(api.to('PATCH /products/1')[0]?.body).toEqual({ is_active: false }))
  })
})
