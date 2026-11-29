import type { ButtonHTMLAttributes, InputHTMLAttributes, ReactNode } from 'react'
import { useId } from 'react'
import { errorMessage, useI18n } from '../i18n/useI18n.ts'
import { formatPaise } from '../lib/money.ts'

export function Card({ children, className = '' }: { children: ReactNode; className?: string }) {
  return (
    <section
      className={`rounded-2xl border border-stone-200 bg-white p-4 sm:p-5 dark:border-stone-800 dark:bg-stone-900 ${className}`}
    >
      {children}
    </section>
  )
}

export function ScreenTitle({ children }: { children: ReactNode }) {
  return <h2 className="text-xl font-bold">{children}</h2>
}

type ButtonProps = ButtonHTMLAttributes<HTMLButtonElement> & { variant?: 'primary' | 'secondary' | 'danger' }

export function Button({ variant = 'primary', className = '', type = 'button', ...props }: ButtonProps) {
  const styles = {
    primary: 'bg-orange-700 text-white hover:bg-orange-800',
    secondary:
      'border border-stone-300 bg-white text-stone-800 hover:bg-stone-50 dark:border-stone-700 dark:bg-stone-900 dark:text-stone-100 dark:hover:bg-stone-800',
    danger: 'bg-red-700 text-white hover:bg-red-800',
  }[variant]
  return (
    <button
      type={type}
      className={`min-h-12 rounded-xl px-4 font-semibold disabled:cursor-not-allowed disabled:opacity-50 ${styles} ${className}`}
      {...props}
    />
  )
}

type FieldProps = InputHTMLAttributes<HTMLInputElement> & {
  label: string
  hint?: string
  error?: string | null
}

export function Field({ label, hint, error, className = '', ...props }: FieldProps) {
  const id = useId()
  return (
    <div className={`flex flex-col gap-1 ${className}`}>
      <label htmlFor={id} className="text-sm font-medium text-stone-700 dark:text-stone-300">
        {label}
      </label>
      <input
        id={id}
        aria-invalid={error ? true : undefined}
        className={`min-h-12 rounded-xl border bg-white px-4 text-base dark:bg-stone-950 ${
          error ? 'border-red-500' : 'border-stone-300 dark:border-stone-700'
        }`}
        {...props}
      />
      {error ? (
        <p className="text-sm text-red-600 dark:text-red-400">{error}</p>
      ) : hint ? (
        <p className="text-sm text-stone-500">{hint}</p>
      ) : null}
    </div>
  )
}

export function ErrorBanner({ error, children }: { error: unknown; children?: ReactNode }) {
  const { t } = useI18n()
  if (!error) return null
  return (
    <div role="alert" className="rounded-xl border border-red-300 bg-red-50 p-3 text-red-800 dark:border-red-800 dark:bg-red-950 dark:text-red-200">
      <p>{errorMessage(t, error)}</p>
      {children}
    </div>
  )
}

export function Money({ paise, className = '' }: { paise: number; className?: string }) {
  return <span className={`tabular-nums ${className}`}>{formatPaise(paise)}</span>
}

/** A label/value row used on confirmation cards. */
export function Row({ label, children, strong = false }: { label: string; children: ReactNode; strong?: boolean }) {
  return (
    <div className={`flex items-center justify-between gap-4 py-1.5 ${strong ? 'text-lg font-bold' : ''}`}>
      <dt className="text-stone-600 dark:text-stone-400">{label}</dt>
      <dd className="text-right">{children}</dd>
    </div>
  )
}

export function Loading() {
  const { t } = useI18n()
  return <p className="py-6 text-center text-stone-500">{t.loading}</p>
}
