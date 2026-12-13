import { ArrowLeft, Pencil } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import {
  addProductAlias,
  deleteProductAlias,
  getProduct,
  getProductMovements,
  getSmartStockProduct,
  previewAdjustment,
  previewMovementReversal,
  recordAdjustment,
  recordMovementReversal,
  updateProduct,
} from '../../api/client.ts'
import type { AdjustmentRequest, Product, ProductAlias, StockMovement, StockPreview } from '../../api/types.ts'
import { Badge, Button, Card, ErrorBanner, Field, Loading, Money, PageHeader, Row, SectionLabel } from '../../components/ui.tsx'
import { useApi } from '../../hooks/useApi.ts'
import { useI18n } from '../../i18n/useI18n.ts'
import { formatDateTime, newIdempotencyKey } from '../../lib/format.ts'
import { formatQuantity, parseQuantityToMilli } from '../../lib/quantity.ts'
import { href } from '../../router.ts'
import { STATUS_TONE, parseCountToMilli, quantityText } from './productText.ts'

/**
 * One product: its stock as the backend computed it, the stock outlook (SmartStock's own words),
 * opening stock or a correction (preview, then an explicit confirm), the stock history with undo
 * for opening and correction entries, and the other names the assistant understands.
 * Nothing here computes stock; every figure is the server's.
 */
export function ProductDetailScreen({ productId }: { productId: number }) {
  const { t } = useI18n()
  const product = useApi((signal) => getProduct(productId, signal), `product:${productId}`)
  const history = useApi((signal) => getProductMovements(productId, signal), `movements:${productId}`)
  const outlook = useApi((signal) => getSmartStockProduct(productId, signal), `smartstock:${productId}`)
  const [error, setError] = useState<unknown>(null)
  const [busy, setBusy] = useState(false)
  const [askRemove, setAskRemove] = useState(false)

  function reloadAll() {
    product.reload()
    history.reload()
    outlook.reload()
  }

  async function setActive(isActive: boolean) {
    setBusy(true)
    setError(null)
    try {
      await updateProduct(productId, { is_active: isActive })
      setAskRemove(false)
      reloadAll()
    } catch (err) {
      setError(err)
    } finally {
      setBusy(false)
    }
  }

  const p = product.data
  if (product.error && !p) return <ErrorBanner error={product.error} />
  if (!p) return <Loading />
  const unit = t.products.units[p.unit] ?? p.unit
  const movements = history.data?.movements ?? []

  return (
    <div className="flex max-w-3xl flex-col gap-4">
      <a href={href('/products')} className="inline-flex min-h-11 items-center gap-1.5 self-start text-sm font-semibold text-brand-fg">
        <ArrowLeft aria-hidden className="size-4" />
        {t.products.backToList}
      </a>
      <PageHeader title={p.name} subtitle={p.code}>
        {p.is_active ? (
          <a
            href={href(`/products/${p.id}/edit`)}
            className="inline-flex min-h-12 items-center gap-2 rounded-xl border border-line-strong bg-surface px-4 font-semibold"
          >
            <Pencil aria-hidden className="size-4" />
            {t.products.edit}
          </a>
        ) : null}
      </PageHeader>

      <Card>
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div>
            <p className="text-sm font-medium text-muted">{t.products.inStock}</p>
            {p.stock_milli !== null ? (
              <p className="text-5xl leading-none font-bold tracking-tight tabular-nums" data-testid="product-stock">
                {formatQuantity(p.stock_milli)} <span className="text-xl font-semibold text-muted">{unit}</span>
              </p>
            ) : (
              <p className="mt-1 text-muted">{t.products.notCounted}</p>
            )}
          </div>
          {p.is_active ? (
            <Badge tone={STATUS_TONE[p.stock_status] ?? 'neutral'}>{t.products.status[p.stock_status] ?? p.stock_status}</Badge>
          ) : (
            <Badge>{t.products.inactive}</Badge>
          )}
        </div>
        <dl className="mt-4 divide-y divide-line border-t border-line">
          <Row label={t.products.price}>
            {p.selling_price_paise !== null ? <Money paise={p.selling_price_paise} /> : t.products.notSet}
          </Row>
          <Row label={t.products.cost}>
            {p.cost_price_paise !== null ? <Money paise={p.cost_price_paise} /> : t.products.notSet}
          </Row>
          {p.track_stock ? (
            <Row label={t.products.lowAt}>
              {p.low_stock_threshold_milli !== null ? quantityText(t, p.low_stock_threshold_milli, p.unit) : t.products.notSet}
            </Row>
          ) : null}
        </dl>
      </Card>

      {/* SmartStock's own explanation, shown as it came: an estimate is always labelled as one. */}
      {outlook.data ? (
        <Card tone="secondary">
          <div className="flex items-center gap-2">
            <SectionLabel>{t.products.outlook}</SectionLabel>
            <Badge tone="brand">{t.products.estimate}</Badge>
          </div>
          <p className="mt-2 text-sm">{outlook.data.stockout.explanation}</p>
          <p className="mt-1 text-sm">{outlook.data.reorder.explanation}</p>
        </Card>
      ) : null}

      {p.is_active && p.track_stock && history.data ? (
        <StockForm key={movements.length === 0 ? 'opening' : 'correct'} product={p} opening={movements.length === 0} onSaved={reloadAll} />
      ) : null}

      {p.track_stock ? (
        <Card flush>
          <h3 className="px-4 pt-4 font-semibold tracking-tight sm:px-5">{t.products.history}</h3>
          <ErrorBanner error={history.error} />
          {history.loading && !history.data ? (
            <Loading />
          ) : movements.length === 0 ? (
            <p className="px-4 py-5 text-muted sm:px-5">{t.products.noHistory}</p>
          ) : (
            <ul className="divide-y divide-line" data-testid="movement-list">
              {movements.map((m) => (
                <MovementRow key={m.id} movement={m} product={p} onChanged={reloadAll} />
              ))}
            </ul>
          )}
        </Card>
      ) : null}

      {p.is_active ? <AliasSection product={p} onChanged={product.reload} /> : null}

      <ErrorBanner error={error} />
      {p.is_active ? (
        askRemove ? (
          <Card tone="secondary">
            <p>{t.products.removeAsk}</p>
            <div className="mt-3 flex flex-wrap gap-3">
              <Button variant="danger" disabled={busy} onClick={() => void setActive(false)}>
                {t.products.yesRemove}
              </Button>
              <Button variant="secondary" disabled={busy} onClick={() => setAskRemove(false)}>
                {t.cancel}
              </Button>
            </div>
          </Card>
        ) : (
          <Button variant="ghost" className="self-start text-danger" onClick={() => setAskRemove(true)}>
            {t.products.remove}
          </Button>
        )
      ) : (
        <Button variant="secondary" className="self-start" disabled={busy} onClick={() => void setActive(true)}>
          {t.products.restore}
        </Button>
      )}
    </div>
  )
}

