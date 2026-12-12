import type { ButtonHTMLAttributes, InputHTMLAttributes, ReactNode } from 'react'
import { useId } from 'react'
import { errorMessage, useI18n } from '../i18n/useI18n.ts'
import { formatPaise } from '../lib/money.ts'

/**
 * A raised surface. Primary cards (warm white, the fuller shadow) hold what the screen is for;
 * `tone="secondary"` (lightly tinted, a quieter shadow) is for supporting detail beside or below
 * them. `flush` drops the padding for lists that run edge to edge.
 */
export function Card({
  children,
  className = '',
  flush = false,
  tone = 'primary',
}: {
  children: ReactNode
  className?: string
  flush?: boolean
  tone?: 'primary' | 'secondary'
}) {
  return (
    <section
      className={`rounded-2xl border ${
        tone === 'secondary' ? 'border-line/70 bg-tint shadow-soft' : 'border-line/80 bg-surface shadow-card'
      } ${flush ? '' : 'p-4 sm:p-5'} ${className}`}
    >
      {children}
    </section>
  )
}

export function ScreenTitle({ children }: { children: ReactNode }) {
  return <h2 className="text-2xl font-bold tracking-tight">{children}</h2>
}

/** A screen's heading, with an optional line under it and actions on the right. */
export function PageHeader({ title, subtitle, children }: { title: string; subtitle?: ReactNode; children?: ReactNode }) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-3">
      <div className="min-w-0">
        <h2 className="text-2xl font-bold tracking-tight">{title}</h2>
        {subtitle ? <p className="mt-0.5 text-sm text-muted">{subtitle}</p> : null}
      </div>
      {children}
    </div>
  )
}

/** Small uppercase label above a group of figures. */
export function SectionLabel({ children }: { children: ReactNode }) {
  return <h3 className="text-xs font-semibold tracking-wider text-muted uppercase">{children}</h3>
}

type ButtonProps = ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: 'primary' | 'secondary' | 'danger' | 'ghost'
}

const BUTTON_STYLES = {
  primary: 'bg-brand text-on-solid hover:bg-brand-hover disabled:bg-sunken disabled:text-muted',
  secondary: 'border border-line bg-surface text-ink hover:bg-sunken disabled:opacity-50',
  danger: 'bg-danger-solid text-on-solid hover:opacity-90 disabled:opacity-50',
  ghost: 'text-ink hover:bg-sunken disabled:opacity-50',
} as const

export function Button({ variant = 'primary', className = '', type = 'button', ...props }: ButtonProps) {
  return (
    <button
      type={type}
      className={`inline-flex min-h-12 items-center justify-center gap-2 rounded-xl px-4 font-semibold transition-colors disabled:cursor-not-allowed ${BUTTON_STYLES[variant]} ${className}`}
      {...props}
    />
  )
}

type FieldProps = InputHTMLAttributes<HTMLInputElement> & {
  label: string
  hint?: string
  error?: string | null
  /** A control drawn inside the box on the right, for example show / hide password. */
  trailing?: ReactNode
  /** A small icon inside the box on the left. Decorative: the label already names the field. */
  leading?: ReactNode
}

export function Field({ label, hint, error, trailing, leading, className = '', ...props }: FieldProps) {
  const id = useId()
  return (
    <div className={`flex flex-col gap-1.5 ${className}`}>
      <label htmlFor={id} className="text-sm font-semibold text-ink">
        {label}
      </label>
      <div className="relative">
        {leading ? (
          <span aria-hidden className="pointer-events-none absolute inset-y-0 left-3.5 flex items-center text-muted">
            {leading}
          </span>
        ) : null}
        <input
          id={id}
          aria-invalid={error ? true : undefined}
          className={`min-h-12 w-full rounded-xl border bg-surface px-4 text-base transition-colors placeholder:text-muted/70 ${
            trailing ? 'pr-14' : ''
          } ${leading ? 'pl-11' : ''} ${error ? 'border-danger' : 'border-line-strong hover:border-muted focus:border-brand-fg'}`}
          {...props}
        />
        {trailing ? <div className="absolute inset-y-0 right-1 flex items-center">{trailing}</div> : null}
      </div>
      {error ? <p className="text-sm text-danger">{error}</p> : hint ? <p className="text-sm text-muted">{hint}</p> : null}
    </div>
  )
}

