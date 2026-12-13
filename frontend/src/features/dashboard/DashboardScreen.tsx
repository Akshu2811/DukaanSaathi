import {
  ArrowRight,
  HandCoins,
  Mic,
  Package,
  PackagePlus,
  ReceiptText,
  Undo2,
  UserPlus,
  Users,
  Wallet,
  type LucideIcon,
} from 'lucide-react'
import type { ReactNode } from 'react'
import { getDailySummary, getOutstanding } from '../../api/client.ts'
import type { DailySummary } from '../../api/types.ts'
import { Decor, Storefront } from '../../components/Decor.tsx'
import {
  Button,
  Card,
  EmptyState,
  ErrorBanner,
  Money,
  PageHeader,
  SectionLabel,
  Skeleton,
  Stat,
} from '../../components/ui.tsx'
import { useApi } from '../../hooks/useApi.ts'
import { useI18n } from '../../i18n/useI18n.ts'
import { formatDate } from '../../lib/format.ts'
import { href } from '../../router.ts'
import { BusinessPerformance } from './BusinessPerformance.tsx'
import { RecentActivity, StockCards, WeekAndExpenses } from './DashboardExtras.tsx'

/** The first letters of a customer's name, for the small badge beside it. */
function initials(name: string): string {
  return name
    .split(/\s+/)
    .slice(0, 2)
    .map((part) => part.charAt(0))
    .join('')
    .toUpperCase()
}

/**
 * How the day's sales were paid: the three figures the server returned (cash, UPI, udhaar), and one
 * bar split in their proportion. It draws no bar when all three are zero, and adds no figure of its own.
 */
function SalesSplit({ summary }: { summary: DailySummary }) {
  const { t } = useI18n()
  const parts = [
    { label: t.cashSales, paise: summary.cash_sales_paise, tone: 'bg-brand' },
    { label: t.upiSales, paise: summary.upi_sales_paise, tone: 'bg-brand/55' },
    { label: t.creditGiven, paise: summary.credit_given_paise, tone: 'bg-brand/25' },
  ]
  const sum = parts.reduce((total, part) => total + part.paise, 0)
  return (
    <div className="flex flex-col gap-3">
      {sum > 0 ? (
        <div role="img" aria-label={t.salesSplit} className="flex h-2 gap-0.5 overflow-hidden rounded-full">
          {parts
            .filter((part) => part.paise > 0)
            .map((part) => (
              <span key={part.label} className={part.tone} style={{ flexGrow: part.paise, flexBasis: 0 }} />
            ))}
        </div>
      ) : null}
      <dl className="divide-y divide-line">
        {parts.map((part) => (
          <div key={part.label} className="flex items-baseline justify-between gap-4 py-2">
            <dt className="flex items-center gap-2 text-sm text-muted">
              <span aria-hidden className={`size-2.5 shrink-0 rounded-sm ${part.tone}`} />
              {part.label}
            </dt>
            <dd>
              <Money paise={part.paise} className="text-lg font-bold tracking-tight" />
            </dd>
          </div>
        ))}
      </dl>
    </div>
  )
}

/** One supporting group of the day's figures: an icon, a lead figure, and its breakdown below. */
function Group({
  label,
  icon: Icon,
  children,
  testId,
  quiet = false,
}: {
  label: string
  icon: LucideIcon
  children: ReactNode
  testId?: string
  quiet?: boolean
}) {
  return (
    <section
      aria-label={label}
      data-testid={testId}
      className={`flex flex-col gap-3 rounded-2xl border p-4 ${
        quiet ? 'border-dashed border-line-strong' : 'border-line/70 bg-tint shadow-soft'
      }`}
    >
      <span aria-hidden className="flex size-9 items-center justify-center rounded-lg border border-line/70 bg-surface text-brand-fg shadow-soft">
        <Icon className="size-5" />
      </span>
      {children}
    </section>
  )
}

