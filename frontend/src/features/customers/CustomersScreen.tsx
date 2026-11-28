import { useState } from 'react'
import { listCustomers } from '../../api/client.ts'
import { Card, ErrorBanner, Field, Loading, Money, ScreenTitle } from '../../components/ui.tsx'
import { useApi } from '../../hooks/useApi.ts'
import { useI18n } from '../../i18n/useI18n.ts'
import { href } from '../../router.ts'

export function CustomersScreen() {
  const { t } = useI18n()
  const [search, setSearch] = useState('')
  const { data, error, loading } = useApi((signal) => listCustomers(search, signal), search)

  return (
    <div className="flex flex-col gap-4">
      <div className="flex items-center justify-between gap-3">
        <ScreenTitle>{t.navCustomers}</ScreenTitle>
        <a
          href={href('/customers/new')}
          className="flex min-h-11 items-center rounded-xl bg-orange-700 px-4 font-semibold text-white"
        >
          + {t.addCustomer}
        </a>
      </div>
      <Field
        label={t.searchCustomers}
        type="search"
        value={search}
        onChange={(e) => setSearch(e.target.value)}
      />
      <ErrorBanner error={error} />
      <Card className="p-0 sm:p-0">
        {loading && !data ? (
          <Loading />
        ) : !data || data.length === 0 ? (
          <p className="py-6 text-center text-stone-500">{t.noCustomers}</p>
        ) : (
          <ul className="divide-y divide-stone-100 dark:divide-stone-800">
            {data.map((customer) => (
              <li key={customer.id}>
                <a
                  href={href(`/customers/${customer.id}`)}
                  className="flex min-h-14 items-center justify-between gap-3 px-4 py-3 hover:bg-stone-50 dark:hover:bg-stone-800"
                >
                  <div className="min-w-0">
                    <p className="truncate font-medium">{customer.full_name}</p>
                    <p className="text-sm text-stone-500">
                      {customer.code}
                      {customer.mobile ? ` · ${customer.mobile}` : ''}
                    </p>
                  </div>
                  <Money
                    paise={customer.balance_paise}
                    className={`shrink-0 font-semibold ${customer.balance_paise > 0 ? 'text-orange-700 dark:text-orange-400' : 'text-stone-400'}`}
                  />
                </a>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  )
}
