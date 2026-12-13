import {
  ArrowDownRight,
  ArrowUpRight,
  ChevronLeft,
  ChevronRight,
  CircleAlert,
  CircleCheck,
  Info,
  Scale,
  ShoppingBag,
  Wallet,
  type LucideIcon,
} from 'lucide-react'
import { useState, type ReactNode } from 'react'
import { getMonthlyPerformance } from '../../api/client.ts'
import type { MonthlyPerformance, PerformanceMonth, PerformanceReason } from '../../api/types.ts'
import { Badge, Button, Card, Money, Skeleton, Stat } from '../../components/ui.tsx'
import { useApi } from '../../hooks/useApi.ts'
import { useI18n } from '../../i18n/useI18n.ts'
import type { UiStrings } from '../../i18n/strings.ts'
import { formatPaise } from '../../lib/money.ts'

/**
 * "My Business Performance": the month's sales, costs and profit or loss, a month-by-month
 * comparison and the reasons for the result. Every figure and every reason comes from
 * GET /business-performance/monthly; this screen calculates nothing. When the backend cannot know
 * the cost of some sales it sends no profit, and none is shown. If the request fails the section is
 * left out, like the other supporting cards.
 */

type Strings = UiStrings['perf']

function monthLabel(month: string, locale: string, short = false): string {
  return new Intl.DateTimeFormat(locale, {
    timeZone: 'UTC',
    month: short ? 'short' : 'long',
    year: 'numeric',
  }).format(new Date(`${month}-01T00:00:00Z`))
}

function shiftMonth(month: string, delta: number): string {
  const [year, m] = month.split('-').map(Number)
  const index = year * 12 + (m - 1) + delta
  return `${Math.floor(index / 12)}-${String((index % 12) + 1).padStart(2, '0')}`
}

const RESULT_TONE = { profit: 'success', loss: 'danger', break_even: 'neutral', no_activity: 'neutral', unknown: 'warning' } as const

function CardTitle({ icon: Icon, title }: { icon: LucideIcon; title: string }) {
  return (
    <div className="flex items-center gap-3">
      <span aria-hidden className="flex size-9 shrink-0 items-center justify-center rounded-lg border border-line/70 bg-surface text-brand-fg shadow-soft">
        <Icon className="size-5" />
      </span>
      <h3 className="font-semibold tracking-tight">{title}</h3>
    </div>
  )
}

function SalesCard({ data, p }: { data: MonthlyPerformance; p: Strings }) {
  const m = data.selected
  const c = data.comparison
  const sameDays = c.basis === 'same_days'
  const change = c.sales_change_paise
  const pct = c.sales_change_percent === null ? null : Math.abs(c.sales_change_percent)
  return (
    <Card tone="secondary">
      <section aria-label={p.totalSales} data-testid="perf-sales" className="flex flex-col gap-3">
        <CardTitle icon={ShoppingBag} title={p.totalSales} />
        <div>
          <Money paise={m.sales.net_sales_paise} className="block text-3xl font-bold tracking-tight" />
          <p className="mt-0.5 text-xs text-muted">{p.salesCount(m.sales.sale_count)}</p>
        </div>
        <p data-testid="perf-sales-change" className={`flex items-center gap-1 text-sm font-medium ${change > 0 ? 'text-success' : change < 0 ? 'text-danger' : 'text-muted'}`}>
          {change > 0 ? <ArrowUpRight aria-hidden className="size-4 shrink-0" /> : change < 0 ? <ArrowDownRight aria-hidden className="size-4 shrink-0" /> : null}
          {change > 0
            ? p.salesUp(formatPaise(change), pct, sameDays)
            : change < 0
              ? p.salesDown(formatPaise(-change), pct, sameDays)
              : p.salesSame(sameDays)}
        </p>
        {m.sales.credit_paise > 0 ? <p className="text-xs text-muted">{p.udhaarPart(formatPaise(m.sales.credit_paise))}</p> : null}
      </section>
    </Card>
  )
}

