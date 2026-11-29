import type { AssistantOffer, CustomerBrief } from '../../api/types.ts'
import { Button, Card } from '../../components/ui.tsx'
import { useI18n } from '../../i18n/useI18n.ts'

interface Props {
  offer: AssistantOffer
  busy: boolean
  onSelect: (customer: CustomerBrief) => void
}

/** Customer cards offered by the backend. A tap sends a selection-only request with the offer id. */
export function ChoiceCards({ offer, busy, onSelect }: Props) {
  const { t } = useI18n()
  const describe = (c: CustomerBrief) => `${c.code} · ${c.mobile ?? t.noMobile}`

  if (offer.type === 'verify_namesake') {
    const customer = offer.customers[0]
    if (!customer) return null
    return (
      <Card className="border-amber-400 dark:border-amber-700">
        <h3 className="mb-1 font-semibold">{t.verifyTitle}</h3>
        <p className="mb-3 text-sm text-stone-600 dark:text-stone-400">{t.verifyText}</p>
        <div className="mb-3 rounded-xl bg-stone-100 p-3 dark:bg-stone-800" data-testid="assistant-verify">
          <p className="text-lg font-semibold">{customer.full_name}</p>
          <p className="text-stone-600 dark:text-stone-400">{describe(customer)}</p>
        </div>
        <Button className="w-full" disabled={busy} onClick={() => onSelect(customer)}>
          {t.verifyConfirm}
        </Button>
      </Card>
    )
  }

  const suggestion = offer.type === 'suggestion'
  return (
    <Card className={suggestion ? 'border-dashed border-amber-400 dark:border-amber-700' : ''}>
      <p className="mb-2 text-sm text-stone-600 dark:text-stone-400">
        {suggestion ? t.chooseSuggestion : t.chooseCustomer}
      </p>
      <div className="flex flex-col gap-2" data-testid={suggestion ? 'assistant-suggestions' : 'assistant-candidates'}>
        {offer.customers.map((customer) => (
          <button
            key={customer.id}
            type="button"
            disabled={busy}
            onClick={() => onSelect(customer)}
            className="min-h-12 rounded-xl border border-stone-300 px-4 py-2 text-left hover:bg-stone-50 disabled:opacity-50 dark:border-stone-700 dark:hover:bg-stone-800"
          >
            <span className="font-medium">{customer.full_name}</span>
            <span className="ml-2 text-sm text-stone-500">{describe(customer)}</span>
          </button>
        ))}
      </div>
    </Card>
  )
}