/** The preview the backend returned for a stock change: before, the change, and after. */
function StockPreviewRows({ preview, unit }: { preview: StockPreview; unit: string }) {
  const { t } = useI18n()
  const sign = preview.delta_milli > 0 ? '+' : ''
  return (
    <dl data-testid="stock-preview">
      <Row label={t.products.stockBefore}>{quantityText(t, preview.stock_before_milli, unit)}</Row>
      <Row label={t.products.change}>
        {sign}
        {quantityText(t, preview.delta_milli, unit)}
      </Row>
      {preview.reason ? <Row label={t.products.reason}>{preview.reason}</Row> : null}
      <Row label={t.products.stockAfter} tone="result">
        {quantityText(t, preview.stock_after_milli, unit)}
      </Row>
    </dl>
  )
}

/** Opening stock (once, when the product has no stock entries) or a correction by counting. */
function StockForm({ product, opening, onSaved }: { product: Product; opening: boolean; onSaved: () => void }) {
  const { t } = useI18n()
  const [quantity, setQuantity] = useState('')
  const [reason, setReason] = useState('')
  const [errors, setErrors] = useState<Record<string, string>>({})
  const [pending, setPending] = useState<{ request: AdjustmentRequest; preview: StockPreview; key: string } | null>(null)
  const [error, setError] = useState<unknown>(null)
  const [busy, setBusy] = useState(false)
  const [saved, setSaved] = useState(false)

  function touched() {
    setPending(null)
    setError(null)
    setSaved(false)
  }

  async function review(event: FormEvent) {
    event.preventDefault()
    const found: Record<string, string> = {}
    const milli = opening ? parseQuantityToMilli(quantity) : parseCountToMilli(quantity)
    if (milli === null) found.quantity = t.invalidQuantity
    if (!opening && reason.trim() === '') found.reason = t.products.reasonRequired
    setErrors(found)
    if (milli === null || Object.keys(found).length > 0) return
    const request: AdjustmentRequest = opening
      ? { product_id: product.id, kind: 'opening', quantity_milli: milli }
      : { product_id: product.id, kind: 'adjustment', counted_milli: milli, reason: reason.trim() }
    setBusy(true)
    setError(null)
    try {
      setPending({ request, preview: await previewAdjustment(request), key: newIdempotencyKey() })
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
      await recordAdjustment({ ...pending.request, confirmed: true, idempotency_key: pending.key })
      setPending(null)
      setQuantity('')
      setReason('')
      setSaved(true)
      onSaved()
    } catch (err) {
      setError(err)
    } finally {
      setBusy(false)
    }
  }

  const title = opening ? t.products.openingTitle : t.products.correctTitle
  return (
    <Card>
      <h3 className="font-semibold tracking-tight">{title}</h3>
      <p className="mt-0.5 text-sm text-muted">{opening ? t.products.openingHint : t.products.correctHint}</p>
      {pending ? (
        <div className="mt-3 flex flex-col gap-3">
          <StockPreviewRows preview={pending.preview} unit={product.unit} />
          <ErrorBanner error={error} />
          <div className="flex flex-wrap gap-3">
            <Button disabled={busy} onClick={() => void confirm()}>
              {t.confirm}
            </Button>
            <Button variant="secondary" disabled={busy} onClick={touched}>
              {t.cancel}
            </Button>
          </div>
        </div>
      ) : (
        <form className="mt-3 flex flex-col gap-3" onSubmit={(e) => void review(e)} noValidate>
          <Field
            label={`${opening ? t.products.openingQty : t.products.countedQty} (${t.products.units[product.unit] ?? product.unit})`}
            inputMode="decimal"
            value={quantity}
            error={errors.quantity}
            onChange={(e) => {
              setQuantity(e.target.value)
              touched()
            }}
          />
          {opening ? null : (
            <Field
              label={t.products.reason}
              value={reason}
              maxLength={200}
              error={errors.reason}
              onChange={(e) => {
                setReason(e.target.value)
                touched()
              }}
            />
          )}
          <ErrorBanner error={error} />
          {saved ? (
            <p role="status" className="text-sm font-semibold text-success">
              {t.products.stockSaved}
            </p>
          ) : null}
          <Button type="submit" className="self-start" disabled={busy}>
            {t.review}
          </Button>
        </form>
      )}
    </Card>
  )
}

