import { useState, type FormEvent } from 'react'
import { ApiError, registerCustomer, transliterateNames } from '../../api/client.ts'
import type { RegisterCustomerRequest, RegisterCustomerResponse, TransliterateResponse } from '../../api/types.ts'
import { Button, Card, ErrorBanner, Field, ScreenTitle } from '../../components/ui.tsx'
import { useI18n } from '../../i18n/useI18n.ts'
import { isLatinName } from '../../lib/script.ts'
import { href } from '../../router.ts'

interface Confirming {
  proposals: TransliterateResponse
  englishFirst: string
  englishLast: string
}

/**
 * Registration. Names typed in Telugu or Hindi get a proposed English (Latin) spelling that
 * the shopkeeper must confirm or correct; the original spelling is saved as a verified alias.
 */
export function RegisterCustomerScreen() {
  const { t } = useI18n()
  const [firstName, setFirstName] = useState('')
  const [lastName, setLastName] = useState('')
  const [mobile, setMobile] = useState('')
  const [confirming, setConfirming] = useState<Confirming | null>(null)
  const [error, setError] = useState<unknown>(null)
  const [busy, setBusy] = useState(false)
  const [result, setResult] = useState<RegisterCustomerResponse | null>(null)

  async function save(body: RegisterCustomerRequest) {
    setResult(await registerCustomer(body))
  }

  async function submit(event: FormEvent) {
    event.preventDefault()
    setBusy(true)
    setError(null)
    try {
      if (isLatinName(firstName) && isLatinName(lastName)) {
        await save({ first_name: firstName, last_name: lastName, mobile: mobile.trim() || null })
        return
      }
      const proposals = await transliterateNames(firstName, lastName)
      setConfirming({
        proposals,
        englishFirst: proposals.first_name.proposal,
        englishLast: proposals.last_name.proposal,
      })
    } catch (err) {
      setError(err)
    } finally {
      setBusy(false)
    }
  }

  async function confirmRegistration() {
    if (!confirming) return
    const { proposals } = confirming
    setBusy(true)
    setError(null)
    try {
      await save({
        first_name: confirming.englishFirst,
        last_name: confirming.englishLast,
        mobile: mobile.trim() || null,
        native_first_name: proposals.first_name.needs_confirmation ? proposals.first_name.input : null,
        native_last_name: proposals.last_name.needs_confirmation ? proposals.last_name.input : null,
        transliteration_confirmed: true,
      })
    } catch (err) {
      setError(err)
    } finally {
      setBusy(false)
    }
  }

  if (result) {
    const c = result.customer
    return (
      <div className="flex flex-col gap-4">
        <ScreenTitle>{t.registered}</ScreenTitle>
        <Card>
          <p className="text-lg font-semibold">{c.full_name}</p>
          <p className="text-stone-500">
            {c.code}
            {c.mobile ? ` · ${c.mobile}` : ''}
          </p>
          {c.aliases.length > 0 && (
            <p className="mt-2 text-sm text-stone-600 dark:text-stone-400">
              {t.spellings}: {c.aliases.map((a) => a.alias).join(', ')}
            </p>
          )}
          {result.warnings.includes('SAME_NAME_CUSTOMER_WITHOUT_MOBILE') && (
            <p className="mt-3 rounded-xl bg-amber-50 p-3 text-sm text-amber-800 dark:bg-amber-950 dark:text-amber-200">
              {t.sameNameWarning}
            </p>
          )}
        </Card>
        <div className="flex flex-col gap-3 sm:flex-row">
          <a
            href={href(`/sale?customer=${c.id}`)}
            className="flex min-h-12 flex-1 items-center justify-center rounded-xl bg-orange-700 px-4 font-semibold text-white"
          >
            {t.recordSale}
          </a>
          <a
            href={href(`/customers/${c.id}`)}
            className="flex min-h-12 flex-1 items-center justify-center rounded-xl border border-stone-300 px-4 font-semibold dark:border-stone-700"
          >
            {t.viewLedger}
          </a>
        </div>
      </div>
    )
  }

  const code = error instanceof ApiError ? error.code : null
  const field = error instanceof ApiError ? (error.details.field as string | undefined) : undefined
  const mobileProblem =
    code === 'MOBILE_REQUIRED_FOR_DUPLICATE_NAME' || code === 'MOBILE_ALREADY_REGISTERED' || code === 'INVALID_MOBILE'

  if (confirming) {
    const { proposals } = confirming
    return (
      <div className="flex flex-col gap-4">
        <ScreenTitle>{t.englishSpelling}</ScreenTitle>
        <Card className="border-orange-300 dark:border-orange-800">
          <p className="mb-4 text-sm text-stone-600 dark:text-stone-400">{t.transliterationNote}</p>
          <div className="flex flex-col gap-4" data-testid="transliteration-confirm">
            <Field
              label={t.firstName}
              value={confirming.englishFirst}
              hint={`${t.originalSpelling}: ${proposals.first_name.input}`}
              onChange={(e) => setConfirming({ ...confirming, englishFirst: e.target.value })}
            />
            <Field
              label={t.lastName}
              value={confirming.englishLast}
              hint={`${t.originalSpelling}: ${proposals.last_name.input}`}
              onChange={(e) => setConfirming({ ...confirming, englishLast: e.target.value })}
            />
          </div>
          <div className="mt-4 flex flex-col gap-3">
            <ErrorBanner error={error} />
            <div className="flex gap-3">
              <Button variant="secondary" className="flex-1" onClick={() => setConfirming(null)} disabled={busy}>
                {t.cancel}
              </Button>
              <Button
                className="flex-1"
                onClick={() => void confirmRegistration()}
                disabled={busy || !confirming.englishFirst.trim() || !confirming.englishLast.trim()}
              >
                {busy ? t.saving : t.confirmRegister}
              </Button>
            </div>
          </div>
        </Card>
      </div>
    )
  }

  return (
    <div className="flex flex-col gap-4">
      <ScreenTitle>{t.addCustomer}</ScreenTitle>
      <Card>
        <form className="flex flex-col gap-4" onSubmit={submit} noValidate>
          <Field
            label={t.firstName}
            value={firstName}
            required
            autoComplete="off"
            onChange={(e) => setFirstName(e.target.value)}
            error={field === 'first_name' ? ' ' : null}
          />
          <Field
            label={t.lastName}
            value={lastName}
            required
            autoComplete="off"
            onChange={(e) => setLastName(e.target.value)}
            error={field === 'last_name' ? ' ' : null}
          />
          <Field
            label={`${t.mobile} (${t.optional})`}
            value={mobile}
            inputMode="tel"
            autoComplete="off"
            hint={t.mobileHelp}
            onChange={(e) => setMobile(e.target.value)}
            error={mobileProblem ? ' ' : null}
          />
          <ErrorBanner error={error} />
          <Button type="submit" disabled={busy || !firstName.trim() || !lastName.trim()}>
            {busy ? t.saving : t.register}
          </Button>
        </form>
      </Card>
    </div>
  )
}