function CostsCard({ m, p }: { m: PerformanceMonth; p: Strings }) {
  const unknown = <span className="block text-xl font-bold tracking-tight text-muted">{p.notKnown}</span>
  return (
    <Card tone="secondary">
      <section aria-label={p.moneySpent} data-testid="perf-costs" className="flex flex-col gap-3">
        <CardTitle icon={Wallet} title={p.moneySpent} />
        <div className="flex flex-col gap-3">
          {m.cost_of_goods_paise === null ? (
            <div>
              <p className="text-sm text-muted">{p.productCost}</p>
              {unknown}
            </div>
          ) : (
            <Stat label={p.productCost} paise={m.cost_of_goods_paise} />
          )}
          <Stat label={p.otherExpenses} paise={m.expenses.total_paise} />
          <div className="border-t border-line pt-3">
            {m.total_costs_paise === null ? (
              <div>
                <p className="text-sm text-muted">{p.totalCosts}</p>
                {unknown}
              </div>
            ) : (
              <Stat size="lg" label={p.totalCosts} paise={m.total_costs_paise} />
            )}
          </div>
        </div>
        {m.purchases_paise > 0 ? <p className="text-xs text-muted">{p.stockBought(formatPaise(m.purchases_paise))}</p> : null}
      </section>
    </Card>
  )
}

function ProfitCard({ m, p }: { m: PerformanceMonth; p: Strings }) {
  const profit = m.net_profit_paise
  const cov = m.cost_coverage
  return (
    <Card>
      <section aria-label={p.profitTitle} data-testid="perf-profit" className="flex flex-col gap-3">
        <div className="flex items-start justify-between gap-2">
          <CardTitle icon={Scale} title={p.profitTitle} />
          <Badge tone={RESULT_TONE[m.result]}>{p.result[m.result]}</Badge>
        </div>
        {profit === null ? (
          <div className="flex flex-col gap-1 text-sm">
            <p className="font-medium">{p.unknownProfit(formatPaise(Math.abs(cov.sales_without_cost_paise)))}</p>
            {cov.sales_without_products > 0 ? <p className="text-muted">{p.unknownSales(cov.sales_without_products)}</p> : null}
            {cov.products_without_cost.length > 0 ? <p className="text-muted">{p.unknownProducts(cov.products_without_cost.join(', '))}</p> : null}
          </div>
        ) : (
          <div>
            <p className="text-sm text-muted">{profit < 0 ? p.lost : p.earned}</p>
            <Money
              paise={Math.abs(profit)}
              className={`block text-4xl leading-tight font-bold tracking-tight [overflow-wrap:anywhere] 2xl:text-5xl ${profit > 0 ? 'text-success' : profit < 0 ? 'text-danger' : ''}`}
            />
          </div>
        )}
        <p className="text-xs text-muted">{p.formula}</p>
      </section>
    </Card>
  )
}

