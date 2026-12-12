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
    <div className="flex max-w-3xl flex-col gap-4">
      <div className="flex items-center justify-between gap-3">
        <ScreenTitle>{t.navCustomers}</ScreenTitle>
        <a
          href={href('/customers/new')}
          className="flex min-h-11 items-center rounded-xl bg-brand px-4 font-semibold text-on-solid"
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
          <p className="py-6 text-center text-muted">{t.noCustomers}</p>
        ) : (
          <ul className="divide-y divide-line">
            {data.map((customer) => (
              <li key={customer.id}>
                <a
                  href={href(`/customers/${customer.id}`)}
                  className="flex min-h-14 items-center gap-3 px-4 py-3 hover:bg-sunken"
                >
                  <span
                    aria-hidden
                    className="flex size-9 shrink-0 items-center justify-center rounded-full bg-brand-soft text-xs font-bold text-brand-fg"
                  >
                    {customer.full_name
                      .split(/\s+/)
                      .slice(0, 2)
                      .map((part) => part.charAt(0))
                      .join('')
                      .toUpperCase()}
                  </span>
                  <div className="min-w-0 flex-1">
                    <p className="truncate font-medium">{customer.full_name}</p>
                    <p className="text-sm text-muted">
                      {customer.code}
                      {customer.mobile ? ` · ${customer.mobile}` : ''}
                    </p>
                  </div>
                  <Money
                    paise={customer.balance_paise}
                    className={`shrink-0 font-semibold ${customer.balance_paise > 0 ? 'text-brand-fg' : 'text-muted'}`}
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
