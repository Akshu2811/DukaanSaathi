import { CalendarRange, PackageSearch, Receipt, Trophy, Truck, type LucideIcon } from 'lucide-react'
import type { ReactNode } from 'react'
import { getBrainSummary, getLowStock, getSmartStock, listTransactions } from '../../api/client.ts'
import { Badge, Card, Money, Skeleton, Stat } from '../../components/ui.tsx'
import { useApi } from '../../hooks/useApi.ts'
import { useI18n } from '../../i18n/useI18n.ts'
import { formatDate, formatDateTime } from '../../lib/format.ts'
import { formatQuantity } from '../../lib/quantity.ts'
import { href } from '../../router.ts'
import { STATUS_TONE, quantityText } from '../products/productText.ts'

/**
 * The dashboard's supporting cards. Each one shows figures the backend already computed
 * (Business Brain, SmartStock, the low-stock list, the ledger) and adds none of its own.
 * Profit is never shown, and nothing here is called "cash in hand". A card whose request fails
 * is left out, so a problem with one of them never hides today's figures above.
 */

function CardTitle({ icon: Icon, title, note, link }: { icon: LucideIcon; title: string; note?: string; link?: ReactNode }) {
  return (
    <div className="flex items-center gap-3">
      <span aria-hidden className="flex size-9 shrink-0 items-center justify-center rounded-lg border border-line/70 bg-surface text-brand-fg shadow-soft">
        <Icon className="size-5" />
      </span>
      <div className="min-w-0 flex-1">
        <h2 className="font-semibold tracking-tight">{title}</h2>
        {note ? <p className="text-xs text-muted">{note}</p> : null}
      </div>
      {link}
    </div>
  )
}

function CardLink({ to, children }: { to: string; children: ReactNode }) {
  return (
    <a href={href(to)} className="flex min-h-11 shrink-0 items-center text-sm font-semibold text-brand-fg">
      {children}
    </a>
  )
}

const Rows = () => (
  <div className="mt-3 flex flex-col gap-2">
    <Skeleton className="h-8" />
    <Skeleton className="h-8" />
  </div>
)

/** This week's sales and money in and out, and today's expenses, from Business Brain. */
export function WeekAndExpenses() {
  const { t, locale } = useI18n()
  const week = useApi((signal) => getBrainSummary('week', signal), 'brain-week')
  const day = useApi((signal) => getBrainSummary('day', signal), 'brain-day')
  if (week.error && day.error) return null
  const w = week.data
  const d = day.data
  return (
    <div className="grid gap-3 lg:grid-cols-3">
      {week.error ? null : (
        <Card tone="secondary" className="lg:col-span-2">
          <section aria-label={t.dash.week} data-testid="week-card">
            <CardTitle
              icon={CalendarRange}
              title={t.dash.week}
              note={w ? `${formatDate(w.period.from, locale)} – ${formatDate(w.period.to, locale)}` : t.dash.thisWeekNote}
            />
            {w ? (
              <div className="mt-3 grid grid-cols-2 items-end gap-x-4 gap-y-3 sm:grid-cols-4">
                <Stat label={t.dash.weekSales} paise={w.sales.net_sales_paise} note={t.dash.salesCount(w.sales.sale_count)} />
                <Stat label={t.dash.weekCollected} paise={w.money.total_collected_paise} />
                <Stat label={t.dash.weekExpenses} paise={w.money.total_expenses_paise} />
                <Stat label={t.dash.weekSuppliers} paise={w.money.total_paid_to_suppliers_paise} />
              </div>
            ) : (
              <Rows />
            )}
          </section>
        </Card>
      )}
      {day.error ? null : (
        <Card tone="secondary">
          <section aria-label={t.dash.expensesToday} data-testid="expenses-today">
            <CardTitle icon={Receipt} title={t.dash.expensesToday} link={<CardLink to="/expenses">{t.viewAll}</CardLink>} />
            {d ? (
              d.money.expense_count === 0 ? (
                <p className="mt-3 text-sm text-muted">{t.dash.noExpensesToday}</p>
              ) : (
                <div className="mt-3 flex flex-col gap-2">
                  <Money paise={d.money.total_expenses_paise} className="text-3xl font-bold tracking-tight" />
                  <p className="text-sm text-muted">
                    {t.cash} <Money paise={d.money.cash_expenses_paise} /> · {t.upi} <Money paise={d.money.upi_expenses_paise} />
                  </p>
                </div>
              )
            ) : (
              <Rows />
            )}
          </section>
        </Card>
      )}
    </div>
  )
}

