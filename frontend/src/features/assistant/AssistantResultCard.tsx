import type { AssistantHistoryItem, AssistantResult, AssistantStockItem, CustomerBrief } from '../../api/types.ts'
import { Card, Money, Row } from '../../components/ui.tsx'
import { formatPaise } from '../../lib/money.ts'
import { formatQuantity } from '../../lib/quantity.ts'
import { useI18n } from '../../i18n/useI18n.ts'

/** "2026-11-28" → "28/11/2026", the same format as the chat message. */
function day(iso: string): string {
  const [y, m, d] = iso.split('-')
  return `${d}/${m}/${y}`
}

function CustomerLine({ customer }: { customer: CustomerBrief }) {
  const { t } = useI18n()
  return (
    <p className="text-sm text-stone-600 dark:text-stone-400">
      {customer.full_name} · {customer.code} · {customer.mobile ?? t.noMobile}
    </p>
  )
}

function HistoryRow({ item }: { item: AssistantHistoryItem }) {
  const { t } = useI18n()
  const label =
    item.kind === 'sale' ? t.kindSale : item.kind === 'repayment' ? t.kindRepayment : t.reversalOf(item.reverses_id ?? 0)
  const amount = item.kind === 'sale' ? item.total_paise : item.kind === 'repayment' ? item.repayment_paise : item.balance_delta_paise
  return (
    <li className="flex items-start justify-between gap-3 py-2">
      <div className="min-w-0">
        <p className="font-medium">
          {label} <Money paise={amount} />
          {item.reversed_by_id !== null && (
            <span className="ml-2 rounded bg-stone-200 px-1.5 text-xs dark:bg-stone-700">{t.reversed}</span>
          )}
        </p>
        <p className="text-xs text-stone-500">
          {day(item.business_date)}
          {item.kind === 'sale' &&
            ` · ${t.cash} ${formatPaise(item.cash_paise)}` +
              (item.upi_paise ? ` · ${t.upi} ${formatPaise(item.upi_paise)}` : '') +
              ` · ${t.credit} ${formatPaise(item.credit_paise)}`}
          {item.kind === 'repayment' && ` · ${item.repayment_method === 'upi' ? t.methodUpi : t.methodCash}`}
        </p>
      </div>
      <div className="shrink-0 text-right text-sm">
        <span className="block text-xs text-stone-500">{t.balance}</span>
        <Money paise={item.balance_after_paise} />
      </div>
    </li>
  )
}

function StockRow({ item }: { item: AssistantStockItem }) {
  const { t } = useI18n()
  const warn = item.stock_status === 'low' || item.stock_status === 'out'
  return (
    <li className="flex items-center justify-between gap-3 py-2">
      <div className="min-w-0">
        <p className="font-medium">{item.name}</p>
        <p className="text-xs text-stone-500">{item.code}</p>
      </div>
      <div className="shrink-0 text-right">
        {item.stock_milli !== null && (
          <span className="block font-semibold">
            {formatQuantity(item.stock_milli)} {item.unit}
          </span>
        )}
        <span className={`text-xs ${warn ? 'font-semibold text-amber-700 dark:text-amber-400' : 'text-stone-500'}`}>
          {t.stockStatus[item.stock_status]}
        </span>
      </div>
    </li>
  )
}

function StockList({ items, total }: { items: AssistantStockItem[]; total: number }) {
  const { t } = useI18n()
  return (
    <>
      {total > items.length && <p className="mt-2 text-xs text-stone-500">{t.stockShown(items.length, total)}</p>}
      <ol className="divide-y divide-stone-200 dark:divide-stone-800" data-testid="assistant-stock">
        {items.map((item) => (
          <StockRow key={item.id} item={item} />
        ))}
      </ol>
    </>
  )
}

/**
 * A read-only answer (balance, history, today's summary, stock). Every number comes from the backend's
 * response; the screen calculates nothing.
 */
export function AssistantResultCard({ result }: { result: AssistantResult }) {
  return (
    <div data-testid="assistant-result">
      <ResultBody result={result} />
    </div>
  )
}

