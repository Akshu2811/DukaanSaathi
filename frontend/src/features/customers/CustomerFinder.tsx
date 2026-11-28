import { useState, type KeyboardEvent } from 'react'
import { addCustomerAlias, identifyCustomer } from '../../api/client.ts'
import type { Customer, IdentifyResponse, NamePart } from '../../api/types.ts'
import { Button, ErrorBanner, Field } from '../../components/ui.tsx'
import { useI18n } from '../../i18n/useI18n.ts'
import { href } from '../../router.ts'

interface Props {
  value: Customer | null
  onChange: (customer: Customer | null) => void
}

interface PendingSuggestion {
  customer: Customer
  part: NamePart
  spelling: string
}

function describe(customer: Customer, noMobile: string): string {
  return `${customer.code} · ${customer.mobile ?? noMobile}`
}

/**
 * Progressive customer identification, backed by POST /customers/identify:
 * first name → surname if ambiguous → mobile if still ambiguous → explicit pick.
 * Names match by canonical spelling or verified alias, in any script. Suggestions (by
 * transliteration or sound) are only offered: the shopkeeper confirms before one is used,
 * and may choose to remember the typed spelling as a verified alias.
 */
export function CustomerFinder({ value, onChange }: Props) {
  const { t } = useI18n()
  const [firstName, setFirstName] = useState('')
  const [lastName, setLastName] = useState('')
  const [mobile, setMobile] = useState('')
  const [result, setResult] = useState<IdentifyResponse | null>(null)
  const [pending, setPending] = useState<PendingSuggestion | null>(null)
  const [error, setError] = useState<unknown>(null)
  const [busy, setBusy] = useState(false)

  const choose = (customer: Customer) => {
    setResult(null)
    setPending(null)
    setError(null)
    onChange(customer)
  }

  if (value) {
    return (
      <div className="flex items-center justify-between gap-3 rounded-xl border border-emerald-300 bg-emerald-50 p-3 dark:border-emerald-800 dark:bg-emerald-950">
        <div>
          <p className="font-semibold" data-testid="selected-customer">
            {value.full_name}
          </p>
          <p className="text-sm text-stone-600 dark:text-stone-400">{describe(value, t.noMobile)}</p>
        </div>
        <Button variant="secondary" onClick={() => onChange(null)}>
          {t.change}
        </Button>
      </div>
    )
  }

  async function find() {
    if (!firstName.trim()) return
    setBusy(true)
    setError(null)
    setPending(null)
    try {
      const response = await identifyCustomer({
        first_name: firstName,
        last_name: lastName.trim() || null,
        mobile: mobile.trim() || null,
      })
      if (response.status === 'matched' && response.customer) choose(response.customer)
      else setResult(response)
    } catch (err) {
      setError(err)
    } finally {
      setBusy(false)
    }
  }

  async function acceptSuggestion(remember: boolean) {
    if (!pending) return
    setBusy(true)
    setError(null)
    try {
      // Only after the shopkeeper explicitly chose "remember" is the spelling saved.
      if (remember) await addCustomerAlias(pending.customer.id, pending.part, pending.spelling)
      choose(pending.customer)
    } catch (err) {
      setError(err)
    } finally {
      setBusy(false)
    }
  }

  const onEnter = (event: KeyboardEvent<HTMLInputElement>) => {
    if (event.key === 'Enter') {
      event.preventDefault()
      void find()
    }
  }

  const status = result?.status
  const showSurname = status === 'needs_surname' || status === 'needs_mobile' || lastName !== ''
  const showMobile = status === 'needs_mobile' || mobile !== ''
  const notFoundText =
    result?.not_found_at === 'first_name'
      ? t.notFoundFirst
      : result?.not_found_at === 'last_name'
        ? t.notFoundLast
        : t.notFoundMobile
  const suggestionPart: NamePart = result?.not_found_at === 'last_name' ? 'last' : 'first'
  const typedSpelling = (suggestionPart === 'last' ? lastName : firstName).trim()

  return (
    <div className="flex flex-col gap-3">
      <Field
        label={t.enterFirstName}
        value={firstName}
        onChange={(e) => {
          setFirstName(e.target.value)
          setResult(null)
          setPending(null)
        }}
        onKeyDown={onEnter}
        autoComplete="off"
      />
      {showSurname && (
        <Field
          label={t.lastName}
          value={lastName}
          onChange={(e) => setLastName(e.target.value)}
          onKeyDown={onEnter}
          autoComplete="off"
        />
      )}
      {showMobile && (
        <Field
          label={t.mobile}
          value={mobile}
          inputMode="tel"
          onChange={(e) => setMobile(e.target.value)}
          onKeyDown={onEnter}
          autoComplete="off"
        />
      )}
      <Button variant="secondary" onClick={() => void find()} disabled={busy || !firstName.trim()}>
        {t.find}
      </Button>

      <ErrorBanner error={error} />

      {status === 'needs_surname' && <p className="text-sm text-amber-700 dark:text-amber-400">{t.needsSurname}</p>}
      {status === 'needs_mobile' && (
        <p className="text-sm text-amber-700 dark:text-amber-400">
          {result?.requires_explicit_selection ? t.pickFromList : t.needsMobile}
        </p>
      )}
      {status === 'not_found' && (
        <div className="flex flex-col gap-2 text-sm text-stone-600 dark:text-stone-400">
          <p>{notFoundText}</p>
          {result && result.suggestions.length > 0 && !pending && (
            <div className="flex flex-col gap-2" data-testid="suggestions">
              <p>{t.didYouMean}</p>
              {result.suggestions.map((s) => (
                <button
                  key={s.id}
                  type="button"
                  onClick={() => setPending({ customer: s, part: suggestionPart, spelling: typedSpelling })}
                  className="min-h-12 rounded-xl border border-dashed border-amber-400 px-4 py-2 text-left text-stone-900 dark:text-stone-100"
                >
                  <span className="font-medium">{s.full_name}</span>
                  <span className="ml-2 text-sm text-stone-500">{describe(s, t.noMobile)}</span>
                </button>
              ))}
            </div>
          )}
          <p>
            {t.correctSpelling}{' '}
            <a className="font-semibold text-orange-700 underline dark:text-orange-400" href={href('/customers/new')}>
              {t.registerNew}
            </a>
          </p>
        </div>
      )}

      {pending && (
        <div className="flex flex-col gap-2 rounded-xl border border-amber-300 bg-amber-50 p-3 dark:border-amber-800 dark:bg-amber-950">
          <p className="font-semibold">{t.useThisCustomer(pending.customer.full_name)}</p>
          <p className="text-sm text-stone-600 dark:text-stone-400">{describe(pending.customer, t.noMobile)}</p>
          <Button onClick={() => void acceptSuggestion(false)} disabled={busy}>
            {t.yesUse}
          </Button>
          {pending.spelling && (
            <Button variant="secondary" onClick={() => void acceptSuggestion(true)} disabled={busy}>
              {t.yesUseAndRemember(pending.spelling)}
            </Button>
          )}
          <Button variant="secondary" onClick={() => setPending(null)} disabled={busy}>
            {t.cancel}
          </Button>
        </div>
      )}

      {result && result.candidates.length > 0 && (
        <div className="flex flex-col gap-2">
          <p className="text-sm text-stone-600 dark:text-stone-400">{t.orChoose}</p>
          {result.candidates.map((candidate) => (
            <button
              key={candidate.id}
              type="button"
              onClick={() => choose(candidate)}
              className="min-h-12 rounded-xl border border-stone-300 px-4 py-2 text-left hover:bg-stone-50 dark:border-stone-700 dark:hover:bg-stone-800"
            >
              <span className="font-medium">{candidate.full_name}</span>
              <span className="ml-2 text-sm text-stone-500">{describe(candidate, t.noMobile)}</span>
            </button>
          ))}
        </div>
      )}
    </div>
  )
}
