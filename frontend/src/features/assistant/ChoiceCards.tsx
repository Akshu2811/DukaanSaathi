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
      <Card className="border-warning/50">
        <h3 className="mb-1 font-semibold">{t.verifyTitle}</h3>
        <p className="mb-3 text-sm text-muted">{t.verifyText}</p>
        <div className="mb-3 rounded-xl bg-sunken p-3" data-testid="assistant-verify">
          <p className="text-lg font-semibold">{customer.full_name}</p>
          <p className="text-muted">{describe(customer)}</p>
        </div>
        <Button className="w-full" disabled={busy} onClick={() => onSelect(customer)}>
          {t.verifyConfirm}
        </Button>
      </Card>
    )
  }

  const suggestion = offer.type === 'suggestion'
  return (
    <Card className={suggestion ? 'border-dashed border-warning/50' : ''}>
      <p className="mb-2 text-sm text-muted">
        {suggestion ? t.chooseSuggestion : t.chooseCustomer}
      </p>
      <div className="flex flex-col gap-2" data-testid={suggestion ? 'assistant-suggestions' : 'assistant-candidates'}>
        {offer.customers.map((customer) => (
          <button
            key={customer.id}
            type="button"
            disabled={busy}
            onClick={() => onSelect(customer)}
            className="min-h-12 rounded-xl border border-line px-4 py-2 text-left hover:bg-sunken disabled:opacity-50"
          >
            <span className="font-medium">{customer.full_name}</span>
            <span className="ml-2 text-sm text-muted">{describe(customer)}</span>
          </button>
        ))}
      </div>
    </Card>
  )
}
