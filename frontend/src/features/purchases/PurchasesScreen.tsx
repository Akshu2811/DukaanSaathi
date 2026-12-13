import { useId, useState, type FormEvent } from 'react'
import { listProducts, listPurchases, previewPurchase, recordPurchase } from '../../api/client.ts'
import type {
  PaymentMethod,
  PurchaseLineRequest,
  PurchasePaymentStatus,
  PurchasePreview,
  PurchaseRequest,
  PurchaseResult,
} from '../../api/types.ts'
import { Button, Card, ErrorBanner, Field, Loading, Money, Row, ScreenTitle } from '../../components/ui.tsx'
import { useApi } from '../../hooks/useApi.ts'
import { useI18n } from '../../i18n/useI18n.ts'
import { newIdempotencyKey } from '../../lib/format.ts'
import { parseRupeesToPaise } from '../../lib/money.ts'
import { formatQuantity, parseQuantityToMilli } from '../../lib/quantity.ts'
import { href } from '../../router.ts'

/**
 * Round 3 Module 2: record stock bought from a supplier. The screen only collects what the
 * shopkeeper typed; the backend computes the total, payment status, outstanding amount and
 * stock, and nothing is saved until Confirm (with an idempotency key, so a retry saves once).
 * The payment method is never assumed: it must be chosen whenever something was paid.
 */

interface LineDraft {
  productId: string
  quantity: string
  amount: string
}

interface Pending {
  request: PurchaseRequest
  preview: PurchasePreview
  key: string
}

const emptyLine = (): LineDraft => ({ productId: '', quantity: '', amount: '' })

