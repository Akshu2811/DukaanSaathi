import type { AssistantOffer, AssistantProposal } from '../../api/types.ts'
import { Button, Card, Row } from '../../components/ui.tsx'
import { useI18n } from '../../i18n/useI18n.ts'

interface Props {
  proposal: AssistantProposal
  /** The Yes card offered with the proposal; absent while details are still being asked. */
  offer: AssistantOffer | null
  busy: boolean
  onYes: () => void
  onNo: () => void
}

/**
 * A new spelling or a new customer, exactly as the backend proposes it. Nothing is saved until
 * Yes (or a typed "yes") reaches the backend.
 */
export function ProposalCard({ proposal, offer, busy, onYes, onNo }: Props) {
  const { t } = useI18n()
  const ready = offer !== null && (offer.type === 'remember_alias' || offer.type === 'confirm_registration')

  const buttons = ready && (
    <div className="mt-3 flex gap-3">
      <Button variant="secondary" className="flex-1" onClick={onNo} disabled={busy}>
        {t.no}
      </Button>
      <Button className="flex-1" onClick={onYes} disabled={busy}>
        {proposal.kind === 'alias' ? t.rememberYes : t.registerYes}
      </Button>
    </div>
  )

  if (proposal.kind === 'alias') {
    const spelling = proposal.aliases.map((a) => a.alias).join(' ')
    return (
      <Card className="border-sky-300 dark:border-sky-800">
        <div data-testid="assistant-proposal">
          <h3 className="mb-1 font-semibold">{t.rememberTitle}</h3>
          <p className="text-sm">
            {t.rememberText(spelling, proposal.customer ? `${proposal.customer.full_name} (${proposal.customer.code})` : '')}
          </p>
          {proposal.shared_with.length > 0 && (
            <p className="mt-2 rounded-lg bg-amber-50 p-2 text-sm text-amber-900 dark:bg-amber-950 dark:text-amber-200">
              {t.sharedName(proposal.shared_with.map((c) => `${c.full_name} (${c.code})`).join(', '))}
            </p>
          )}
          <p className="mt-2 text-sm text-stone-500">{t.notSavedYet}</p>
          {buttons}
        </div>
      </Card>
    )
  }

  const native = [proposal.native_first_name, proposal.native_last_name].filter(Boolean).join(' ')
  return (
    <Card className="border-sky-300 dark:border-sky-800">
      <div data-testid="assistant-proposal">
        <h3 className="mb-2 font-semibold">{t.newCustomerTitle}</h3>
        <dl>
          <Row label={t.firstName}>{proposal.first_name ?? '—'}</Row>
          <Row label={t.lastName}>{proposal.last_name ?? '—'}</Row>
          <Row label={t.mobile}>{proposal.mobile ?? t.noMobile}</Row>
        </dl>
        {native && ready && <p className="mt-1 text-xs text-stone-500">{t.fromSpelling(native)}</p>}
        {proposal.same_name.length > 0 && (
          <div className="mt-2 rounded-lg bg-amber-50 p-2 text-sm text-amber-900 dark:bg-amber-950 dark:text-amber-200">
            <p>{t.sameNameExists}</p>
            <ul>
              {proposal.same_name.map((c) => (
                <li key={c.id}>
                  {c.full_name} · {c.code} · {c.mobile ?? t.noMobile}
                </li>
              ))}
            </ul>
          </div>
        )}
        <p className="mt-2 text-sm text-stone-500">{ready ? t.notSavedYet : t.awaitingDetails}</p>
        {buttons}
      </div>
    </Card>
  )
}
