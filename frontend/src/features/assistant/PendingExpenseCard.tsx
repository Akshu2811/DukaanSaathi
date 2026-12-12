import type { AssistantPendingExpense } from '../../api/types.ts'
import { Button, Card, Money, Row } from '../../components/ui.tsx'
import { useI18n } from '../../i18n/useI18n.ts'
import { categoryLabel } from '../../lib/expenses.ts'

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
    <Card className="border-orange-300 dark:border-orange-800">
      <h3 className="mb-2 font-semibold">{t.checkExpense}</h3>
      <dl data-testid="assistant-expense-preview">
        <Row label={t.expenseCategory}>{categoryLabel(t, preview.category)}</Row>
        <Row label={t.amountPaid} strong>
          <Money paise={preview.amount_paise} />
          <span className="block text-xs font-normal text-stone-500">
            {preview.paid_method === 'upi' ? t.methodUpi : t.methodCash}
          </span>
        </Row>
        <Row label={t.expenseDate}>{preview.spent_on}</Row>
      </dl>
      {preview.paid_method === 'upi' && <p className="mt-2 text-sm text-stone-500">{t.upiNotVerified}</p>}
      <p className="mt-2 text-sm text-stone-500">{t.notSavedYet}</p>
      <div className="mt-3 flex gap-3">
        <Button variant="secondary" className="flex-1" onClick={onCancel} disabled={busy}>
          {t.cancel}
        </Button>
        <Button className="flex-1" onClick={onConfirm} disabled={busy}>
          {busy ? t.saving : t.confirm}
        </Button>
      </div>
    </Card>
  )
}