export function ErrorBanner({ error, children }: { error: unknown; children?: ReactNode }) {
  const { t } = useI18n()
  if (!error) return null
  return (
    <div role="alert" className="rounded-xl border border-danger/40 bg-danger-soft p-3 text-danger">
      <p>{errorMessage(t, error)}</p>
      {children}
    </div>
  )
}

export function Money({ paise, className = '' }: { paise: number; className?: string }) {
  return <span className={`tabular-nums ${className}`}>{formatPaise(paise)}</span>
}

/**
 * A label/value row used on confirmation cards. `tone="amount"` is the figure the card is about,
 * shown large; `tone="result"` is what the shopkeeper is left with afterwards, set apart in a tint.
 */
export function Row({
  label,
  children,
  strong = false,
  tone,
}: {
  label: string
  children: ReactNode
  strong?: boolean
  tone?: 'amount' | 'result'
}) {
  if (tone === 'amount') {
    return (
      <div className="flex flex-col gap-0.5 py-3">
        <dt className="text-sm text-muted">{label}</dt>
        <dd className="text-4xl leading-tight font-bold tracking-tight tabular-nums">{children}</dd>
      </div>
    )
  }
  if (tone === 'result') {
    return (
      <div className="my-2 flex items-baseline justify-between gap-4 rounded-xl bg-brand-soft px-3 py-3 text-lg font-bold text-brand-fg">
        <dt>{label}</dt>
        <dd className="text-right tabular-nums">{children}</dd>
      </div>
    )
  }
  return (
    <div className={`flex items-baseline justify-between gap-4 py-2 ${strong ? 'text-lg font-bold' : ''}`}>
      <dt className="text-muted">{label}</dt>
      <dd className="text-right tabular-nums">{children}</dd>
    </div>
  )
}

/** One figure from the server with its label, and an optional line of explanation. */
export function Stat({
  label,
  paise,
  note,
  size = 'md',
}: {
  label: string
  paise: number
  note?: string
  size?: 'md' | 'lg'
}) {
  return (
    <div className="min-w-0">
      <p className="text-sm text-muted">{label}</p>
      <Money paise={paise} className={`block font-bold tracking-tight ${size === 'lg' ? 'text-3xl' : 'text-xl'}`} />
      {note ? <p className="mt-0.5 text-xs text-muted">{note}</p> : null}
    </div>
  )
}

type Tone = 'neutral' | 'brand' | 'success' | 'warning' | 'danger'

const BADGE_TONES: Record<Tone, string> = {
  neutral: 'bg-sunken text-muted',
  brand: 'bg-brand-soft text-brand-fg',
  success: 'bg-success-soft text-success',
  warning: 'bg-warning-soft text-warning',
  danger: 'bg-danger-soft text-danger',
}

/** A short status word. The text always carries the meaning; the colour only supports it. */
export function Badge({ tone = 'neutral', children }: { tone?: Tone; children: ReactNode }) {
  return (
    <span className={`inline-flex items-center gap-1 rounded-md px-2 py-0.5 text-xs font-semibold ${BADGE_TONES[tone]}`}>
      {children}
    </span>
  )
}

/** Shown where a list or panel has nothing yet. */
export function EmptyState({ icon, title, children }: { icon?: ReactNode; title: string; children?: ReactNode }) {
  return (
    <div className="flex flex-col items-center gap-2 px-4 py-8 text-center">
      {icon ? (
        <span aria-hidden className="flex size-11 items-center justify-center rounded-xl bg-sunken text-muted">
          {icon}
        </span>
      ) : null}
      <p className="font-semibold">{title}</p>
      {children ? <div className="max-w-sm text-sm text-muted">{children}</div> : null}
    </div>
  )
}

/** A grey block that stands in for content while it loads. */
export function Skeleton({ className = '' }: { className?: string }) {
  return <span aria-hidden className={`block animate-pulse rounded-lg bg-sunken ${className}`} />
}

export function Loading() {
  const { t } = useI18n()
  return (
    <p className="py-6 text-center text-muted">
      {t.loading}
    </p>
  )
}
