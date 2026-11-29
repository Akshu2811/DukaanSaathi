import { screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import type { AssistantPendingAction } from '../../api/types.ts'
import { en, renderWithI18n } from '../../test/helpers.tsx'
import { PendingActionCard } from './PendingActionCard.tsx'

describe('PendingActionCard evidence (2D)', () => {
  it('labels a role the LLM understood, distinctly from cue words and calculations', () => {
    const action: AssistantPendingAction = {
      id: 1,
      kind: 'sale',
      status: 'pending',
      preview: {
        customer: { id: 1, code: 'C-0001', full_name: 'Ramesh Kumar', mobile: null },
        total_paise: 50_000,
        cash_paise: 20_000,
        upi_paise: 0,
        credit_paise: 30_000,
        balance_before_paise: 0,
        balance_after_paise: 30_000,
      },
      evidence: {
        total: { paise: 50_000, source: 'model', text: '500' },
        cash: { paise: 20_000, source: 'answer', text: '200; cash' },
        upi: { paise: 0, source: 'derived', text: 'not mentioned' },
        credit: { paise: 30_000, source: 'derived', text: 'total − cash − UPI' },
      },
      expires_at: '2026-11-28T06:10:00Z',
    }
    renderWithI18n(<PendingActionCard action={action} busy={false} onConfirm={() => {}} onCancel={() => {}} />)
    expect(screen.getByText(en.understoodFrom('500'))).toBeTruthy()
    expect(screen.getByText(en.yourAnswer('200; cash'))).toBeTruthy()
  })
})
