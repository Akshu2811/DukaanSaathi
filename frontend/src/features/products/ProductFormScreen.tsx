import { useState, type FormEvent } from 'react'
import { createProduct, getProduct, updateProduct } from '../../api/client.ts'
import { PRODUCT_UNITS, type Product, type ProductInput, type ProductUnit } from '../../api/types.ts'
import { Button, Card, ErrorBanner, Field, Loading, PageHeader } from '../../components/ui.tsx'
import { useApi } from '../../hooks/useApi.ts'
import { useI18n } from '../../i18n/useI18n.ts'
import { parseRupeesToPaise } from '../../lib/money.ts'
import { formatQuantity } from '../../lib/quantity.ts'
import { href, navigate } from '../../router.ts'
import { paiseToInput, parseCountToMilli } from './productText.ts'

/** Add a product, or change one. Opening stock is a separate, confirmed step on the product's page. */
export function ProductFormScreen({ productId }: { productId?: number }) {
  const { t } = useI18n()
  const existing = useApi(
    (signal) => (productId ? getProduct(productId, signal) : Promise.resolve(null)),
    `product-form:${productId ?? 'new'}`,
  )
  if (productId && existing.error) return <ErrorBanner error={existing.error} />
  if (productId && !existing.data) return <Loading />
  return <ProductForm key={productId ?? 'new'} product={existing.data ?? null} title={productId ? t.products.editTitle : t.products.newTitle} />
}

function ProductForm({ product, title }: { product: Product | null; title: string }) {
  const { t } = useI18n()
  const [name, setName] = useState(product?.name ?? '')
  // No unit is pre-selected for a new product: the shopkeeper says how it is sold.
  const [unit, setUnit] = useState<ProductUnit | ''>((product?.unit as ProductUnit | undefined) ?? '')
  const [price, setPrice] = useState(paiseToInput(product?.selling_price_paise ?? null))
  const [cost, setCost] = useState(paiseToInput(product?.cost_price_paise ?? null))
  const [track, setTrack] = useState(product?.track_stock ?? true)
  const [low, setLow] = useState(
    product?.low_stock_threshold_milli != null ? formatQuantity(product.low_stock_threshold_milli) : '',
  )
  const [errors, setErrors] = useState<Record<string, string>>({})
  const [error, setError] = useState<unknown>(null)
  const [busy, setBusy] = useState(false)

  async function save(event: FormEvent) {
    event.preventDefault()
    const found: Record<string, string> = {}
    const pricePaise = price.trim() === '' ? null : parseRupeesToPaise(price)
    const costPaise = cost.trim() === '' ? null : parseRupeesToPaise(cost)
    const lowMilli = !track || low.trim() === '' ? null : parseCountToMilli(low)
    if (name.trim() === '') found.name = t.products.nameRequired
    if (unit === '') found.unit = t.products.unitRequired
    if (price.trim() !== '' && pricePaise === null) found.price = t.invalidAmount
    if (cost.trim() !== '' && costPaise === null) found.cost = t.invalidAmount
    if (track && low.trim() !== '' && lowMilli === null) found.low = t.invalidQuantity
    setErrors(found)
    if (Object.keys(found).length > 0 || unit === '') return

    const body: ProductInput = {
      name: name.trim(),
      unit,
      selling_price_paise: pricePaise,
      cost_price_paise: costPaise,
      track_stock: track,
      low_stock_threshold_milli: lowMilli,
    }
    setBusy(true)
    setError(null)
    try {
      const saved = product ? await updateProduct(product.id, body) : await createProduct(body)
      navigate(`/products/${saved.id}`)
    } catch (err) {
      setError(err)
      setBusy(false)
    }
  }

  return (
    <div className="flex max-w-3xl flex-col gap-4">
      <PageHeader title={title} />
      <Card>
        <form className="flex flex-col gap-4" onSubmit={(e) => void save(e)} noValidate>
          <Field label={t.products.name} value={name} error={errors.name} maxLength={200} onChange={(e) => setName(e.target.value)} />
          <label className="flex flex-col gap-1.5 text-sm font-semibold">
            {t.products.unit}
            <select
              className={`min-h-12 rounded-xl border bg-surface px-3 text-base font-normal ${errors.unit ? 'border-danger' : 'border-line-strong'}`}
              value={unit}
              aria-invalid={errors.unit ? true : undefined}
              onChange={(e) => setUnit(e.target.value as ProductUnit | '')}
            >
              <option value="">{t.products.chooseUnit}</option>
              {PRODUCT_UNITS.map((u) => (
                <option key={u} value={u}>
                  {t.products.units[u] ?? u}
                </option>
              ))}
            </select>
            {errors.unit ? <span className="font-normal text-danger">{errors.unit}</span> : null}
          </label>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field
              label={`${t.products.sellingPrice} · ${t.optional}`}
              inputMode="decimal"
              value={price}
              error={errors.price}
              onChange={(e) => setPrice(e.target.value)}
            />
            <Field
              label={`${t.products.costPrice} · ${t.optional}`}
              inputMode="decimal"
              value={cost}
              error={errors.cost}
              onChange={(e) => setCost(e.target.value)}
            />
          </div>
          <label className="flex items-start gap-3 rounded-xl border border-line p-3">
            <input
              type="checkbox"
              className="mt-0.5 size-5 accent-[var(--color-brand)]"
              checked={track}
              onChange={(e) => setTrack(e.target.checked)}
            />
            <span>
              <span className="block font-semibold">{t.products.trackStock}</span>
              <span className="block text-sm text-muted">{t.products.trackStockHint}</span>
            </span>
          </label>
          {track ? (
            <Field
              label={`${t.products.lowLevel} · ${t.optional}`}
              inputMode="decimal"
              value={low}
              hint={t.products.lowLevelHint}
              error={errors.low}
              onChange={(e) => setLow(e.target.value)}
            />
          ) : null}
          <ErrorBanner error={error} />
          <div className="flex flex-wrap gap-3">
            <Button type="submit" disabled={busy}>
              {t.save}
            </Button>
            <a
              href={href(product ? `/products/${product.id}` : '/products')}
              className="inline-flex min-h-12 items-center rounded-xl border border-line-strong px-4 font-semibold"
            >
              {t.cancel}
            </a>
          </div>
        </form>
      </Card>
    </div>
  )
}
