import type { AmountEvidence, AssistantPendingAction } from '../../api/types.ts'
import { Money, Row } from '../../components/ui.tsx'
import { useI18n } from '../../i18n/useI18n.ts'
import { formatQuantity } from '../../lib/quantity.ts'
import { ReviewCard } from './ReviewCard.tsx'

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

  const line = (label: string, e: AmountEvidence, strong = false, tone?: 'amount') => (
    <Row label={label} strong={strong} tone={tone}>
      <Money paise={e.paise} />
      <span className="block text-xs font-normal tracking-normal text-muted">{source(e)}</span>
    </Row>
  )

  const { preview } = action
  const customer = preview.customer
  const hasUpi = action.kind === 'sale' ? (action.preview.upi_paise ?? 0) > 0 : action.preview.method === 'upi'
  return (
    <ReviewCard
      title={action.kind === 'sale' ? t.checkSale : t.checkPayment}
      notes={hasUpi ? <p>{t.upiNotVerified}</p> : null}
      busy={busy}
      onConfirm={onConfirm}
      onCancel={onCancel}
    >
      <dl data-testid="assistant-preview">
        {/* The amount the card is about leads; every other figure keeps its row and its source. */}
        {action.kind === 'sale'
          ? line(t.total, action.evidence.total, false, 'amount')
          : line(action.preview.method === 'upi' ? t.receivedByUpi : t.receivedInCash, action.evidence.repayment, false, 'amount')}
        <Row label={t.customer}>{customer ? `${customer.full_name} (${customer.code})` : t.walkInCustomer}</Row>
        {action.kind === 'sale' ? (
          <>
            {line(t.cashPaid, action.evidence.cash)}
            {action.evidence.upi && line(t.upiPaid, action.evidence.upi)}
            {line(t.credit, action.evidence.credit, true)}
            {(action.preview.lines ?? []).map((item) => (
              <Row key={item.product.id} label={t.purchaseItem}>
                {item.product.name} {formatQuantity(item.quantity_milli)} {item.product.unit}
                {item.stock_after_milli !== null && (
                  <span className="block text-xs font-normal text-muted">
                    {t.stockAfter}: {formatQuantity(item.stock_after_milli)} {item.product.unit}
                  </span>
                )}
              </Row>
            ))}
          </>
        ) : null}
        {preview.balance_before_paise !== null && preview.balance_after_paise !== null && (
          <>
            <Row label={t.balanceBefore}>
              <Money paise={preview.balance_before_paise} />
            </Row>
            <Row label={t.balanceAfter} tone="result">
              <Money paise={preview.balance_after_paise} />
            </Row>
          </>
        )}
      </dl>
    </ReviewCard>
  )
}
