import { useState } from 'react'
import { previewReversal, recordReversal } from '../../api/client.ts'
import type { ReversalPreview, Transaction } from '../../api/types.ts'
import { Button, ErrorBanner, Field, Money, Row } from '../../components/ui.tsx'
import { useI18n } from '../../i18n/useI18n.ts'
import { formatDateTime, newIdempotencyKey } from '../../lib/format.ts'
import { href } from '../../router.ts'

interface Props {
  tx: Transaction
  balanceAfter?: number
  showCustomer?: boolean
  onChanged: () => void
}

const BADGE = {
  sale: 'bg-brand-soft text-brand-fg',
  repayment: 'bg-success-soft text-success',
  reversal: 'bg-sunken text-muted',
}

export function TransactionRow({ tx, balanceAfter, showCustomer = false, onChanged }: Props) {
  const { t, locale } = useI18n()
  const [reversing, setReversing] = useState(false)
  const kindLabel = { sale: t.kindSale, repayment: t.kindRepayment, reversal: t.kindReversal }[tx.kind]
  const isReversed = tx.reversed_by_id !== null

  return (
    <li className="py-3" data-testid={`tx-${tx.id}`}>
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <span className={`rounded-md px-2 py-0.5 text-xs font-semibold ${BADGE[tx.kind]}`}>{kindLabel}</span>
            <span className="text-xs text-muted">#{tx.id}</span>
            {isReversed && (
              <span className="rounded-md bg-danger-soft px-2 py-0.5 text-xs font-semibold text-danger">
                {t.reversed}
              </span>
            )}
          </div>
          {showCustomer && (
            <p className="mt-1 font-medium">
              {tx.customer ? (
                <a className="underline-offset-2 hover:underline" href={href(`/customers/${tx.customer.id}`)}>
                  {tx.customer.full_name}
                </a>
              ) : (
                t.walkInSale
              )}
            </p>
          )}
          <p className="text-sm text-muted">{formatDateTime(tx.occurred_at, locale)}</p>
          {tx.kind === 'sale' && (
            <p className="text-sm text-muted" data-testid={`tx-${tx.id}-split`}>
              {t.cash} <Money paise={tx.cash_paise} />
              {tx.upi_paise !== 0 && (
                <>
                  {' · '}
                  {t.upi} <Money paise={tx.upi_paise} />
                </>
              )}
              {' · '}
              {t.credit} <Money paise={tx.credit_paise} />
            </p>
          )}
          {tx.repayment_method && (
            <p className="text-sm text-muted" data-testid={`tx-${tx.id}-method`}>
              {tx.repayment_method === 'upi' ? t.methodUpi : t.methodCash}
            </p>
          )}
          {tx.kind === 'reversal' && tx.reverses_id !== null && (
            <p className="text-sm text-muted">
              {t.reversalOf(tx.reverses_id)}
              {tx.reason ? ` · ${tx.reason}` : ''}
            </p>
          )}
          {tx.note && <p className="text-sm text-muted">{tx.note}</p>}
        </div>
        <div className="shrink-0 text-right">
          <Money
            className={`font-semibold ${isReversed ? 'text-muted line-through' : ''}`}
            paise={tx.repayment_paise !== 0 ? tx.repayment_paise : tx.total_paise}
          />
          {balanceAfter !== undefined && (
            <p className="text-xs text-muted">
              {t.balance} <Money paise={balanceAfter} />
            </p>
          )}
          {tx.kind !== 'reversal' && !isReversed && !reversing && (
            <button
              type="button"
              className="mt-1 ml-auto block min-h-9 text-sm font-medium text-danger underline"
              onClick={() => setReversing(true)}
            >
              {t.reverse}
            </button>
          )}
        </div>
      </div>
      {reversing && (
        <ReverseForm
          tx={tx}
          onCancel={() => setReversing(false)}
          onDone={() => {
            setReversing(false)
            onChanged()
          }}
        />
      )}
    </li>
  )
}

function ReverseForm({ tx, onCancel, onDone }: { tx: Transaction; onCancel: () => void; onDone: () => void }) {
  const { t } = useI18n()
  const [reason, setReason] = useState('')
  const [preview, setPreview] = useState<{ data: ReversalPreview; reason: string; key: string } | null>(null)
  const [error, setError] = useState<unknown>(null)
  const [busy, setBusy] = useState(false)

  async function review() {
    setBusy(true)
    setError(null)
    try {
      const data = await previewReversal(tx.id, reason)
      setPreview({ data, reason, key: newIdempotencyKey() })
    } catch (err) {
      setError(err)
    } finally {
      setBusy(false)
    }
  }

  async function confirm() {
    if (!preview) return
    setBusy(true)
    setError(null)
    try {
      await recordReversal(tx.id, { reason: preview.reason, confirmed: true, idempotency_key: preview.key })
      onDone()
    } catch (err) {
      setError(err)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="mt-3 flex flex-col gap-3 rounded-xl border border-danger/40 bg-danger-soft p-3">
      <Field
        label={t.reverseReason}
        value={reason}
        maxLength={200}
        onChange={(e) => {
          setReason(e.target.value)
          setPreview(null)
        }}
      />
      {preview && preview.data.balance_before_paise !== null && preview.data.balance_after_paise !== null && (
        <dl>
          <Row label={t.balanceBefore}>
            <Money paise={preview.data.balance_before_paise} />
          </Row>
          <Row label={t.balanceAfter} tone="result">
            <Money paise={preview.data.balance_after_paise} />
          </Row>
        </dl>
      )}
      <ErrorBanner error={error} />
      <div className="flex gap-3">
        <Button variant="secondary" className="flex-1" onClick={onCancel} disabled={busy}>
          {t.cancel}
        </Button>
        {preview ? (
          <Button variant="danger" className="flex-1" onClick={() => void confirm()} disabled={busy}>
            {busy ? t.saving : t.reverseConfirm}
          </Button>
        ) : (
          <Button className="flex-1" onClick={() => void review()} disabled={busy || !reason.trim()}>
            {t.review}
          </Button>
        )}
      </div>
    </div>
  )
}
