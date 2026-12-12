import type { AmountEvidence, AssistantPendingAction } from '../../api/types.ts'
import { Button, Card, Money, Row } from '../../components/ui.tsx'
import { useI18n } from '../../i18n/useI18n.ts'
import { formatQuantity } from '../../lib/quantity.ts'

interface Props {
  action: AssistantPendingAction
  busy: boolean
  onConfirm: () => void
  onCancel: () => void
}

/**
 * The sale or payment exactly as it will be saved, with where each amount came from.
 * Nothing is saved until Confirm (or a typed "yes") reaches the backend.
 */
export function PendingActionCard({ action, busy, onConfirm, onCancel }: Props) {
  const { t } = useI18n()

  const source = (e: AmountEvidence) =>
    e.source === 'derived'
      ? t.calculated
      : e.source === 'answer'
        ? t.yourAnswer(e.text)
        : e.source === 'model'
          ? t.understoodFrom(e.text)
          : t.fromWords(e.text)

  const line = (label: string, e: AmountEvidence, strong = false) => (
    <Row label={label} strong={strong}>
      <Money paise={e.paise} />
      <span className="block text-xs font-normal text-stone-500">{source(e)}</span>
    </Row>
  )

  const { preview } = action
  const customer = preview.customer
  const hasUpi = action.kind === 'sale' ? (action.preview.upi_paise ?? 0) > 0 : action.preview.method === 'upi'
  return (
    <Card className="border-orange-300 dark:border-orange-800">
      <h3 className="mb-2 font-semibold">{action.kind === 'sale' ? t.checkSale : t.checkPayment}</h3>
      <dl data-testid="assistant-preview">
        <Row label={t.customer}>{customer ? `${customer.full_name} (${customer.code})` : t.walkInCustomer}</Row>
        {action.kind === 'sale' ? (
          <>
            {line(t.total, action.evidence.total)}
            {line(t.cashPaid, action.evidence.cash)}
            {action.evidence.upi && line(t.upiPaid, action.evidence.upi)}
            {line(t.credit, action.evidence.credit, true)}
            {(action.preview.lines ?? []).map((item) => (
              <Row key={item.product.id} label={t.purchaseItem}>
                {item.product.name} {formatQuantity(item.quantity_milli)} {item.product.unit}
                {item.stock_after_milli !== null && (
                  <span className="block text-xs font-normal text-stone-500">
                    {t.stockAfter}: {formatQuantity(item.stock_after_milli)} {item.product.unit}
                  </span>
                )}
              </Row>
            ))}
          </>
        ) : (
          line(action.preview.method === 'upi' ? t.receivedByUpi : t.receivedInCash, action.evidence.repayment, true)
        )}
        {preview.balance_before_paise !== null && preview.balance_after_paise !== null && (
          <>
            <Row label={t.balanceBefore}>
              <Money paise={preview.balance_before_paise} />
            </Row>
            <Row label={t.balanceAfter} strong>
              <Money paise={preview.balance_after_paise} />
            </Row>
          </>
        )}
      </dl>
      {hasUpi && <p className="mt-2 text-sm text-stone-500">{t.upiNotVerified}</p>}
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