/** One row per month: a sales bar and a costs bar on the same scale, and the profit or loss. */
function MonthlyComparison({ data, p, locale }: { data: MonthlyPerformance; p: Strings; locale: string }) {
  const months = data.months
  const max = Math.max(
    1,
    ...months.map((m) => Math.max(m.sales.net_sales_paise, m.total_costs_paise ?? m.known_cost_of_goods_paise + m.expenses.total_paise)),
  )
  const width = (paise: number) => `${Math.max(0, (paise / max) * 100)}%`
  return (
    <Card tone="secondary">
      <section aria-label={p.comparison} data-testid="perf-months">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="font-semibold tracking-tight">{p.comparison}</h3>
          <div className="flex items-center gap-3 text-xs text-muted">
            <span className="flex items-center gap-1.5"><span aria-hidden className="size-2.5 rounded-sm bg-brand" />{p.legendSales}</span>
            <span className="flex items-center gap-1.5"><span aria-hidden className="size-2.5 rounded-sm bg-brand/30" />{p.legendCosts}</span>
          </div>
        </div>
        <ul className="mt-3 divide-y divide-line">
          {months.map((m) => {
            const costs = m.total_costs_paise
            const profit = m.net_profit_paise
            return (
              <li key={m.month} data-testid={`perf-month-${m.month}`} className="grid grid-cols-[4.5rem_1fr_auto] items-center gap-3 py-2 sm:grid-cols-[6rem_1fr_7rem]">
                <span className={`text-sm ${m.month === data.selected.month ? 'font-semibold' : 'text-muted'}`}>
                  {monthLabel(m.month, locale, true)}
                  {m.is_current ? <span className="block text-xs text-muted">{p.soFar}</span> : null}
                </span>
                <div className="flex min-w-0 flex-col gap-1">
                  <div className="flex items-center gap-2">
                    <span aria-hidden className="h-2.5 rounded-full bg-brand" style={{ width: width(m.sales.net_sales_paise) }} />
                    <span className="sr-only">{p.legendSales}</span>
                    <Money paise={m.sales.net_sales_paise} className="shrink-0 text-xs text-muted" />
                  </div>
                  <div className="flex items-center gap-2">
                    <span aria-hidden className="h-2.5 rounded-full bg-brand/30" style={{ width: width(costs ?? m.known_cost_of_goods_paise + m.expenses.total_paise) }} />
                    <span className="sr-only">{p.legendCosts}</span>
                    {costs === null ? <span className="shrink-0 text-xs text-muted">{p.notKnown}</span> : <Money paise={costs} className="shrink-0 text-xs text-muted" />}
                  </div>
                </div>
                <span className="text-right">
                  <span className="sr-only">{p.legendProfit}: </span>
                  {profit === null ? (
                    <span className="text-sm text-muted">{p.notKnown}</span>
                  ) : (
                    <Money
                      paise={profit}
                      className={`text-sm font-semibold ${profit > 0 ? 'text-success' : profit < 0 ? 'text-danger' : 'text-muted'}`}
                    />
                  )}
                </span>
              </li>
            )
          })}
        </ul>
      </section>
    </Card>
  )
}

function reasonText(r: PerformanceReason, p: Strings, t: UiStrings, sameDays: boolean): string {
  const money = (paise: number | undefined) => formatPaise(paise ?? 0)
  const category = r.category ? (t as unknown as Record<string, string>)[`expenseCategory_${r.category}`] ?? r.category : null
  switch (r.code) {
    case 'costs_unknown':
      return p.reason.costsUnknown
    case 'no_sales_with_expenses':
      return p.reason.noSalesWithExpenses(money(r.amount_paise))
    case 'sales_up':
      return p.reason.salesUp(money(r.change_paise), r.percent ?? null, sameDays)
    case 'sales_down':
      return p.reason.salesDown(money(r.change_paise), r.percent ?? null, sameDays)
    case 'product_costs_up':
      return p.reason.productCostsUp(money(r.current_per_100_paise), money(r.previous_per_100_paise))
    case 'product_costs_down':
      return p.reason.productCostsDown(money(r.current_per_100_paise), money(r.previous_per_100_paise))
    case 'expenses_up':
      return p.reason.expensesUp(money(r.change_paise), category)
    case 'expenses_down':
      return p.reason.expensesDown(money(r.change_paise), category)
    case 'top_product':
      return p.reason.topProduct(r.product ?? '', money(r.profit_paise))
    case 'sold_below_cost':
      return p.reason.soldBelowCost((r.products ?? []).join(', '))
    case 'low_margin_product':
      return p.reason.lowMargin(r.product ?? '', money(r.per_100_paise), money(r.overall_per_100_paise))
  }
}

const EFFECT_ICON = { helped: CircleCheck, hurt: CircleAlert, info: Info } as const
const EFFECT_TONE = { helped: 'text-success', hurt: 'text-danger', info: 'text-muted' } as const