/** Low stock, this week's best sellers and SmartStock's restock suggestions. */
export function StockCards() {
  const { t } = useI18n()
  const low = useApi((signal) => getLowStock(signal), 'low-stock')
  const smart = useApi((signal) => getSmartStock(signal), 'smartstock')
  const week = useApi((signal) => getBrainSummary('week', signal), 'brain-week-best')
  if (low.error && smart.error && week.error) return null
  const tracked = smart.data?.summary.tracked_products
  const restock = smart.data?.products.filter((p) => p.reorder.state === 'recommended' && (p.reorder.quantity_milli ?? 0) > 0) ?? []
  const best = week.data?.best_sellers.items ?? []

  return (
    <div className="grid gap-3 lg:grid-cols-3">
      {low.error ? null : (
        <Card tone="secondary">
          <section aria-label={t.dash.lowStock} data-testid="low-stock-card">
            <CardTitle icon={PackageSearch} title={t.dash.lowStock} link={<CardLink to="/products">{t.viewAll}</CardLink>} />
            {low.data ? (
              low.data.length === 0 ? (
                <p className="mt-3 text-sm text-muted">{tracked === 0 ? t.dash.lowStockNoProducts : t.dash.lowStockNone}</p>
              ) : (
                <ul className="mt-2 divide-y divide-line">
                  {low.data.slice(0, 5).map((p) => (
                    <li key={p.id}>
                      <a href={href(`/products/${p.id}`)} className="flex min-h-11 items-center justify-between gap-3 py-1.5">
                        <span className="min-w-0 truncate font-medium">{p.name}</span>
                        <span className="flex shrink-0 items-center gap-2 text-sm">
                          {p.stock_milli !== null ? <span className="tabular-nums">{quantityText(t, p.stock_milli, p.unit)}</span> : null}
                          <Badge tone={STATUS_TONE[p.stock_status] ?? 'neutral'}>{t.products.status[p.stock_status] ?? p.stock_status}</Badge>
                        </span>
                      </a>
                    </li>
                  ))}
                </ul>
              )
            ) : (
              <Rows />
            )}
          </section>
        </Card>
      )}
      {week.error ? null : (
        <Card tone="secondary">
          <section aria-label={t.dash.bestSellers} data-testid="best-sellers-card">
            <CardTitle icon={Trophy} title={t.dash.bestSellers} />
            {week.data ? (
              best.length === 0 ? (
                <p className="mt-3 text-sm text-muted">{t.dash.bestNone}</p>
              ) : (
                <ol className="mt-2 divide-y divide-line">
                  {best.slice(0, 5).map((item) => (
                    <li key={item.product_id} className="flex min-h-11 items-center justify-between gap-3 py-1.5">
                      <span className="min-w-0 truncate">
                        <span className="mr-2 text-sm text-muted tabular-nums">{item.rank}.</span>
                        <span className="font-medium">{item.name}</span>
                        <span className="ml-2 text-xs text-muted">{quantityText(t, item.quantity_milli, item.unit)}</span>
                      </span>
                      <Money paise={item.sales_paise} className="shrink-0 font-semibold" />
                    </li>
                  ))}
                </ol>
              )
            ) : (
              <Rows />
            )}
          </section>
        </Card>
      )}
      {smart.error ? null : (
        <Card tone="secondary">
          <section aria-label={t.dash.restock} data-testid="restock-card">
            <div className="flex items-start gap-2">
              <div className="min-w-0 flex-1">
                <CardTitle icon={Truck} title={t.dash.restock} />
              </div>
              <Badge tone="brand">{t.products.estimate}</Badge>
            </div>
            {smart.data ? (
              restock.length === 0 ? (
                <p className="mt-3 text-sm text-muted">{t.dash.restockNone}</p>
              ) : (
                <ul className="mt-2 divide-y divide-line">
                  {restock.slice(0, 5).map((p) => (
                    <li key={p.product_id}>
                      <a href={href(`/products/${p.product_id}`)} className="flex min-h-11 flex-col justify-center py-1.5">
                        <span className="font-medium">{p.name}</span>
                        <span className="text-sm text-muted">
                          {t.dash.reorder(formatQuantity(p.reorder.quantity_milli ?? 0), t.products.units[p.unit] ?? p.unit)}
                        </span>
                      </a>
                    </li>
                  ))}
                </ul>
              )
            ) : (
              <Rows />
            )}
          </section>
        </Card>
      )}
    </div>
  )
}

/** The last few ledger entries, newest first. */
export function RecentActivity() {
  const { t, locale } = useI18n()
  const recent = useApi((signal) => listTransactions({ limit: 5 }, signal), 'recent-activity')
  if (recent.error) return null
  const labels = { sale: t.kindSale, repayment: t.kindRepayment, reversal: t.kindReversal }
  return (
    <Card flush>
      <section aria-label={t.dash.recent} data-testid="recent-activity">
        <div className="flex items-center justify-between gap-3 px-4 pt-3 sm:px-5">
          <h2 className="font-semibold tracking-tight">{t.dash.recent}</h2>
          <CardLink to="/history">{t.viewAll}</CardLink>
        </div>
        {!recent.data ? (
          <div className="px-4 pb-4 sm:px-5">
            <Rows />
          </div>
        ) : recent.data.length === 0 ? (
          <p className="px-4 pt-1 pb-4 text-sm text-muted sm:px-5">{t.dash.noActivity}</p>
        ) : (
          <ul className="divide-y divide-line pb-1">
            {recent.data.map((tx) => (
              <li key={tx.id} className="flex min-h-14 items-center gap-3 px-4 py-2 sm:px-5">
                <Badge tone={tx.kind === 'sale' ? 'brand' : tx.kind === 'repayment' ? 'success' : 'neutral'}>{labels[tx.kind]}</Badge>
                <span className="min-w-0 flex-1">
                  <span className="block truncate font-medium">{tx.customer ? tx.customer.full_name : t.walkInSale}</span>
                  <span className="block text-xs text-muted">{formatDateTime(tx.occurred_at, locale)}</span>
                </span>
                {tx.kind === 'sale' ? (
                  <Money paise={tx.total_paise} className="font-semibold" />
                ) : tx.kind === 'repayment' ? (
                  <Money paise={tx.repayment_paise} className="font-semibold" />
                ) : null}
              </li>
            ))}
          </ul>
        )}
      </section>
    </Card>
  )
}