export function PurchasesScreen() {
  const { t } = useI18n()
  const products = useApi((signal) => listProducts(signal), 'products')
  const recent = useApi((signal) => listPurchases(signal), 'purchases')
  const [lines, setLines] = useState<LineDraft[]>([emptyLine()])
  const [supplier, setSupplier] = useState('')
  const [paid, setPaid] = useState('')
  const [method, setMethod] = useState<PaymentMethod | null>(null)
  const [date, setDate] = useState('')
  const [errors, setErrors] = useState<Record<string, string>>({})
  const [pending, setPending] = useState<Pending | null>(null)
  const [result, setResult] = useState<PurchaseResult | null>(null)
  const [error, setError] = useState<unknown>(null)
  const [busy, setBusy] = useState(false)
  const methodName = useId()

  const active = (products.data ?? []).filter((p) => p.is_active)
  const statusLabel = (status: string) =>
    ({ paid: t.purchaseStatus_paid, partial: t.purchaseStatus_partial, unpaid: t.purchaseStatus_unpaid })[
      status as PurchasePaymentStatus
    ] ?? status

  function touched() {
    setPending(null)
    setError(null)
  }

  function setLine(index: number, change: Partial<LineDraft>) {
    setLines((current) => current.map((line, i) => (i === index ? { ...line, ...change } : line)))
    touched()
  }

  function reset() {
    setLines([emptyLine()])
    setSupplier('')
    setPaid('')
    setMethod(null)
    setDate('')
    setErrors({})
    setPending(null)
    setResult(null)
    setError(null)
  }

  async function review(event: FormEvent) {
    event.preventDefault()
    const found: Record<string, string> = {}
    const requestLines: PurchaseLineRequest[] = []
    lines.forEach((line, i) => {
      const quantity = parseQuantityToMilli(line.quantity)
      const amount = parseRupeesToPaise(line.amount)
      if (!line.productId) found[`product${i}`] = t.selectProduct
      if (quantity === null) found[`quantity${i}`] = t.invalidQuantity
      if (amount === null || amount <= 0) found[`amount${i}`] = t.invalidAmount
      if (line.productId && quantity !== null && amount !== null && amount > 0) {
        requestLines.push({ product_id: Number(line.productId), quantity_milli: quantity, line_total_paise: amount })
      }
    })
    const paidPaise = parseRupeesToPaise(paid.trim() === '' ? '0' : paid)
    if (paidPaise === null) found.paid = t.invalidAmount
    else if (paidPaise > 0 && method === null) found.method = t.paidMethodRequired
    setErrors(found)
    if (Object.keys(found).length > 0 || paidPaise === null) return

    const request: PurchaseRequest = {
      lines: requestLines,
      paid_paise: paidPaise,
      paid_method: paidPaise > 0 ? method : null,
      supplier_name: supplier.trim() || null,
      purchased_on: date || null,
      note: null,
    }
    setBusy(true)
    setError(null)
    try {
      setPending({ request, preview: await previewPurchase(request), key: newIdempotencyKey() })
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
      setResult(await recordPurchase({ ...pending.request, confirmed: true, idempotency_key: pending.key }))
      recent.reload()
    } catch (err) {
      setError(err)
    } finally {
      setBusy(false)
    }
  }

  if (result) {
    const p = result.purchase
    return (
      <div className="flex max-w-3xl flex-col gap-4">
        <ScreenTitle>{t.purchaseSaved}</ScreenTitle>
        <Card>
          <dl data-testid="purchase-result">
            {p.supplier_name && <Row label={t.supplier}>{p.supplier_name}</Row>}
            <Row label={t.purchaseTotal} strong>
              <Money paise={p.total_paise} />
            </Row>
            <Row label={t.paymentStatus}>{statusLabel(p.payment_status)}</Row>
            <Row label={t.outstanding}>
              <Money paise={p.outstanding_paise} />
            </Row>
          </dl>
        </Card>
        <Button onClick={reset}>{t.recordAnother}</Button>
      </div>
    )
  }

  return (
    <div className="flex max-w-3xl flex-col gap-4">
      <ScreenTitle>{t.purchasesTitle}</ScreenTitle>

      {products.loading && !products.data ? (
        <Loading />
      ) : active.length === 0 ? (
        <Card>
          <p>{t.noProducts}</p>
          <a
            href={href('/products/new')}
            className="mt-3 inline-flex min-h-12 items-center rounded-xl bg-brand px-4 font-semibold text-on-solid hover:bg-brand-hover"
          >
            {t.products.add}
          </a>
        </Card>
      ) : (
        <Card>
          <form className="flex flex-col gap-4" onSubmit={(e) => void review(e)} noValidate>
            {lines.map((line, i) => (
              <fieldset key={i} className="flex flex-col gap-3 rounded-xl border border-line p-3">
                <legend className="px-1 text-sm font-medium">
                  {t.purchaseItem} {i + 1}
                </legend>
                <label className="flex flex-col gap-1 text-sm font-medium">
                  {t.product}
                  <select
                    className="min-h-12 rounded-xl border border-line-strong bg-surface px-3 text-base"
                    value={line.productId}
                    onChange={(e) => setLine(i, { productId: e.target.value })}
                    aria-invalid={errors[`product${i}`] ? true : undefined}
                  >
                    <option value="">{t.selectProduct}</option>
                    {active.map((p) => (
                      <option key={p.id} value={p.id}>
                        {p.name} ({p.unit})
                      </option>
                    ))}
                  </select>
                  {errors[`product${i}`] && <span className="text-danger">{errors[`product${i}`]}</span>}
                </label>
                <Field
                  label={t.quantity}
                  inputMode="decimal"
                  value={line.quantity}
                  onChange={(e) => setLine(i, { quantity: e.target.value })}
                  error={errors[`quantity${i}`]}
                />
                <Field
                  label={t.lineTotal}
                  inputMode="decimal"
                  value={line.amount}
                  onChange={(e) => setLine(i, { amount: e.target.value })}
                  error={errors[`amount${i}`]}
                />
                {lines.length > 1 && (
                  <Button
                    variant="secondary"
                    onClick={() => {
                      setLines((current) => current.filter((_, j) => j !== i))
                      touched()
                    }}
                  >
                    {t.removeItem}
                  </Button>
                )}
              </fieldset>
            ))}
            <Button
              variant="secondary"
              onClick={() => {
                setLines((current) => [...current, emptyLine()])
                touched()
              }}
            >
              {t.addItem}
            </Button>
            <Field
              label={`${t.supplier} (${t.optional})`}
              value={supplier}
              maxLength={80}
              onChange={(e) => {
                setSupplier(e.target.value)
                touched()
              }}
            />
            <Field
              label={t.amountPaidNow}
              inputMode="decimal"
              value={paid}
              onChange={(e) => {
                setPaid(e.target.value)
                touched()
              }}
              error={errors.paid}
            />
            <fieldset>
              <legend className="mb-2 text-sm font-medium">{t.purchasePaidBy}</legend>
              <div className="grid grid-cols-2 gap-2" role="radiogroup" aria-label={t.purchasePaidBy}>
                {(['cash', 'upi'] as const).map((value) => (
                  <label
                    key={value}
                    className={`flex min-h-12 cursor-pointer items-center justify-center gap-2 rounded-xl border px-4 font-semibold ${
                      method === value
                        ? 'border-brand bg-brand-soft text-ink'
                        : 'border-line'
                    }`}
                  >
                    <input
                      type="radio"
                      name={methodName}
                      value={value}
                      className="accent-brand"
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
              {errors.method && <p className="mt-1 text-sm text-danger">{errors.method}</p>}
            </fieldset>
            <Field
              label={`${t.purchaseDate} (${t.optional})`}
              type="date"
              value={date}
              onChange={(e) => {
                setDate(e.target.value)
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

      {pending && (
        <Card className="border-brand/30">
          <h3 className="mb-2 font-semibold">{t.confirmTitle}</h3>
          <dl data-testid="purchase-preview">
            {pending.preview.lines.map((line) => (
              <Row key={line.product.id} label={`${line.product.name} ${formatQuantity(line.quantity_milli)} ${line.product.unit}`}>
                <Money paise={line.line_total_paise} />
                {line.stock_after_milli !== null && (
                  <span className="block text-xs font-normal text-muted">
                    {t.stockAfter}: {formatQuantity(line.stock_after_milli)} {line.product.unit}
                  </span>
                )}
              </Row>
            ))}
            {pending.preview.supplier_name && <Row label={t.supplier}>{pending.preview.supplier_name}</Row>}
            <Row label={t.purchaseDate}>{pending.preview.purchased_on}</Row>
            <Row label={t.purchaseTotal} strong>
              <Money paise={pending.preview.total_paise} />
            </Row>
            <Row label={t.amountPaid}>
              <Money paise={pending.preview.paid_paise} />
              {pending.preview.paid_method && (
                <span className="block text-xs font-normal text-muted">
                  {pending.preview.paid_method === 'upi' ? t.methodUpi : t.methodCash}
                </span>
              )}
            </Row>
            <Row label={t.paymentStatus}>{statusLabel(pending.preview.payment_status)}</Row>
            <Row label={t.outstanding} tone="result">
              <Money paise={pending.preview.outstanding_paise} />
            </Row>
          </dl>
          {pending.preview.outstanding_paise > 0 && (
            <p className="mt-2 text-sm text-muted">{t.supplierOutstandingNote}</p>
          )}
          {pending.preview.paid_method === 'upi' && <p className="mt-2 text-sm text-muted">{t.upiNotVerified}</p>}
          <p className="mt-2 text-sm text-muted">{t.notSavedYet}</p>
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

      <Card tone="secondary">
        <h3 className="mb-2 font-semibold">{t.recentPurchases}</h3>
        {recent.data && recent.data.length === 0 && <p className="text-muted">{t.noPurchases}</p>}
        <ul className="divide-y divide-line">
          {(recent.data ?? []).map((p) => (
            <li key={p.id} className="flex items-center justify-between gap-3 py-2">
              <span>
                {p.purchased_on} · {p.supplier_name ?? '—'}
                <span className="block text-xs text-muted">
                  {p.kind === 'reversal' || p.reversed_by_id ? t.reversedLabel : statusLabel(p.payment_status)}
                </span>
              </span>
              <Money paise={p.total_paise} />
            </li>
          ))}
        </ul>
      </Card>
    </div>
  )
}
