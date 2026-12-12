import { screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import type { AssistantPendingAction } from '../../api/types.ts'
import { en, renderWithI18n } from '../../test/helpers.tsx'
import { PendingActionCard } from './PendingActionCard.tsx'

function saleAction(lines?: NonNullable<Extract<AssistantPendingAction, { kind: 'sale' }>['preview']['lines']>): AssistantPendingAction {
  return {
    id: 1,
    kind: 'sale',
    status: 'pending',
    preview: {
      customer: null,
      total_paise: 12_000,
      cash_paise: 12_000,
      upi_paise: 0,
      credit_paise: 0,
      balance_before_paise: null,
      balance_after_paise: null,
      ...(lines ? { lines } : {}),
    },
    evidence: {
      total: { paise: 12_000, source: 'explicit', text: '120' },
      cash: { paise: 12_000, source: 'explicit', text: 'cash 120' },
      credit: { paise: 0, source: 'derived', text: 'total − cash − UPI' },
    },
    expires_at: '2026-11-28T06:10:00Z',
  }
}

describe('PendingActionCard product lines (Round 3 Module 2)', () => {
  it('shows the product, quantity and the stock the server computed', () => {
    const product = { id: 3, code: 'P-0003', name: 'Rice', unit: 'kg' }
    renderWithI18n(
      <PendingActionCard
        action={saleAction([{ product, quantity_milli: 2_500, line_total_paise: 12_000, track_stock: true, stock_before_milli: 10_000, stock_after_milli: 7_500 }])}
        busy={false}
        onConfirm={() => {}}
        onCancel={() => {}}
      />,
    )
    expect(screen.getByText(/Rice 2\.5 kg/)).toBeTruthy()
    expect(screen.getByText(`${en.stockAfter}: 7.5 kg`)).toBeTruthy()
  })

  it('shows no item row for a Round 2 sale', () => {
    renderWithI18n(<PendingActionCard action={saleAction()} busy={false} onConfirm={() => {}} onCancel={() => {}} />)
    expect(screen.queryByText(en.purchaseItem)).toBeNull()
  })
})
