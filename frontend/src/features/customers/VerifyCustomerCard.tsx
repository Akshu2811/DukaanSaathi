import type { Customer } from '../../api/types.ts'
import { Button, Card } from '../../components/ui.tsx'
import { useI18n } from '../../i18n/useI18n.ts'

interface Props {
  customer: Customer
  onVerified: () => void
  busy: boolean
}

/**
 * Shown when the backend blocks a transaction (CUSTOMER_VERIFICATION_REQUIRED) because
 * another customer has the same full name. Nothing is saved until the shopkeeper confirms.
 */
export function VerifyCustomerCard({ customer, onVerified, busy }: Props) {
  const { t } = useI18n()
  return (
    <Card className="border-amber-400 dark:border-amber-700">
      <h3 className="mb-1 font-semibold">{t.verifyTitle}</h3>
      <p className="mb-3 text-sm text-stone-600 dark:text-stone-400">{t.verifyText}</p>
      <div className="mb-3 rounded-xl bg-stone-100 p-3 dark:bg-stone-800" data-testid="verify-customer">
        <p className="text-lg font-semibold">{customer.full_name}</p>
        <p className="text-stone-600 dark:text-stone-400">
          {customer.code} · {customer.mobile ?? t.noMobile}
        </p>
      </div>
      <Button className="w-full" onClick={onVerified} disabled={busy}>
        {t.verifyConfirm}
      </Button>
    </Card>
  )
}
