import { useState, type FormEvent } from 'react'
import { ApiError, previewSale, recordSale } from '../../api/client.ts'
import type { RecordResult, SalePreview, SaleRequest } from '../../api/types.ts'
import { Button, Card, ErrorBanner, Field, Money, Row, ScreenTitle } from '../../components/ui.tsx'
import { usePreselectedCustomer } from '../../hooks/usePreselectedCustomer.ts'
import { useI18n } from '../../i18n/useI18n.ts'
import { newIdempotencyKey } from '../../lib/format.ts'
import { breakdown, type Breakdown } from '../../lib/breakdown.ts'
import { formatPaise, parseRupeesToPaise } from '../../lib/money.ts'
import { href } from '../../router.ts'
import { CustomerFinder } from '../customers/CustomerFinder.tsx'
import { VerifyCustomerCard } from '../customers/VerifyCustomerCard.tsx'

interface Props {
  initialCustomerId?: number | null
}

interface Pending {
  request: SaleRequest
  preview: SalePreview
  key: string
}

/**
 * Record a sale in three steps: fill the form, review the server's preview, then confirm.
 * Cash + UPI + udhaar (credit) = total. UPI is what the shopkeeper declares; it is not verified.
 * The credit amount and the new balance always come from the backend.
 */
export function RecordSaleScreen({ initialCustomerId = null }: Props) {
  const { t } = useI18n()
  const [walkIn, setWalkIn] = useState(false)
  const [customer, setCustomer] = usePreselectedCustomer(initialCustomerId)
  const [total, setTotal] = useState('')
  const [cash, setCash] = useState('')
  const [upi, setUpi] = useState('')
  const [credit, setCredit] = useState('')
  const [note, setNote] = useState('')
  const [fieldErrors, setFieldErrors] = useState<{
    total?: string
    cash?: string
    upi?: string
    credit?: string
    customer?: string
  }>({})
  const [pending, setPending] = useState<Pending | null>(null)
  const [result, setResult] = useState<RecordResult | null>(null)
  const [error, setError] = useState<unknown>(null)
  const [busy, setBusy] = useState(false)
  // Set when the backend blocks a customer who shares a full name; cleared by a new customer.
  const [needsVerification, setNeedsVerification] = useState(false)
  const [verifiedCustomerId, setVerifiedCustomerId] = useState<number | null>(null)

  // Any edit after a review discards the preview, so what gets confirmed is always what was shown.
  const edit =
    <T,>(setter: (value: T) => void) =>
    (value: T) => {
      setter(value)
      setPending(null)
      setError(null)
      setNeedsVerification(false)
    }

  function reset() {
    setVerifiedCustomerId(null)
    setNeedsVerification(false)
    setCustomer(null)
    setWalkIn(false)
    setTotal('')
    setCash('')
    setUpi('')
    setCredit('')
    setNote('')
    setFieldErrors({})
    setPending(null)
    setResult(null)
    setError(null)
  }

  /** Quick buttons: fully cash, fully UPI, or all on udhaar. */
  function fill(cashValue: string, upiValue: string, creditValue: string) {
    edit(setCash)(cashValue)
    setUpi(upiValue)
    setCredit(creditValue)
  }

  // The udhaar box is hidden for a walk-in sale, so a value typed before ticking Walk-in is
  // ignored, not cleared: it applies again if Walk-in is unticked. The hidden customer is
  // handled the same way (customer_id is null while Walk-in is ticked).
  const creditInput = walkIn ? '' : credit
  const check = breakdown(total, cash, upi, creditInput, walkIn)

  function review(event: FormEvent) {
    event.preventDefault()
    void runReview(customer !== null && verifiedCustomerId === customer.id)
  }

  async function runReview(identityConfirmed: boolean) {
    const totalPaise = parseRupeesToPaise(total)
    // An empty cash or UPI box means nothing was paid that way.
    const cashPaise = cash.trim() === '' ? 0 : parseRupeesToPaise(cash)
    const upiPaise = upi.trim() === '' ? 0 : parseRupeesToPaise(upi)
    const creditPaise = creditInput.trim() === '' ? undefined : parseRupeesToPaise(creditInput)
    const errors = {
      total: totalPaise === null ? t.invalidAmount : undefined,
      cash: cashPaise === null ? t.invalidAmount : undefined,
      upi: upiPaise === null ? t.invalidAmount : undefined,
      credit: creditPaise === null ? t.invalidAmount : undefined,
      customer: !walkIn && !customer ? t.selectCustomerFirst : undefined,
    }
    setFieldErrors(errors)
    if (totalPaise === null || cashPaise === null || upiPaise === null || creditPaise === null || errors.customer) return
    if (check?.problem) return // shown under the amounts

    const request: SaleRequest = {
      customer_id: walkIn ? null : (customer?.id ?? null),
      total_paise: totalPaise,
      cash_paise: cashPaise,
      upi_paise: upiPaise,
      // Sent only when typed: the server then checks cash + UPI + udhaar = total.
      ...(creditPaise !== undefined ? { credit_paise: creditPaise } : {}),
      note: note.trim() || null,
      identity_confirmed: !walkIn && identityConfirmed,
    }
    setBusy(true)
    setError(null)
    try {
      const preview = await previewSale(request)
      setPending({ request, preview, key: newIdempotencyKey() })
    } catch (err) {
      if (err instanceof ApiError && err.code === 'CUSTOMER_VERIFICATION_REQUIRED') setNeedsVerification(true)
      else setError(err)
    } finally {
      setBusy(false)
    }
  }

  async function confirm() {
    if (!pending) return
    setBusy(true)
    setError(null)
    try {
      // The same key is reused if the user retries after an error, so a sale is never saved twice.
      setResult(await recordSale({ ...pending.request, confirmed: true, idempotency_key: pending.key }))
    } catch (err) {
      setError(err)
    } finally {
      setBusy(false)
    }
  }

  if (result) {
    const tx = result.transaction
    return (
      <div className="flex flex-col gap-4">
        <ScreenTitle>{t.saleSaved}</ScreenTitle>
        <Card>
          <dl>
            <Row label={t.customer}>{tx.customer?.full_name ?? t.walkInCustomer}</Row>
            <Row label={t.total}>
              <Money paise={tx.total_paise} />
            </Row>
            <Row label={t.cash}>
              <Money paise={tx.cash_paise} />
            </Row>
            <Row label={t.upi}>
              <Money paise={tx.upi_paise} />
            </Row>
            <Row label={t.credit}>
              <Money paise={tx.credit_paise} />
            </Row>
            {result.customer_balance_paise !== null && (
              <Row label={t.newBalance} strong>
                <Money paise={result.customer_balance_paise} />
              </Row>
            )}
          </dl>
        </Card>
        <div className="flex flex-col gap-3 sm:flex-row">
          <Button onClick={reset}>{t.recordAnother}</Button>
          {tx.customer && (
            <a
              href={href(`/customers/${tx.customer.id}`)}
              className="flex min-h-12 items-center justify-center rounded-xl border border-stone-300 px-4 font-semibold dark:border-stone-700"
            >
              {t.viewLedger}
            </a>
          )}
        </div>
      </div>
    )
  }

  return (
    <div className="flex flex-col gap-4">
      <ScreenTitle>{t.recordSale}</ScreenTitle>

      <Card>
        <h3 className="mb-3 font-semibold">{t.customer}</h3>
        <label className="mb-3 flex min-h-11 items-center gap-3">
          <input
            type="checkbox"
            className="size-5 accent-orange-700"
            checked={walkIn}
            onChange={(e) => edit(setWalkIn)(e.target.checked)}
          />
          <span>{t.walkIn}</span>
        </label>
        {!walkIn && <CustomerFinder value={customer} onChange={edit(setCustomer)} />}
        {fieldErrors.customer && !walkIn && !customer && (
          <p className="mt-2 text-sm text-red-600 dark:text-red-400">{fieldErrors.customer}</p>
        )}
      </Card>

      <Card>
        <form className="flex flex-col gap-4" onSubmit={review} noValidate>
          <Field
            label={t.totalAmount}
            inputMode="decimal"
            value={total}
            onChange={(e) => edit(setTotal)(e.target.value)}
            error={fieldErrors.total}
          />
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <Field
              label={t.cashReceived}
              inputMode="decimal"
              value={cash}
              onChange={(e) => edit(setCash)(e.target.value)}
              error={fieldErrors.cash}
            />
            <Field
              label={t.upiReceived}
              inputMode="decimal"
              value={upi}
              onChange={(e) => edit(setUpi)(e.target.value)}
              error={fieldErrors.upi}
            />
          </div>
          {!walkIn && (
            <Field
              label={`${t.creditAmount} (${t.optional})`}
              hint={t.creditAmountHint}
              inputMode="decimal"
              value={credit}
              onChange={(e) => edit(setCredit)(e.target.value)}
              error={fieldErrors.credit}
            />
          )}
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
            <Button variant="secondary" onClick={() => fill(total, '', '')}>
              {t.fullyPaid}
            </Button>
            <Button variant="secondary" onClick={() => fill('', total, '')}>
              {t.fullyUpi}
            </Button>
            {!walkIn && (
              <Button variant="secondary" onClick={() => fill('0', '0', '')}>
                {t.fullCredit}
              </Button>
            )}
          </div>
          {check && <BreakdownStatus check={check} />}
          <Field
            label={`${t.note} (${t.optional})`}
            value={note}
            maxLength={200}
            onChange={(e) => edit(setNote)(e.target.value)}
          />
          {!pending && (
            <Button type="submit" disabled={busy || Boolean(check?.problem)}>
              {t.review}
            </Button>
          )}
        </form>
      </Card>

      <ErrorBanner error={error} />

      {needsVerification && customer && !walkIn && (
        <VerifyCustomerCard
          customer={customer}
          busy={busy}
          onVerified={() => {
            setVerifiedCustomerId(customer.id)
            setNeedsVerification(false)
            void runReview(true)
          }}
        />
      )}

      {pending && (
        <Card className="border-orange-300 dark:border-orange-800">
          <h3 className="mb-2 font-semibold">{t.confirmTitle}</h3>
          <dl data-testid="sale-preview">
            <Row label={t.customer}>
              {pending.preview.customer
                ? `${pending.preview.customer.full_name} (${pending.preview.customer.code})`
                : t.walkInCustomer}
            </Row>
            <Row label={t.total}>
              <Money paise={pending.preview.total_paise} />
            </Row>
            <Row label={t.cash}>
              <Money paise={pending.preview.cash_paise} />
            </Row>
            <Row label={t.upi}>
              <Money paise={pending.preview.upi_paise} />
            </Row>
            <Row label={t.credit} strong>
              <Money paise={pending.preview.credit_paise} />
            </Row>
            {pending.preview.balance_before_paise !== null && pending.preview.balance_after_paise !== null && (
              <>
                <Row label={t.balanceBefore}>
                  <Money paise={pending.preview.balance_before_paise} />
                </Row>
                <Row label={t.balanceAfter} strong>
                  <Money paise={pending.preview.balance_after_paise} />
                </Row>
              </>
            )}
          </dl>
          {pending.preview.upi_paise > 0 && <p className="mt-2 text-sm text-stone-500">{t.upiNotVerified}</p>}
          <p className="mt-2 text-sm text-stone-500">{t.notSavedYet}</p>
          <div className="mt-3 flex gap-3">
            <Button variant="secondary" className="flex-1" onClick={() => setPending(null)} disabled={busy}>
              {t.cancel}
            </Button>
            <Button className="flex-1" onClick={() => void confirm()} disabled={busy}>
              {busy ? t.saving : t.confirm}
            </Button>
          </div>
        </Card>
      )}
    </div>
  )
}

/** Shows what is left of the total as the shopkeeper types, or why the amounts don't fit. */
function BreakdownStatus({ check }: { check: Breakdown }) {
  const { t } = useI18n()
  const amount = formatPaise(Math.abs(check.remaining))
  const text =
    check.problem === 'over'
      ? t.breakdownOver(amount)
      : check.problem === 'short'
        ? t.breakdownShort(amount)
        : check.problem === 'walkInCredit'
          ? t.breakdownWalkIn
          : check.remaining > 0
            ? t.breakdownToCredit(amount)
            : t.breakdownBalanced
  return (
    <p
      role="status"
      data-testid="sale-breakdown"
      className={`rounded-lg p-2 text-sm ${
        check.problem
          ? 'bg-red-50 text-red-800 dark:bg-red-950 dark:text-red-200'
          : 'bg-stone-100 text-stone-700 dark:bg-stone-800 dark:text-stone-200'
      }`}
    >
      {text}
    </p>
  )
}