function Reasons({ data, p, t }: { data: MonthlyPerformance; p: Strings; t: UiStrings }) {
  const result = data.selected.result
  const title = result === 'profit' ? p.whyProfit : result === 'loss' ? p.whyLoss : p.whyOther
  const sameDays = data.comparison.basis === 'same_days'
  return (
    <Card tone="secondary">
      <section aria-label={title} data-testid="perf-reasons">
        <h3 className="font-semibold tracking-tight">{title}</h3>
        {data.reasons.length === 0 ? (
          <p className="mt-2 text-sm text-muted">{result === 'no_activity' ? p.result.no_activity : p.noReasons}</p>
        ) : (
          <ul className="mt-2 flex flex-col gap-2">
            {data.reasons.map((r) => {
              const Icon = EFFECT_ICON[r.effect]
              return (
                <li key={r.code} data-effect={r.effect} className="flex items-start gap-2 text-sm">
                  <Icon aria-hidden className={`mt-0.5 size-4 shrink-0 ${EFFECT_TONE[r.effect]}`} />
                  <span>{reasonText(r, p, t, sameDays)}</span>
                </li>
              )
            })}
          </ul>
        )}
      </section>
    </Card>
  )
}

function Frame({ children, header }: { children: ReactNode; header: ReactNode }) {
  const { t } = useI18n()
  return (
    <section aria-label={t.perf.title} data-testid="business-performance" className="flex flex-col gap-3">
      {header}
      {children}
    </section>
  )
}

export function BusinessPerformance() {
  const { t, locale } = useI18n()
  const p = t.perf
  const [month, setMonth] = useState<string | null>(null)
  const report = useApi((signal) => getMonthlyPerformance(month, signal), `performance-${month ?? 'current'}`)
  const data = report.data
  // A failed first load hides the section; a failed month change keeps the last figures.
  if (report.error && !data) return null
  const shown = data?.selected.month ?? month
  const current = data ? data.today.slice(0, 7) : null
  const header = (
    <div className="flex flex-wrap items-center justify-between gap-2">
      <h2 className="font-semibold tracking-tight">{p.title}</h2>
      <div className="flex items-center gap-1">
        <Button variant="ghost" aria-label={p.previousMonth} disabled={!shown} onClick={() => shown && setMonth(shiftMonth(shown, -1))}>
          <ChevronLeft aria-hidden className="size-5" />
        </Button>
        <span data-testid="perf-month" className="min-w-32 text-center text-sm font-semibold">
          {shown ? monthLabel(shown, locale) : ''}
        </span>
        <Button
          variant="ghost"
          aria-label={p.nextMonth}
          disabled={!shown || !current || shown >= current}
          onClick={() => shown && setMonth(shiftMonth(shown, 1) === current ? null : shiftMonth(shown, 1))}
        >
          <ChevronRight aria-hidden className="size-5" />
        </Button>
      </div>
    </div>
  )
  if (!data || report.loading) {
    return (
      <Frame header={header}>
        <div className="grid gap-3 lg:grid-cols-3">
          <Skeleton className="h-40" />
          <Skeleton className="h-40" />
          <Skeleton className="h-40" />
        </div>
      </Frame>
    )
  }
  const m = data.selected
  return (
    <Frame header={header}>
      {m.is_current ? (
        <div>
          <Badge tone="warning">{p.monthNotOver(m.days, m.days_in_month)}</Badge>
        </div>
      ) : null}
      <div className="grid gap-3 lg:grid-cols-3">
        <SalesCard data={data} p={p} />
        <CostsCard m={m} p={p} />
        <ProfitCard m={m} p={p} />
      </div>
      <div className="grid gap-3 lg:grid-cols-5">
        <div className="lg:col-span-3">
          <MonthlyComparison data={data} p={p} locale={locale} />
        </div>
        <div className="lg:col-span-2">
          <Reasons data={data} p={p} t={t} />
        </div>
      </div>
    </Frame>
  )
}
