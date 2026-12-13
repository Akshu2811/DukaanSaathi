import { Package, Plus, Search } from 'lucide-react'
import { useState } from 'react'
import { listAllProducts } from '../../api/client.ts'
import { Badge, Card, EmptyState, ErrorBanner, Field, Loading, Money, PageHeader } from '../../components/ui.tsx'
import { useApi } from '../../hooks/useApi.ts'
import { useI18n } from '../../i18n/useI18n.ts'
import { href } from '../../router.ts'
import { STATUS_TONE, quantityText } from './productText.ts'

/**
 * Every product of the shop with the stock and status the backend computed. The screen only
 * lists and searches; adding, editing and stock changes each have their own screen.
 */
export function ProductsScreen() {
  const { t } = useI18n()
  const [search, setSearch] = useState('')
  const [includeInactive, setIncludeInactive] = useState(false)
  const q = search.trim()
  const products = useApi(
    (signal) => listAllProducts({ q, includeInactive }, signal),
    `products-all:${q}:${includeInactive}`,
  )
  const list = products.data
  const untouched = q === '' && !includeInactive

  return (
    <div className="flex max-w-3xl flex-col gap-4">
      <PageHeader title={t.products.title} subtitle={t.products.intro}>
        <a
          href={href('/products/new')}
          className="inline-flex min-h-12 items-center gap-2 rounded-xl bg-brand px-4 font-semibold text-on-solid hover:bg-brand-hover"
        >
          <Plus aria-hidden className="size-5" />
          {t.products.add}
        </a>
      </PageHeader>

      <Field
        label={t.products.search}
        type="search"
        value={search}
        leading={<Search className="size-5" />}
        onChange={(e) => setSearch(e.target.value)}
      />
      <label className="flex min-h-11 items-center gap-3 text-sm">
        <input
          type="checkbox"
          className="size-5 accent-[var(--color-brand)]"
          checked={includeInactive}
          onChange={(e) => setIncludeInactive(e.target.checked)}
        />
        {t.products.showInactive}
      </label>

      <ErrorBanner error={products.error} />
      <Card flush>
        {products.loading && !list ? (
          <Loading />
        ) : !list || list.length === 0 ? (
          <EmptyState icon={<Package className="size-6" />} title={untouched ? t.products.none : t.products.noMatch}>
            {untouched ? t.products.noneHint : null}
          </EmptyState>
        ) : (
          <ul className="divide-y divide-line" data-testid="product-list">
            {list.map((p) => (
              <li key={p.id}>
                <a href={href(`/products/${p.id}`)} className="flex min-h-16 items-center gap-3 px-4 py-2.5 hover:bg-sunken sm:px-5">
                  <span aria-hidden className="flex size-10 shrink-0 items-center justify-center rounded-xl bg-brand-soft text-brand-fg">
                    <Package className="size-5" />
                  </span>
                  <span className="min-w-0 flex-1">
                    <span className="block truncate font-semibold">{p.name}</span>
                    <span className="flex flex-wrap items-center gap-x-2 text-xs text-muted">
                      <span>{p.code}</span>
                      {p.selling_price_paise !== null ? (
                        <span>
                          <Money paise={p.selling_price_paise} /> / {t.products.units[p.unit] ?? p.unit}
                        </span>
                      ) : null}
                    </span>
                  </span>
                  <span className="flex shrink-0 flex-col items-end gap-1">
                    {p.stock_milli !== null ? (
                      <span className="font-bold tabular-nums">{quantityText(t, p.stock_milli, p.unit)}</span>
                    ) : null}
                    {p.is_active ? (
                      <Badge tone={STATUS_TONE[p.stock_status] ?? 'neutral'}>
                        {t.products.status[p.stock_status] ?? p.stock_status}
                      </Badge>
                    ) : (
                      <Badge>{t.products.inactive}</Badge>
                    )}
                  </span>
                </a>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  )
}
