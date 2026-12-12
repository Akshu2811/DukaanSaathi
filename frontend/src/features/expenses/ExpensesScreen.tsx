import { useId, useState, type FormEvent } from 'react'
import { getFinances, listExpenses, previewExpense, recordExpense } from '../../api/client.ts'
import {
  EXPENSE_CATEGORIES,
  type ExpenseCategory,
  type ExpensePreview,
  type ExpenseRequest,
  type ExpenseResult,
  type PaymentMethod,
} from '../../api/types.ts'
import { Button, Card, ErrorBanner, Field, Loading, Money, Row, ScreenTitle } from '../../components/ui.tsx'
import { useApi } from '../../hooks/useApi.ts'
import { useI18n } from '../../i18n/useI18n.ts'
import { categoryLabel } from '../../lib/expenses.ts'
import { newIdempotencyKey } from '../../lib/format.ts'
import { parseRupeesToPaise } from '../../lib/money.ts'

/**
 * Round 3 Module 3: record an expense (money already paid out), and see money recorded in and
 * out. The screen only collects what the shopkeeper chose; the backend validates, and nothing is
 * saved until Confirm (with an idempotency key, so a retry saves once). Cash or UPI must always
 * be chosen: the method is never assumed. The figures come from the backend: the screen never
 * calculates them, and they are never called cash in hand or profit.
 */

interface Pending {
  request: ExpenseRequest
  preview: ExpensePreview
  key: string
}

function FinancesCard({ refreshKey }: { refreshKey: number }) {
  const { t } = useI18n()
  const [month, setMonth] = useState(false)
  const today = useApi((signal) => getFinances({}, signal), `finances-today-${refreshKey}`)
  const end = today.data?.to
  const monthly = useApi(
    // Only when "This month" is chosen; the month is the backend's business month (from `to`).
    (signal) => (month && end ? getFinances({ from: `${end.slice(0, 8)}01`, to: end }, signal) : Promise.resolve(null)),
    `finances-month-${month && end ? end : 'off'}-${refreshKey}`,
  )
  const data = month ? monthly.data : today.data
  const loading = month ? monthly.loading : today.loading
  return (
    <Card>
      <div className="mb-3 flex items-center justify-between gap-2">
        <h3 className="font-semibold">{t.financesTitle}</h3>
        <div className="flex gap-1" role="group" aria-label={t.financesTitle}>
          {([false, true] as const).map((isMonth) => (
            <button
              key={String(isMonth)}
              type="button"
              aria-pressed={month === isMonth}
              onClick={() => setMonth(isMonth)}
              className={`min-h-10 rounded-lg px-3 text-sm font-medium ${
                month === isMonth ? 'bg-orange-700 text-white' : 'bg-stone-100 dark:bg-stone-800'
              }`}
            >
              {isMonth ? t.financesMonth : t.financesToday}
            </button>
          ))}
        </div>
      </div>
      <ErrorBanner error={month ? monthly.error : today.error} />
      {loading && !data ? (
        <Loading />
      ) : data ? (
        <dl data-testid="finances">
          <Row label={t.moneyCollected}>
            <Money paise={data.total_collected_paise} />
            <span className="block text-xs font-normal text-stone-500">
              {t.methodCash} <Money paise={data.cash_collected_paise} /> · {t.methodUpi}{' '}
              <Money paise={data.upi_collected_paise} />
            </span>
          </Row>
          <Row label={t.expensesPaid}>
            <Money paise={data.total_expenses_paise} />
            <span className="block text-xs font-normal text-stone-500">
              {t.methodCash} <Money paise={data.cash_expenses_paise} /> · {t.methodUpi}{' '}
              <Money paise={data.upi_expenses_paise} />
            </span>
          </Row>
          <Row label={t.paidToSuppliers}>
            <Money paise={data.total_paid_to_suppliers_paise} />
            <span className="block text-xs font-normal text-stone-500">
              {t.methodCash} <Money paise={data.cash_paid_to_suppliers_paise} /> · {t.methodUpi}{' '}
              <Money paise={data.upi_paid_to_suppliers_paise} />
            </span>
          </Row>
          <Row label={t.netMovement} strong>
            <Money paise={data.net_total_movement_paise} />
          </Row>
          <Row label={t.customersOweYou}>
            <Money paise={data.customers_owe_paise} />
          </Row>
          <Row label={t.stillToPaySuppliers}>
            <Money paise={data.owed_to_suppliers_paise} />
          </Row>
        </dl>
      ) : null}
      <p className="mt-2 text-xs text-stone-500">{t.netMovementNote}</p>
      <p className="mt-1 text-xs text-stone-500">{t.notProfitNote}</p>
    </Card>
  )
}