function ResultBody({ result }: { result: AssistantResult }) {
  const { t } = useI18n()

  if (result.type === 'balance') {
    return (
      <Card>
        <h3 className="font-semibold">{t.resultBalance}</h3>
        <CustomerLine customer={result.customer} />
        <p className="mt-2 text-2xl font-bold">
          {result.balance_paise > 0 ? t.owes(formatPaise(result.balance_paise)) : t.noBalance}
        </p>
      </Card>
    )
  }

  if (result.type === 'history') {
    return (
      <Card>
        <h3 className="font-semibold">{t.historyTitle}</h3>
        <CustomerLine customer={result.customer} />
        <dl className="mt-2">
          <Row label={t.balance} strong>
            <Money paise={result.balance_paise} />
          </Row>
        </dl>
        {result.transactions.length === 0 ? (
          <p className="mt-2 text-sm text-stone-500">{t.noTransactions}</p>
        ) : (
          <>
            {result.total_count > result.transactions.length && (
              <p className="mt-2 text-xs text-stone-500">
                {t.historyLatest(result.transactions.length, result.total_count)}
              </p>
            )}
            <ol className="divide-y divide-stone-200 dark:divide-stone-800" data-testid="assistant-history">
              {result.transactions.map((item) => (
                <HistoryRow key={item.id} item={item} />
              ))}
            </ol>
          </>
        )}
      </Card>
    )
  }

  if (result.type === 'low_stock') {
    return (
      <Card>
        <h3 className="font-semibold">{t.lowStockTitle}</h3>
        {result.products.length === 0 ? (
          <p className="mt-2 text-sm text-stone-500">{t.stockNoneLow}</p>
        ) : (
          <StockList items={result.products} total={result.total_count} />
        )}
      </Card>
    )
  }

  if (result.type === 'stock') {
    return (
      <Card>
        <h3 className="font-semibold">{t.stockTitle}</h3>
        {result.products.length > 0 ? (
          <StockList items={result.products} total={result.total_count} />
        ) : (
          <p className="mt-2 text-sm text-stone-500">{result.query === null ? t.stockNoneTracked : t.stockNoMatch}</p>
        )}
        {result.suggestions.length > 0 && (
          <p className="mt-2 text-sm text-stone-600 dark:text-stone-400">
            {t.stockSuggestions} {result.suggestions.map((s) => s.name).join(', ')}
          </p>
        )}
      </Card>
    )
  }

  return (
    <Card>
      <h3 className="mb-2 font-semibold">{t.summaryTitle(day(result.date))}</h3>
      <dl>
        <Row label={`${t.netSales} (${t.saleCount(result.sale_count)})`} strong>
          <Money paise={result.sales_paise} />
        </Row>
        <Row label={t.cashSales}>
          <Money paise={result.cash_sales_paise} />
        </Row>
        <Row label={t.upiSales}>
          <Money paise={result.upi_sales_paise ?? 0} />
        </Row>
        <Row label={t.creditGiven}>
          <Money paise={result.credit_given_paise} />
        </Row>
        <Row label={t.repaymentsCollected}>
          <Money paise={result.repayments_paise} />
        </Row>
        <Row label={t.totalCashCollected} strong>
          <Money paise={result.cash_collected_paise} />
        </Row>
        <Row label={t.upiCollected} strong>
          <Money paise={result.upi_collected_paise ?? 0} />
        </Row>
        <Row label={t.totalCollected} strong>
          <Money paise={result.total_collected_paise ?? result.cash_collected_paise} />
        </Row>
        <Row label={t.currentOutstanding}>
          <Money paise={result.current_outstanding_paise} />
        </Row>
      </dl>
      <p className="mt-2 text-xs text-stone-500">{t.cashCollectedNote}</p>
      {result.reversal_count > 0 && <p className="text-xs text-stone-500">{t.reversalCount(result.reversal_count)}</p>}
    </Card>
  )
}
