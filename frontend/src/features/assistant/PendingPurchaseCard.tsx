import type { AssistantPendingPurchase } from '../../api/types.ts'
import { Button, Card, Money, Row } from '../../components/ui.tsx'
import { useI18n } from '../../i18n/useI18n.ts'
import { formatQuantity } from '../../lib/quantity.ts'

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
    <Card className="border-orange-300 dark:border-orange-800">
      <h3 className="mb-2 font-semibold">{t.checkPurchase}</h3>
      <dl data-testid="assistant-purchase-preview">
        {preview.supplier_name && <Row label={t.supplier}>{preview.supplier_name}</Row>}
        {preview.lines.map((item) => (
          <Row key={item.product.id} label={t.purchaseItem}>
            {item.product.name} {formatQuantity(item.quantity_milli)} {item.product.unit}
            {item.stock_after_milli !== null && (
              <span className="block text-xs font-normal text-stone-500">
                {t.stockAfter}: {formatQuantity(item.stock_after_milli)} {item.product.unit}
              </span>
            )}
          </Row>
        ))}
        <Row label={t.purchaseTotal}>
          <Money paise={preview.total_paise} />
        </Row>
        <Row label={t.amountPaid}>
          <Money paise={preview.paid_paise} />
          {preview.paid_method && (
            <span className="block text-xs font-normal text-stone-500">
              {preview.paid_method === 'upi' ? t.methodUpi : t.methodCash}
            </span>
          )}
        </Row>
        <Row label={t.outstanding} strong>
          <Money paise={preview.outstanding_paise} />
        </Row>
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
