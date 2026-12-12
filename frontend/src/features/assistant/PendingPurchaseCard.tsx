import type { AssistantPendingPurchase } from '../../api/types.ts'
import { Money, Row } from '../../components/ui.tsx'
import { useI18n } from '../../i18n/useI18n.ts'
import { formatQuantity } from '../../lib/quantity.ts'
import { ReviewCard } from './ReviewCard.tsx'

interface Props {
  action: AssistantPendingPurchase
  busy: boolean
  onConfirm: () => void
  onCancel: () => void
}

/**
 * Round 3: a purchase proposed in the chat, exactly as the backend will save it (its preview,
 * planned by the purchases service). Nothing is saved until Confirm (or a typed "yes").
 */
export function PendingPurchaseCard({ action, busy, onConfirm, onCancel }: Props) {
  const { t } = useI18n()
  const { preview } = action
  return (
    <ReviewCard
      title={t.checkPurchase}
      notes={preview.paid_method === 'upi' ? <p>{t.upiNotVerified}</p> : null}
      busy={busy}
      onConfirm={onConfirm}
      onCancel={onCancel}
    >
      <dl data-testid="assistant-purchase-preview">
        <Row label={t.purchaseTotal} tone="amount">
          <Money paise={preview.total_paise} />
        </Row>
        {preview.supplier_name && <Row label={t.supplier}>{preview.supplier_name}</Row>}
        {preview.lines.map((item) => (
          <Row key={item.product.id} label={t.purchaseItem}>
            {item.product.name} {formatQuantity(item.quantity_milli)} {item.product.unit}
            {item.stock_after_milli !== null && (
              <span className="block text-xs font-normal text-muted">
                {t.stockAfter}: {formatQuantity(item.stock_after_milli)} {item.product.unit}
              </span>
            )}
          </Row>
        ))}
        <Row label={t.amountPaid}>
          <Money paise={preview.paid_paise} />
          {preview.paid_method && (
            <span className="block text-xs font-normal text-muted">
              {preview.paid_method === 'upi' ? t.methodUpi : t.methodCash}
            </span>
          )}
        </Row>
        <Row label={t.outstanding} tone="result">
          <Money paise={preview.outstanding_paise} />
        </Row>
      </dl>
    </ReviewCard>
  )
}