export function DashboardScreen() {
  const { t, locale } = useI18n()
  const summary = useApi((signal) => getDailySummary(signal), 'summary')
  const outstanding = useApi((signal) => getOutstanding(5, signal), 'outstanding')
  const day = summary.data

  const actions: { path: string; icon: LucideIcon; label: string }[] = [
    { path: '/sale', icon: ReceiptText, label: t.recordSale },
    { path: '/repayment', icon: HandCoins, label: t.recordRepayment },
    { path: '/products', icon: Package, label: t.navProducts },
    { path: '/purchases', icon: PackagePlus, label: t.purchasesTitle },
    { path: '/expenses', icon: Wallet, label: t.expensesTitle },
    { path: '/customers/new', icon: UserPlus, label: t.addCustomer },
  ]

  return (
    <div className="relative flex flex-col gap-5">
      {/* A small patch of dots beside the heading; the page's lavender light comes from the app shell. */}
      <Decor kind="dots" className="-top-6 right-0 h-28 w-64 text-line-strong" />
      <div className="relative">
        <PageHeader title={t.homeTitle} subtitle={day ? `${t.today} · ${formatDate(day.date, locale)}` : t.today} />
      </div>

      {/* The assistant is the product's main way in, so it leads the page. */}
      <a
        href={href('/assistant')}
        data-testid="assistant-hero"
        className="relative flex flex-col items-center gap-4 overflow-hidden rounded-3xl bg-panel px-5 py-7 text-center text-on-panel shadow-lift sm:flex-row sm:gap-6 sm:px-7 sm:text-left"
      >
        <span className="relative flex size-20 shrink-0 items-center justify-center rounded-full bg-accent text-on-accent ring-8 ring-accent/20 sm:size-24">
          <Mic aria-hidden className="size-9 sm:size-10" />
        </span>
        <span className="relative min-w-0 flex-1">
          <span className="block text-2xl font-bold tracking-tight sm:text-3xl">{t.askTitle}</span>
          <span className="mt-1 block text-sm text-on-panel-muted">{t.askText}</span>
          {/* What to say, in the shopkeeper's language: the first example command. */}
          <span className="mt-3 inline-block rounded-xl border border-panel-line px-3 py-1.5 text-sm font-medium">
            “{t.examples[0]}”
          </span>
        </span>
        <ArrowRight aria-hidden className="relative hidden size-6 shrink-0 sm:block" />
      </a>

      {summary.error ? (
        <ErrorBanner error={summary.error}>
          <Button variant="secondary" className="mt-2" onClick={summary.reload}>
            {t.retry}
          </Button>
        </ErrorBanner>
      ) : null}

      {day ? (
        <div className="flex flex-col gap-4" data-testid="daily-summary">
          {/* Today's sales: the page's strongest figure, with how it was paid beside it. */}
          <Card className="relative overflow-hidden">
            <section aria-label={t.salesSection} className="relative grid gap-5 lg:grid-cols-2 lg:gap-8">
              <div className="relative flex flex-col justify-center">
                {/* A faint shop in the empty corner of the card, never behind a figure. */}
                <Storefront className="absolute right-0 bottom-0 w-36 opacity-25 sm:w-44 dark:opacity-30" />
                <p className="relative text-sm font-medium text-muted">{t.totalSales}</p>
                <Money
                  paise={day.total_sales_paise}
                  className="relative mt-1 block text-6xl leading-none font-bold tracking-tight"
                />
                <p className="relative mt-2 text-sm text-muted" data-testid="sale-count">
                  {t.dash.salesCount(day.sale_count)}
                </p>
              </div>
              <SalesSplit summary={day} />
            </section>
            <div className="relative mt-4 flex items-baseline justify-between gap-4 border-t border-line pt-3">
              <p className="text-sm text-muted">{t.netSales}</p>
              <Money paise={day.net_sales_paise} className="text-lg font-bold tracking-tight" />
            </div>
          </Card>

          <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
            {/* Money that came in today. Separate from sales: udhaar is a sale, not a collection. */}
            <Group label={t.collectedSection} icon={Wallet}>
              <Stat size="lg" label={t.totalCollected} paise={day.total_collected_paise} />
              <div className="flex flex-col gap-3 border-t border-line pt-3">
                <Stat label={t.totalCashCollected} paise={day.cash_collected_paise} note={t.cashCollectedNote} />
                <Stat label={t.upiCollected} paise={day.upi_collected_paise} note={t.upiCollectedNote} />
              </div>
            </Group>

            <Group label={t.repaymentsCollected} icon={HandCoins}>
              <Stat
                size="lg"
                label={t.repaymentsCollected}
                paise={day.repayments_paise}
                note={t.dash.paymentsCount(day.repayment_count)}
              />
              <div className="flex flex-col gap-3 border-t border-line pt-3">
                <Stat label={t.cashRepayments} paise={day.cash_repayments_paise} />
                <Stat label={t.upiRepayments} paise={day.upi_repayments_paise} />
              </div>
            </Group>

            {/* Corrections: kept in view, but quieter than the day's figures. */}
            <Group label={t.reversalsSection} icon={Undo2} testId="reversals" quiet>
              <SectionLabel>{t.reversalsSection}</SectionLabel>
              {day.reversal_count === 0 ? (
                <p className="text-sm text-muted">{t.noReversals}</p>
              ) : (
                <div className="flex flex-col gap-3">
                  <Stat
                    label={t.reversedSales}
                    paise={day.reversed_sales_paise}
                    note={t.reversalCount(day.reversal_count)}
                  />
                  <Stat label={t.reversedRepayments} paise={day.reversed_repayments_paise} />
                </div>
              )}
            </Group>

            <Group label={t.duesSection} icon={Users}>
              <Stat
                size="lg"
                label={t.currentOutstanding}
                paise={day.current_outstanding_paise}
                note={t.customersOwing(day.customers_with_outstanding)}
              />
            </Group>
          </div>
        </div>
      ) : summary.loading ? (
        <Card className="flex flex-col gap-4">
          <Skeleton className="h-4 w-24" />
          <Skeleton className="h-14 w-48" />
          <Skeleton className="h-2.5" />
          <Skeleton className="h-12" />
        </Card>
      ) : null}

      <section aria-label={t.quickActions} className="flex flex-col gap-3">
        <h2 className="font-semibold tracking-tight">{t.quickActions}</h2>
        <div className="grid grid-cols-3 gap-3 lg:grid-cols-7">
          {actions.map(({ path, icon: Icon, label }) => (
            <a
              key={path}
              href={href(path)}
              className="flex min-h-24 flex-col items-center justify-center gap-2 rounded-2xl border border-line/70 bg-tint p-2 text-center text-xs font-semibold shadow-soft transition duration-150 hover:-translate-y-0.5 hover:border-brand/25 hover:bg-surface hover:shadow-lift active:translate-y-0 active:shadow-soft sm:text-sm"
            >
              <Icon aria-hidden className="size-6 text-brand-fg" />
              <span className="leading-tight">{label}</span>
            </a>
          ))}
          {/* Saffron marks the assistant, here as everywhere. */}
          <a
            href={href('/assistant')}
            className="flex min-h-24 flex-col items-center justify-center gap-2 rounded-2xl border border-accent/60 bg-accent/15 p-2 text-center text-xs font-semibold shadow-soft transition duration-150 hover:-translate-y-0.5 hover:bg-accent/25 hover:shadow-lift active:translate-y-0 active:shadow-soft sm:text-sm"
          >
            <span aria-hidden className="flex size-9 items-center justify-center rounded-full bg-accent text-on-accent">
              <Mic className="size-5" />
            </span>
            <span className="leading-tight">{t.askOpen}</span>
          </a>
        </div>
      </section>

      <WeekAndExpenses />
      <BusinessPerformance />
      <StockCards />
      <RecentActivity />

      <Card flush>
        <div className="flex items-center justify-between gap-3 px-4 pt-3 sm:px-5">
          <h2 className="font-semibold tracking-tight">{t.topOutstanding}</h2>
          <a href={href('/customers')} className="flex min-h-11 items-center text-sm font-semibold text-brand-fg">
            {t.viewAll}
          </a>
        </div>
        {outstanding.error ? (
          <div className="p-4 sm:px-5">
            <ErrorBanner error={outstanding.error}>
              <Button variant="secondary" className="mt-2" onClick={outstanding.reload}>
                {t.retry}
              </Button>
            </ErrorBanner>
          </div>
        ) : null}
        {outstanding.loading && !outstanding.data ? (
          <div className="flex flex-col gap-3 p-4 sm:px-5">
            <Skeleton className="h-10" />
            <Skeleton className="h-10" />
          </div>
        ) : null}
        {outstanding.data && outstanding.data.length === 0 && <EmptyState title={t.nothingOutstanding} />}
        <ul className="divide-y divide-line pb-1">
          {outstanding.data?.map(({ customer, balance_paise }) => (
            <li key={customer.id}>
              <a
                href={href(`/customers/${customer.id}`)}
                className="flex min-h-14 items-center gap-3 px-4 py-2 hover:bg-sunken sm:px-5"
              >
                <span
                  aria-hidden
                  className="flex size-9 shrink-0 items-center justify-center rounded-full bg-brand-soft text-xs font-bold text-brand-fg"
                >
                  {initials(customer.full_name)}
                </span>
                <span className="min-w-0 flex-1">
                  <span className="block truncate font-medium">{customer.full_name}</span>
                  <span className="block text-xs text-muted">{customer.code}</span>
                </span>
                <Money paise={balance_paise} className="font-semibold" />
              </a>
            </li>
          ))}
        </ul>
      </Card>
    </div>
  )
}