export function ExpensesScreen() {
  const { t } = useI18n()
  const recent = useApi((signal) => listExpenses(signal), 'expenses')
  const [category, setCategory] = useState<ExpenseCategory | null>(null)
  const [amount, setAmount] = useState('')
  const [method, setMethod] = useState<PaymentMethod | null>(null)
  const [date, setDate] = useState('')
  const [note, setNote] = useState('')
  const [errors, setErrors] = useState<Record<string, string>>({})
  const [pending, setPending] = useState<Pending | null>(null)
  const [result, setResult] = useState<ExpenseResult | null>(null)
  const [error, setError] = useState<unknown>(null)
  const [busy, setBusy] = useState(false)
  const [saves, setSaves] = useState(0)
  const methodName = useId()

  function touched() {
    setPending(null)
    setError(null)
  }

  function reset() {
    setCategory(null)
    setAmount('')
    setMethod(null)
    setDate('')
    setNote('')
    setErrors({})
    setPending(null)
    setResult(null)
    setError(null)
  }

  async function review(event: FormEvent) {
    event.preventDefault()
    const found: Record<string, string> = {}
    const paise = parseRupeesToPaise(amount)
    if (category === null) found.category = t.chooseCategory
    if (paise === null || paise <= 0) found.amount = t.invalidAmount
    if (method === null) found.method = t.expenseMethodRequired
    setErrors(found)
    if (Object.keys(found).length > 0 || category === null || paise === null || method === null) return
    const request: ExpenseRequest = {
      category,
      amount_paise: paise,
      paid_method: method,
      spent_on: date || null,
      note: note.trim() || null,
    }
    setBusy(true)
    setError(null)
    try {
      setPending({ request, preview: await previewExpense(request), key: newIdempotencyKey() })
    } catch (err) {
      setError(err)
    } finally {
      setBusy(false)
    }
  }

  async function confirm() {
    if (!pending) return
    setBusy(true)
    setError(null)
    try {
      setResult(await recordExpense({ ...pending.request, confirmed: true, idempotency_key: pending.key }))
      recent.reload()
      setSaves((n) => n + 1)
    } catch (err) {
      setError(err)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="flex flex-col gap-4">
      <ScreenTitle>{result ? t.expenseSaved : t.expensesTitle}</ScreenTitle>

      {result ? (
        <>
          <Card>
            <dl data-testid="expense-result">
              <Row label={t.expenseCategory}>{categoryLabel(t, result.expense.category)}</Row>
              <Row label={t.amountPaid} strong>
                <Money paise={result.expense.amount_paise} />
              </Row>
              <Row label={t.expensePaidBy}>{result.expense.paid_method === 'upi' ? t.methodUpi : t.methodCash}</Row>
              <Row label={t.expenseDate}>{result.expense.spent_on}</Row>
            </dl>
          </Card>
          <Button onClick={reset}>{t.recordAnother}</Button>
        </>
      ) : (
        <Card>
          <form className="flex flex-col gap-4" onSubmit={(e) => void review(e)} noValidate>
            <fieldset>
              <legend className="mb-2 text-sm font-medium">{t.expenseCategory}</legend>
              <div className="grid grid-cols-2 gap-2">
                {EXPENSE_CATEGORIES.map((value) => (
                  <button
                    key={value}
                    type="button"
                    aria-pressed={category === value}
                    onClick={() => {
                      setCategory(value)
                      touched()
                    }}
                    className={`min-h-12 rounded-xl border px-3 font-medium ${
                      category === value
                        ? 'border-orange-700 bg-orange-50 text-orange-900 dark:bg-orange-950 dark:text-orange-100'
                        : 'border-stone-300 dark:border-stone-700'
                    }`}
                  >
                    {categoryLabel(t, value)}
                  </button>
                ))}
              </div>
              {errors.category && <p className="mt-1 text-sm text-red-600 dark:text-red-400">{errors.category}</p>}
            </fieldset>
            <Field
              label={t.expenseAmount}
              inputMode="decimal"
              value={amount}
              onChange={(e) => {
                setAmount(e.target.value)
                touched()
              }}
              error={errors.amount}
            />
            <fieldset>
              <legend className="mb-2 text-sm font-medium">{t.expensePaidBy}</legend>
              <div className="grid grid-cols-2 gap-2" role="radiogroup" aria-label={t.expensePaidBy}>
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
                      name={methodName}
                      value={value}
                      className="accent-orange-700"
                      checked={method === value}
                      onChange={() => {
                        setMethod(value)
                        touched()
                      }}
                    />
                    {value === 'upi' ? t.methodUpi : t.methodCash}
                  </label>
                ))}
              </div>
              {errors.method && <p className="mt-1 text-sm text-red-600 dark:text-red-400">{errors.method}</p>}
            </fieldset>
            <Field
              label={`${t.expenseDate} (${t.optional})`}
              type="date"
              value={date}
              onChange={(e) => {
                setDate(e.target.value)
                touched()
              }}
            />
            <Field
              label={`${t.expenseNote} (${t.optional})`}
              value={note}
              maxLength={200}
              onChange={(e) => {
                setNote(e.target.value)
                touched()
              }}
            />
            {!pending && (
              <Button type="submit" disabled={busy}>
                {t.review}
              </Button>
            )}
          </form>
        </Card>
      )}

      <ErrorBanner error={error} />

      {pending && !result && (
        <Card className="border-orange-300 dark:border-orange-800">
          <h3 className="mb-2 font-semibold">{t.confirmTitle}</h3>
          <dl data-testid="expense-preview">
            <Row label={t.expenseCategory}>{categoryLabel(t, pending.preview.category)}</Row>
            <Row label={t.amountPaid} strong>
              <Money paise={pending.preview.amount_paise} />
            </Row>
            <Row label={t.expensePaidBy}>{pending.preview.paid_method === 'upi' ? t.methodUpi : t.methodCash}</Row>
            <Row label={t.expenseDate}>{pending.preview.spent_on}</Row>
            {pending.preview.note && <Row label={t.expenseNote}>{pending.preview.note}</Row>}
          </dl>
          {pending.preview.paid_method === 'upi' && <p className="mt-2 text-sm text-stone-500">{t.upiNotVerified}</p>}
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

      <FinancesCard refreshKey={saves} />

      <Card>
        <h3 className="mb-2 font-semibold">{t.recentExpenses}</h3>
        {recent.data && recent.data.length === 0 && <p className="text-stone-500">{t.noExpenses}</p>}
        <ul className="divide-y divide-stone-200 dark:divide-stone-800">
          {(recent.data ?? []).map((e) => (
            <li key={e.id} className="flex items-center justify-between gap-3 py-2">
              <span>
                {e.spent_on} · {categoryLabel(t, e.category)}
                <span className="block text-xs text-stone-500">
                  {e.kind === 'reversal' || e.reversed_by_id
                    ? t.reversedLabel
                    : e.paid_method === 'upi'
                      ? t.methodUpi
                      : t.methodCash}
                </span>
              </span>
              <Money paise={e.amount_paise} />
            </li>
          ))}
        </ul>
      </Card>
    </div>
  )
}
