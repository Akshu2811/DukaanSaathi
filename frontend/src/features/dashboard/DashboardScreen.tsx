import { getDailySummary, getOutstanding } from '../../api/client.ts'
import { Card, ErrorBanner, Loading, Money } from '../../components/ui.tsx'
import { useApi } from '../../hooks/useApi.ts'
import { useI18n } from '../../i18n/useI18n.ts'
import { formatDate } from '../../lib/format.ts'
import { href } from '../../router.ts'

function Stat({ label, paise, note }: { label: string; paise: number; note?: string }) {
  return (
    <div className="rounded-xl bg-stone-100 p-3 dark:bg-stone-800">
      <p className="text-sm text-stone-600 dark:text-stone-400">{label}</p>
      <Money paise={paise} className="text-xl font-bold" />
      {note && <p className="mt-1 text-xs text-stone-500">{note}</p>}
    </div>
  )
}

export function DashboardScreen() {
  const { t, locale } = useI18n()
  const summary = useApi((signal) => getDailySummary(signal), 'summary')
  const outstanding = useApi((signal) => getOutstanding(5, signal), 'outstanding')

  return (
    <div className="flex flex-col gap-4">
      <div className="grid grid-cols-2 gap-3">
        <a
          href={href('/sale')}
          className="flex min-h-14 items-center justify-center rounded-xl bg-orange-700 px-3 text-center font-semibold text-white"
        >
          {t.recordSale}
        </a>
        <a
          href={href('/repayment')}
          className="flex min-h-14 items-center justify-center rounded-xl bg-emerald-700 px-3 text-center font-semibold text-white"
        >
          {t.recordRepayment}
        </a>
        <a
          href={href('/expenses')}
          className="col-span-2 flex min-h-12 items-center justify-center rounded-xl border border-stone-300 px-3 text-center font-semibold dark:border-stone-700"
        >
          {t.expensesLink}
        </a>
      </div>

      <Card>
        <div className="mb-3 flex items-baseline justify-between">
          <h2 className="text-lg font-semibold">{t.today}</h2>
          {summary.data && <span className="text-sm text-stone-500">{formatDate(summary.data.date, locale)}</span>}
        </div>
        <ErrorBanner error={summary.error} />
        {summary.loading && !summary.data ? (
          <Loading />
        ) : summary.data ? (
          <div className="flex flex-col gap-4" data-testid="daily-summary">
            <section aria-label={t.salesSection}>
              <h3 className="mb-2 text-sm font-semibold text-stone-500 uppercase">{t.salesSection}</h3>
              <div className="grid grid-cols-2 gap-3">
                <div className="col-span-2">
                  <Stat label={t.totalSales} paise={summary.data.total_sales_paise} />
                </div>
                <Stat label={t.cashSales} paise={summary.data.cash_sales_paise} />
                <Stat label={t.upiSales} paise={summary.data.upi_sales_paise} />
                <div className="col-span-2">
                  <Stat label={t.creditGiven} paise={summary.data.credit_given_paise} />
                </div>
              </div>
            </section>

            <section aria-label={t.repaymentsCollected}>
              <div className="grid grid-cols-2 gap-3">
                <div className="col-span-2">
                  <Stat label={t.repaymentsCollected} paise={summary.data.repayments_paise} />
                </div>
                <Stat label={t.cashRepayments} paise={summary.data.cash_repayments_paise} />
                <Stat label={t.upiRepayments} paise={summary.data.upi_repayments_paise} />
              </div>
            </section>

            <section aria-label={t.reversalsSection} data-testid="reversals">
              <h3 className="mb-2 text-sm font-semibold text-stone-500 uppercase">{t.reversalsSection}</h3>
              {summary.data.reversal_count === 0 ? (
                <p className="text-sm text-stone-500">{t.noReversals}</p>
              ) : (
                <div className="grid grid-cols-2 gap-3">
                  <Stat
                    label={t.reversedSales}
                    paise={summary.data.reversed_sales_paise}
                    note={t.reversalCount(summary.data.reversal_count)}
                  />
                  <Stat label={t.reversedRepayments} paise={summary.data.reversed_repayments_paise} />
                </div>
              )}
            </section>

            <div className="grid grid-cols-2 gap-3">
              <div className="col-span-2">
                <Stat label={t.netSales} paise={summary.data.net_sales_paise} />
              </div>
              <Stat
                label={t.totalCashCollected}
                paise={summary.data.cash_collected_paise}
                note={t.cashCollectedNote}
              />
              <Stat label={t.upiCollected} paise={summary.data.upi_collected_paise} note={t.upiCollectedNote} />
              <div className="col-span-2">
                <Stat label={t.totalCollected} paise={summary.data.total_collected_paise} />
              </div>
              <div className="col-span-2">
                <Stat
                  label={t.currentOutstanding}
                  paise={summary.data.current_outstanding_paise}
                  note={t.customersOwing(summary.data.customers_with_outstanding)}
                />
              </div>
            </div>
          </div>
        ) : null}
      </Card>

      <Card>
        <h2 className="mb-2 text-lg font-semibold">{t.topOutstanding}</h2>
        <ErrorBanner error={outstanding.error} />
        {outstanding.data && outstanding.data.length === 0 && (
          <p className="text-stone-500">{t.nothingOutstanding}</p>
        )}
        <ul className="divide-y divide-stone-100 dark:divide-stone-800">
          {outstanding.data?.map(({ customer, balance_paise }) => (
            <li key={customer.id}>
              <a
                href={href(`/customers/${customer.id}`)}
                className="flex min-h-12 items-center justify-between gap-3 py-2"
              >
                <span>
                  <span className="font-medium">{customer.full_name}</span>
                  <span className="ml-2 text-sm text-stone-500">{customer.code}</span>
                </span>
                <Money paise={balance_paise} className="font-semibold text-orange-700 dark:text-orange-400" />
              </a>
            </li>
          ))}
        </ul>
      </Card>
    </div>
  )
}
