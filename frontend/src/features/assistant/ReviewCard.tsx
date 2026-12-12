import { Clock3 } from 'lucide-react'
import type { ReactNode } from 'react'
import { Badge, Button } from '../../components/ui.tsx'
import { useI18n } from '../../i18n/useI18n.ts'

interface Props {
  title: string
  /** The figures, exactly as the backend's preview gives them. */
  children: ReactNode
  /** Lines under the figures, such as the UPI note. "Nothing is saved yet" is always added. */
  notes?: ReactNode
  busy: boolean
  onConfirm: () => void
  onCancel: () => void
}

/**
 * The shared frame for a sale, payment, purchase or expense that is waiting for the shopkeeper:
 * what will be saved, a clear "not saved yet" state, and explicit Cancel and Confirm. It saves
 * nothing itself; the buttons only call the backend's confirm and cancel endpoints.
 */
export function ReviewCard({ title, children, notes, busy, onConfirm, onCancel }: Props) {
  const { t } = useI18n()
  return (
    <section className="overflow-hidden rounded-2xl border border-line/80 bg-surface shadow-lift">
      <header className="flex flex-wrap items-center justify-between gap-2 border-b border-line bg-tint px-4 py-3">
        <h3 className="font-semibold tracking-tight">{title}</h3>
        <Badge tone="warning">
          <Clock3 aria-hidden className="size-3.5" />
          {t.awaitingConfirm}
        </Badge>
      </header>
      <div className="px-4 py-2 [&_dl]:divide-y [&_dl]:divide-line">{children}</div>
      <div className="flex flex-col gap-1 border-t border-line px-4 py-3 text-sm text-muted">
        {notes}
        <p>{t.notSavedYet}</p>
      </div>
      <div className="flex gap-3 border-t border-line p-4">
        <Button variant="secondary" className="flex-1" onClick={onCancel} disabled={busy}>
          {t.cancel}
        </Button>
        <Button className="flex-1" onClick={onConfirm} disabled={busy}>
          {busy ? t.saving : t.confirm}
        </Button>
      </div>
    </section>
  )
}
