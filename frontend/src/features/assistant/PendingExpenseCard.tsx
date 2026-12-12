import type { AssistantPendingExpense } from '../../api/types.ts'
import { Money, Row } from '../../components/ui.tsx'
import { useI18n } from '../../i18n/useI18n.ts'
import { categoryLabel } from '../../lib/expenses.ts'
import { ReviewCard } from './ReviewCard.tsx'

interface Props {
  action: AssistantPendingExpense
  busy: boolean
  onConfirm: () => void
  onCancel: () => void
}

/**
 * Round 3 Module 3: an expense proposed in the chat, exactly as the backend will save it. Nothing
 * is saved until Confirm (or a typed "yes").
 */
export function PendingExpenseCard({ action, busy, onConfirm, onCancel }: Props) {
  const { t } = useI18n()
  const { preview } = action
  return (
    <ReviewCard
      title={t.checkExpense}
      notes={preview.paid_method === 'upi' ? <p>{t.upiNotVerified}</p> : null}
      busy={busy}
      onConfirm={onConfirm}
      onCancel={onCancel}
    >
      <dl data-testid="assistant-expense-preview">
        <Row label={t.amountPaid} tone="amount">
          <Money paise={preview.amount_paise} />
          <span className="block text-xs font-normal tracking-normal text-muted">
            {preview.paid_method === 'upi' ? t.methodUpi : t.methodCash}
          </span>
        </Row>
        <Row label={t.expenseCategory}>{categoryLabel(t, preview.category)}</Row>
        <Row label={t.expenseDate}>{preview.spent_on}</Row>
      </dl>
    </ReviewCard>
  )
}