/** One stock entry. Opening and correction entries can be undone; sales and purchases are undone where they were recorded. */
function MovementRow({ movement: m, product, onChanged }: { movement: StockMovement; product: Product; onChanged: () => void }) {
  const { t, locale } = useI18n()
  const [open, setOpen] = useState(false)
  const [reason, setReason] = useState('')
  const [reasonError, setReasonError] = useState('')
  const [pending, setPending] = useState<{ preview: StockPreview; key: string } | null>(null)
  const [error, setError] = useState<unknown>(null)
  const [busy, setBusy] = useState(false)
  const canUndo = product.is_active && (m.kind === 'opening' || m.kind === 'adjustment') && m.reversed_by_id === null

  async function review(event: FormEvent) {
    event.preventDefault()
    if (reason.trim() === '') {
      setReasonError(t.products.reasonRequired)
      return
    }
    setReasonError('')
    setBusy(true)
    setError(null)
    try {
      setPending({ preview: await previewMovementReversal(m.id, reason.trim()), key: newIdempotencyKey() })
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
      await recordMovementReversal(m.id, { reason: reason.trim(), confirmed: true, idempotency_key: pending.key })
      onChanged()
    } catch (err) {
      setError(err)
      setBusy(false)
    }
  }

  return (
    <li className="px-4 py-3 sm:px-5" data-testid={`movement-${m.id}`}>
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <Badge tone={m.kind === 'reversal' ? 'neutral' : 'brand'}>{t.products.kinds[m.kind] ?? m.kind}</Badge>
            {m.reversed_by_id !== null ? <Badge tone="danger">{t.products.undone}</Badge> : null}
          </div>
          <p className="mt-1 text-sm text-muted">{formatDateTime(m.created_at, locale)}</p>
          {m.reason ? <p className="text-sm">{m.reason}</p> : null}
        </div>
        <div className="shrink-0 text-right">
          <p className="font-bold tabular-nums">
            {m.quantity_delta_milli > 0 ? '+' : ''}
            {quantityText(t, m.quantity_delta_milli, product.unit)}
          </p>
          {m.stock_after_milli !== null ? (
            <p className="text-xs text-muted">
              {t.products.stockAfter}: {quantityText(t, m.stock_after_milli, product.unit)}
            </p>
          ) : null}
        </div>
      </div>
      {canUndo && !open ? (
        <Button variant="ghost" className="mt-1 -ml-3 min-h-11 text-sm" onClick={() => setOpen(true)}>
          {t.products.undo}
        </Button>
      ) : null}
      {open ? (
        pending ? (
          <div className="mt-2 flex flex-col gap-3 rounded-xl border border-line p-3">
            <StockPreviewRows preview={pending.preview} unit={product.unit} />
            <ErrorBanner error={error} />
            <div className="flex flex-wrap gap-3">
              <Button variant="danger" disabled={busy} onClick={() => void confirm()}>
                {t.confirm}
              </Button>
              <Button variant="secondary" disabled={busy} onClick={() => setPending(null)}>
                {t.cancel}
              </Button>
            </div>
          </div>
        ) : (
          <form className="mt-2 flex flex-col gap-3 rounded-xl border border-line p-3" onSubmit={(e) => void review(e)} noValidate>
            <Field label={t.products.undoReason} value={reason} maxLength={200} error={reasonError} onChange={(e) => setReason(e.target.value)} />
            <ErrorBanner error={error} />
            <div className="flex flex-wrap gap-3">
              <Button type="submit" disabled={busy}>
                {t.review}
              </Button>
              <Button variant="secondary" onClick={() => setOpen(false)}>
                {t.cancel}
              </Button>
            </div>
          </form>
        )
      ) : null}
    </li>
  )
}

