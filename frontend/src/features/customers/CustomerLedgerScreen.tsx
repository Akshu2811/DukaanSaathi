import { getCustomer, getCustomerLedger } from '../../api/client.ts'
import { Card, ErrorBanner, Loading, Money } from '../../components/ui.tsx'
import { useApi } from '../../hooks/useApi.ts'
import { useI18n } from '../../i18n/useI18n.ts'
import { href } from '../../router.ts'
import { TransactionRow } from '../ledger/TransactionRow.tsx'
import { CustomerDetails } from './CustomerDetails.tsx'

export function CustomerLedgerScreen({ customerId }: { customerId: number }) {
  const { t } = useI18n()
  const ledger = useApi((signal) => getCustomerLedger(customerId, signal), String(customerId))
  const customer = useApi((signal) => getCustomer(customerId, signal), String(customerId))

  const reload = () => {
    ledger.reload()
    customer.reload()
  }

  if (ledger.error || customer.error) return <ErrorBanner error={ledger.error ?? customer.error} />
  if (!ledger.data || !customer.data) return <Loading />

  const c = customer.data
  return (
    <div className="flex max-w-3xl flex-col gap-4">
      <Card>
        <p className="text-sm text-muted">{t.ledger}</p>
        <h2 className="text-xl font-bold">{c.full_name}</h2>
        <p className="text-muted">
          {c.code} · {c.mobile ?? t.noMobile}
        </p>
        <div className="mt-4 flex items-baseline justify-between">
          <span className="text-muted">{t.balance}</span>
          <span data-testid="ledger-balance">
            <Money
              paise={ledger.data.balance_paise}
              className={`text-3xl font-bold ${ledger.data.balance_paise > 0 ? 'text-brand-fg' : ''}`}
            />
          </span>
        </div>
        <div className="mt-4 grid grid-cols-2 gap-3">
          <a
            href={href(`/sale?customer=${c.id}`)}
            className="flex min-h-12 items-center justify-center rounded-xl bg-brand px-3 text-center font-semibold text-on-solid"
          >
            {t.recordSale}
          </a>
          <a
            href={href(`/repayment?customer=${c.id}`)}
            className="flex min-h-12 items-center justify-center rounded-xl border border-line px-3 text-center font-semibold"
          >
            {t.recordRepayment}
          </a>
        </div>
      </Card>
      <CustomerDetails customer={c} onChanged={reload} />
      <Card>
        {ledger.data.entries.length === 0 ? (
          <p className="py-6 text-center text-muted">{t.noTransactions}</p>
        ) : (
          <ul className="divide-y divide-line">
            {ledger.data.entries.map((entry) => (
              <TransactionRow key={entry.id} tx={entry} balanceAfter={entry.balance_after_paise} onChanged={reload} />
            ))}
          </ul>
        )}
      </Card>
    </div>
  )
}
