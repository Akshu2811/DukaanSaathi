/** The DukaanSaathi mark: a shop awning in saffron on the indigo panel colour. */
export function BrandMark({ className = 'size-9' }: { className?: string }) {
  return (
    <span aria-hidden className={`flex shrink-0 items-center justify-center rounded-xl bg-panel ${className}`}>
      <svg viewBox="0 0 24 24" className="size-[62%]" fill="none">
        <path d="M4 10.5 5.6 5h12.8L20 10.5" stroke="var(--color-accent)" strokeWidth="1.8" strokeLinejoin="round" />
        <path
          d="M4 10.5a2.67 2.67 0 0 0 5.33 0 2.67 2.67 0 0 0 5.34 0 2.67 2.67 0 0 0 5.33 0"
          stroke="var(--color-accent)"
          strokeWidth="1.8"
          strokeLinecap="round"
        />
        <path d="M6 14v5h12v-5" stroke="var(--color-on-panel)" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
      </svg>
    </span>
  )
}