/** Other names for the product. Saved and removed only after an explicit yes. */
function AliasSection({ product, onChanged }: { product: Product; onChanged: () => void }) {
  const { t } = useI18n()
  const [alias, setAlias] = useState('')
  const [asking, setAsking] = useState(false)
  const [removing, setRemoving] = useState<ProductAlias | null>(null)
  const [error, setError] = useState<unknown>(null)
  const [busy, setBusy] = useState(false)

  async function run(action: () => Promise<unknown>) {
    setBusy(true)
    setError(null)
    try {
      await action()
      setAlias('')
      setAsking(false)
      setRemoving(null)
      onChanged()
    } catch (err) {
      setError(err)
      setAsking(false)
    } finally {
      setBusy(false)
    }
  }

  return (
    <Card tone="secondary">
      <h3 className="font-semibold tracking-tight">{t.products.namesTitle}</h3>
      <p className="mt-0.5 text-sm text-muted">{t.products.namesHint}</p>
      {product.aliases.length > 0 ? (
        <ul className="mt-3 flex flex-col gap-2" data-testid="alias-list">
          {product.aliases.map((a) => (
            <li key={a.id} className="flex items-center justify-between gap-3 rounded-xl border border-line bg-surface px-3 py-1.5">
              <span className="min-w-0 truncate font-medium">{a.alias}</span>
              <Button variant="ghost" className="min-h-11 text-sm text-danger" onClick={() => setRemoving(a)}>
                {t.products.removeName}
              </Button>
            </li>
          ))}
        </ul>
      ) : null}
      {removing ? (
        <div className="mt-3 rounded-xl border border-line bg-surface p-3">
          <p>{t.products.nameRemoveAsk(removing.alias)}</p>
          <div className="mt-2 flex flex-wrap gap-3">
            <Button variant="danger" disabled={busy} onClick={() => void run(() => deleteProductAlias(product.id, removing.id))}>
              {t.products.yesRemove}
            </Button>
            <Button variant="secondary" disabled={busy} onClick={() => setRemoving(null)}>
              {t.cancel}
            </Button>
          </div>
        </div>
      ) : asking ? (
        <div className="mt-3 rounded-xl border border-line bg-surface p-3">
          <p>{t.products.nameConfirm(alias.trim(), product.name)}</p>
          <div className="mt-2 flex flex-wrap gap-3">
            <Button disabled={busy} onClick={() => void run(() => addProductAlias(product.id, alias.trim()))}>
              {t.products.yesSave}
            </Button>
            <Button variant="secondary" disabled={busy} onClick={() => setAsking(false)}>
              {t.cancel}
            </Button>
          </div>
        </div>
      ) : (
        <form
          className="mt-3 flex flex-col gap-3"
          onSubmit={(e) => {
            e.preventDefault()
            if (alias.trim() !== '') {
              setError(null)
              setAsking(true)
            }
          }}
        >
          <Field label={t.products.nameLabel} value={alias} maxLength={200} onChange={(e) => setAlias(e.target.value)} />
          <Button type="submit" variant="secondary" className="self-start" disabled={alias.trim() === ''}>
            {t.products.nameAdd}
          </Button>
        </form>
      )}
      <div className="mt-3">
        <ErrorBanner error={error} />
      </div>
    </Card>
  )
}
