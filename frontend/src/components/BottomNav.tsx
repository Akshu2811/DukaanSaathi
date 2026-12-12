import { useI18n } from '../i18n/useI18n.ts'
import { href } from '../router.ts'

const ITEMS = [
  { path: '/', icon: '🏠', key: 'navHome' },
  { path: '/sale', icon: '🧾', key: 'navSale' },
  { path: '/repayment', icon: '💵', key: 'navRepayment' },
  { path: '/purchases', icon: '📦', key: 'navPurchases' },
  { path: '/customers', icon: '👥', key: 'navCustomers' },
  { path: '/history', icon: '📜', key: 'navHistory' },
] as const

function isActive(current: string, path: string): boolean {
  return path === '/' ? current === '/' : current === path || current.startsWith(`${path}/`)
}

export function BottomNav({ currentPath }: { currentPath: string }) {
  const { t } = useI18n()
  return (
    <nav className="fixed inset-x-0 bottom-0 z-10 border-t border-stone-200 bg-white/95 backdrop-blur dark:border-stone-800 dark:bg-stone-950/95">
      <ul className="mx-auto grid max-w-3xl grid-cols-6">
        {ITEMS.map((item) => {
          const active = isActive(currentPath, item.path)
          return (
            <li key={item.path}>
              <a
                href={href(item.path)}
                aria-current={active ? 'page' : undefined}
                className={`flex min-h-16 flex-col items-center justify-center gap-0.5 px-1 text-xs ${
                  active ? 'font-semibold text-orange-700 dark:text-orange-400' : 'text-stone-600 dark:text-stone-400'
                }`}
              >
                <span aria-hidden className="text-lg leading-none">
                  {item.icon}
                </span>
                <span className="truncate">{t[item.key]}</span>
              </a>
            </li>
          )
        })}
      </ul>
    </nav>
  )
}
