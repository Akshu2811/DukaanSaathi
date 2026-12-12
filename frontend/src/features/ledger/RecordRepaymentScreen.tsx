import { useState, type FormEvent } from 'react'
import { ApiError, getCustomer, previewRepayment, recordRepayment } from '../../api/client.ts'
import type { PaymentMethod, RecordResult, RepaymentPreview, RepaymentRequest } from '../../api/types.ts'
import { Button, Card, ErrorBanner, Field, Money, Row, ScreenTitle } from '../../components/ui.tsx'
import { useApi } from '../../hooks/useApi.ts'
import { usePreselectedCustomer } from '../../hooks/usePreselectedCustomer.ts'
import { useI18n } from '../../i18n/useI18n.ts'
import { newIdempotencyKey } from '../../lib/format.ts'
import { parseRupeesToPaise } from '../../lib/money.ts'
import { href } from '../../router.ts'
import { CustomerFinder } from '../customers/CustomerFinder.tsx'
import { VerifyCustomerCard } from '../customers/VerifyCustomerCard.tsx'

interface Props {
  initialCustomerId?: number | null
}

interface Pending {
  request: RepaymentRequest
  preview: RepaymentPreview
  key: string
}

export function RecordRepaymentScreen({ initialCustomerId = null }: Props) {
  const { t } = useI18n()
  const [customer, setCustomer] = usePreselectedCustomer(initialCustomerId)
  // Shown for context only. It comes from the backend, which re-checks the balance on save.
  const current = useApi(
    (signal) => (customer ? getCustomer(customer.id, signal) : Promise.resolve(null)),
    customer ? String(customer.id) : 'none',
  )
  const balance = customer && current.data?.id === customer.id ? current.data.balance_paise : null
  const [amount, setAmount] = useState('')
  // Nothing chosen until the shopkeeper taps Cash or UPI: the method is never assumed (QA D-01).
  const [method, setMethod] = useState<PaymentMethod | null>(null)
  const [methodError, setMethodError] = useState<string | null>(null)
  const [note, setNote] = useState('')
  const [amountError, setAmountError] = useState<string | null>(null)
  const [customerError, setCustomerError] = useState<string | null>(null)
  const [pending, setPending] = useState<Pending | null>(null)
  const [result, setResult] = useState<RecordResult | null>(null)
  const [error, setError] = useState<unknown>(null)
  const [busy, setBusy] = useState(false)
  const [needsVerification, setNeedsVerification] = useState(false)
  const [verifiedCustomerId, setVerifiedCustomerId] = useState<number | null>(null)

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
    setAmount('')
    setMethod(null)
    setMethodError(null)
    setNote('')
    setAmountError(null)
    setCustomerError(null)
    setPending(null)
    setResult(null)
    setError(null)
  }

  function review(event: FormEvent) {
    event.preventDefault()
    void runReview(customer !== null && verifiedCustomerId === customer.id)
  }

  async function runReview(identityConfirmed: boolean) {
    const amountPaise = parseRupeesToPaise(amount)
    setAmountError(amountPaise === null ? t.invalidAmount : null)
    setCustomerError(customer ? null : t.selectCustomerFirst)
    setMethodError(method === null ? t.expenseMethodRequired : null)
    if (amountPaise === null || !customer || method === null) return

    const request: RepaymentRequest = {
      customer_id: customer.id,
      amount_paise: amountPaise,
      method,
      note: note.trim() || null,
      identity_confirmed: identityConfirmed,
    }
    setBusy(true)
    setError(null)
    try {
      const preview = await previewRepayment(request)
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
      setResult(await recordRepayment({ ...pending.request, confirmed: true, idempotency_key: pending.key }))
    } catch (err) {
      setError(err)
    } finally {
      setBusy(false)
    }
  }

  if (result) {
    return (
      <div className="flex flex-col gap-4">
        <ScreenTitle>{t.repaymentSaved}</ScreenTitle>
        <Card>
          <dl>
            <Row label={t.customer}>{result.transaction.customer?.full_name}</Row>
            <Row label={t.amount}>
              <Money paise={result.transaction.repayment_paise} />
            </Row>
            <Row label={t.paymentMethod}>
              {result.transaction.repayment_method === 'upi' ? t.methodUpi : t.methodCash}
            </Row>
            <Row label={t.newBalance} strong>
              <Money paise={result.customer_balance_paise ?? 0} />
            </Row>
          </dl>
        </Card>
        <div className="flex flex-col gap-3 sm:flex-row">
          <Button onClick={reset}>{t.recordAnother}</Button>
          <a
            href={href(`/customers/${result.transaction.customer?.id}`)}
            className="flex min-h-12 items-center justify-center rounded-xl border border-stone-300 px-4 font-semibold dark:border-stone-700"
          >
            {t.viewLedger}
          </a>
        </div>
      </div>
    )
  }

  const overpaymentBalance =
    error instanceof ApiError && error.code === 'REPAYMENT_EXCEEDS_BALANCE'
      ? Number(error.details.balance_paise)
      : null

  return (
    <div className="flex flex-col gap-4">
      <ScreenTitle>{t.recordRepayment}</ScreenTitle>

      <Card>
        <h3 className="mb-3 font-semibold">{t.customer}</h3>
        <CustomerFinder value={customer} onChange={edit(setCustomer)} />
        {customerError && !customer && (
          <p className="mt-2 text-sm text-red-600 dark:text-red-400">{customerError}</p>
        )}
        {customer && balance !== null && (
          <dl className="mt-3">
            <Row label={t.currentBalance} strong>
              <Money paise={balance} />
            </Row>
          </dl>
        )}
      </Card>

      <Card>
        <form className="flex flex-col gap-4" onSubmit={review} noValidate>
          <Field
            label={t.amountReceived}
            inputMode="decimal"
            value={amount}
            onChange={(e) => edit(setAmount)(e.target.value)}
            error={amountError}
          />
          <fieldset>
            <legend className="mb-2 text-sm font-medium">{t.paymentMethod}</legend>
            <div className="grid grid-cols-2 gap-2" role="radiogroup" aria-label={t.paymentMethod}>
              {(['cash', 'upi'] as const).map((value) => (
                <label
                  key={value}
                  className={`flex min-h-12 cursor-pointer items-center justify-center gap-2 rounded-xl border px-4 font-semibold ${
                    method === value
                      ? 'border-orange-700 bg-orange-50 text-orange-900 dark:bg-orange-950 dark:text-orange-100'
                      : 'border-stone-300 dark:border-stone-700'
                  }`}
                >
                  <input
                    type="radio"
                    name="repayment-method"
                    value={value}
                    className="accent-orange-700"
                    checked={method === value}
                    onChange={() => {
                      edit(setMethod)(value)
                      setMethodError(null)
                    }}
                  />
                  {value === 'upi' ? t.methodUpi : t.methodCash}
                </label>
              ))}
            </div>
            {methodError && <p className="mt-1 text-sm text-red-600 dark:text-red-400">{methodError}</p>}
          </fieldset>
          <Field
            label={`${t.note} (${t.optional})`}
            value={note}
            maxLength={200}
            onChange={(e) => edit(setNote)(e.target.value)}
          />
          {!pending && (
            <Button type="submit" disabled={busy}>
              {t.review}
            </Button>
          )}
        </form>
      </Card>

      <ErrorBanner error={error}>
        {overpaymentBalance !== null && !Number.isNaN(overpaymentBalance) && (
          <p className="mt-1 font-semibold">
            {t.currentBalance}: <Money paise={overpaymentBalance} />
          </p>
        )}
      </ErrorBanner>

      {needsVerification && customer && (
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
          <dl data-testid="repayment-preview">
            <Row label={t.customer}>
              {pending.preview.customer.full_name} ({pending.preview.customer.code})
            </Row>
            <Row label={t.amount} strong>
              <Money paise={pending.preview.amount_paise} />
            </Row>
            <Row label={t.paymentMethod}>{pending.preview.method === 'upi' ? t.methodUpi : t.methodCash}</Row>
            <Row label={t.balanceBefore}>
              <Money paise={pending.preview.balance_before_paise} />
            </Row>
            <Row label={t.balanceAfter} strong>
              <Money paise={pending.preview.balance_after_paise} />
            </Row>
          </dl>
          {pending.preview.method === 'upi' && <p className="mt-2 text-sm text-stone-500">{t.upiNotVerified}</p>}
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
