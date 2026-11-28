import { useState } from 'react'
import { listTransactions } from '../../api/client.ts'
import type { Transaction, TransactionKind } from '../../api/types.ts'
import { Button, Card, ErrorBanner, Loading, ScreenTitle } from '../../components/ui.tsx'
import { useApi } from '../../hooks/useApi.ts'
import { useI18n } from '../../i18n/useI18n.ts'
import { TransactionRow } from './TransactionRow.tsx'

const PAGE_SIZE = 30

interface ExtraPages {
  kind: TransactionKind | undefined
  items: Transaction[]
  hasMore: boolean
}

export function HistoryScreen() {
  const { t } = useI18n()
  const [kind, setKind] = useState<TransactionKind | undefined>()
  const first = useApi((signal) => listTransactions({ kind, limit: PAGE_SIZE }, signal), kind ?? 'all')
  const [extra, setExtra] = useState<ExtraPages | null>(null)
  const [loadingMore, setLoadingMore] = useState(false)
  const [moreError, setMoreError] = useState<unknown>(null)

  // Pages loaded with "Load more" only belong to the filter they were loaded under.
  const extraForKind = extra?.kind === kind ? extra : null
  const items = [...(first.data ?? []), ...(extraForKind?.items ?? [])]
  const hasMore = extraForKind ? extraForKind.hasMore : (first.data?.length ?? 0) === PAGE_SIZE

  async function loadMore() {
    setLoadingMore(true)
    setMoreError(null)
    try {
      const page = await listTransactions({ kind, beforeId: items[items.length - 1]?.id, limit: PAGE_SIZE })
      setExtra({ kind, items: [...(extraForKind?.items ?? []), ...page], hasMore: page.length === PAGE_SIZE })
    } catch (err) {
      setMoreError(err)
    } finally {
      setLoadingMore(false)
    }
  }

  function refresh() {
    setExtra(null)
    first.reload()
  }

  const filters: { value: TransactionKind | undefined; label: string }[] = [
    { value: undefined, label: t.filterAll },
    { value: 'sale', label: t.filterSales },
    { value: 'repayment', label: t.filterRepayments },
    { value: 'reversal', label: t.filterReversals },
  ]

  return (
    <div className="flex flex-col gap-4">
      <ScreenTitle>{t.navHistory}</ScreenTitle>
      <div className="flex gap-2 overflow-x-auto pb-1" role="tablist">
        {filters.map((filter) => (
          <button
            key={filter.label}
            type="button"
            role="tab"
            aria-selected={kind === filter.value}
            onClick={() => setKind(filter.value)}
            className={`min-h-10 shrink-0 rounded-full px-4 text-sm font-medium ${
              kind === filter.value
                ? 'bg-stone-900 text-white dark:bg-stone-100 dark:text-stone-900'
                : 'border border-stone-300 dark:border-stone-700'
            }`}
          >
            {filter.label}
          </button>
        ))}
      </div>
      <ErrorBanner error={first.error ?? moreError} />
      <Card>
        {first.loading && !first.data ? (
          <Loading />
        ) : items.length === 0 ? (
          <p className="py-6 text-center text-stone-500">{t.noTransactions}</p>
        ) : (
          <ul className="divide-y divide-stone-100 dark:divide-stone-800">
            {items.map((tx) => (
              <TransactionRow key={tx.id} tx={tx} showCustomer onChanged={refresh} />
            ))}
          </ul>
        )}
      </Card>
      {hasMore && !first.loading && (
        <Button variant="secondary" disabled={loadingMore} onClick={() => void loadMore()}>
          {t.loadMore}
        </Button>
      )}
    </div>
  )
}
