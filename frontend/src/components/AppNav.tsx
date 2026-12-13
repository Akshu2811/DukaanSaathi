import { Ellipsis, HandCoins, History, House, Mic, Package, PackagePlus, ReceiptText, Users, Wallet, type LucideIcon } from 'lucide-react'
import { useI18n } from '../i18n/useI18n.ts'
import type { UiStrings } from '../i18n/strings.ts'
import { href } from '../router.ts'
import { BrandMark } from './BrandMark.tsx'

type NavKey = {
  [K in keyof UiStrings]: UiStrings[K] extends string ? K : never
}[keyof UiStrings]

interface Item {
  path: string
  icon: LucideIcon
  key: NavKey
  /** Where the item sits in the phone's bottom bar. Items without it show in the sidebar only. */
  phone?: string
}

// In sidebar order. The phone bar shows Home, Sale, Assistant, Customers and More; the rest of the
// screens that exist are one tap away on the More page, which also holds the preferences.
const ITEMS: Item[] = [
  { path: '/', icon: House, key: 'navHome', phone: 'order-1' },
  { path: '/assistant', icon: Mic, key: 'navAssistant', phone: 'order-3' },
  { path: '/sale', icon: ReceiptText, key: 'navSale', phone: 'order-2' },
  { path: '/repayment', icon: HandCoins, key: 'navRepayment' },
  { path: '/customers', icon: Users, key: 'navCustomers', phone: 'order-4' },
  { path: '/products', icon: Package, key: 'navProducts' },
  { path: '/purchases', icon: PackagePlus, key: 'navPurchases' },
  { path: '/expenses', icon: Wallet, key: 'navExpenses' },
  { path: '/history', icon: History, key: 'navHistory' },
  { path: '/more', icon: Ellipsis, key: 'navMore', phone: 'order-5' },
]

function isActive(current: string, item: Item): boolean {
  if (item.path === '/') return current === '/'
  return current === item.path || current.startsWith(`${item.path}/`)
}

/**
 * The app's one navigation: a bottom bar on a phone and a sidebar from the `lg` width up. It is a
 * single list in the page, so every destination is announced once.
 */
export function AppNav({ currentPath }: { currentPath: string }) {
  const { t } = useI18n()
  return (
    <nav
      aria-label={t.mainNav}
      className="fixed inset-x-0 bottom-0 z-20 border-t border-line bg-surface pb-[env(safe-area-inset-bottom)] shadow-lift lg:inset-y-0 lg:right-auto lg:w-60 lg:border-t-0 lg:border-r lg:pb-0 lg:shadow-none"
    >
      <a href={href('/')} className="hidden items-center gap-3 px-5 pt-6 pb-5 lg:flex">
        <BrandMark />
        <span className="min-w-0">
          <span className="block font-bold tracking-tight">DukaanSaathi</span>
          <span className="block text-xs leading-snug text-muted">{t.tagline}</span>
        </span>
      </a>
      <ul className="mx-auto flex max-w-md items-stretch px-1 lg:max-w-none lg:flex-col lg:gap-0.5 lg:px-3">
        {ITEMS.map((item) => {
          const active = isActive(currentPath, item)
          const assistant = item.path === '/assistant'
          const Icon = item.icon
          return (
            <li
              key={item.path}
              className={`min-w-0 flex-1 lg:order-none lg:flex-none ${item.phone ?? 'hidden lg:block'}`}
            >
              <a
                href={href(item.path)}
                aria-current={active ? 'page' : undefined}
                className={`flex min-h-16 flex-col items-center justify-center gap-1 px-1 text-[11px] leading-tight lg:min-h-11 lg:flex-row lg:justify-start lg:gap-3 lg:rounded-lg lg:px-3 lg:text-sm ${
                  active
                    ? 'font-semibold text-brand-fg lg:bg-brand-soft'
                    : 'font-medium text-muted hover:text-ink lg:hover:bg-sunken'
                }`}
              >
                {assistant ? (
                  // The saffron microphone is the assistant's mark everywhere in the app.
                  <span className="-mt-7 flex size-14 items-center justify-center rounded-full bg-accent text-on-accent shadow-raised ring-4 ring-surface lg:mt-0 lg:size-7 lg:rounded-lg lg:shadow-none lg:ring-0">
                    <Icon aria-hidden className="size-6 lg:size-4" />
                  </span>
                ) : (
                  <Icon aria-hidden className="size-5 lg:mx-1" />
                )}
                <span className="max-w-full truncate">{t[item.key]}</span>
              </a>
            </li>
          )
        })}
      </ul>
    </nav>
  )
}
