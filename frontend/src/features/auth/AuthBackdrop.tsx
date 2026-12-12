import { useId } from 'react'

/**
 * The soft, silky shapes behind the sign-in and sign-up forms: a lavender sweep in the top-right
 * corner and three overlapping swells along the bottom, the front one warming to saffron at the
 * right. Filled shapes with no outlines, in the page's wash colours, so it follows light and dark
 * mode. Decorative only: hidden from screen readers and it never takes a click.
 */
export function AuthBackdrop() {
  const id = useId()
  return (
    <svg
      aria-hidden
      data-decor="auth-backdrop"
      viewBox="0 0 600 900"
      preserveAspectRatio="xMidYMid slice"
      className="pointer-events-none absolute inset-0 size-full select-none"
    >
      <defs>
        <linearGradient id={`${id}-top`} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="var(--color-wash-lilac)" stopOpacity="0.5" />
          <stop offset="1" stopColor="var(--color-wash-lavender)" />
        </linearGradient>
        <linearGradient id={`${id}-back`} x1="0" y1="0" x2="1" y2="0">
          <stop offset="0" stopColor="var(--color-wash-lavender)" stopOpacity="0.55" />
          <stop offset="1" stopColor="var(--color-wash-lilac)" stopOpacity="0.8" />
        </linearGradient>
        <linearGradient id={`${id}-mid`} x1="0" y1="0" x2="1" y2="0">
          <stop offset="0" stopColor="var(--color-wash-lilac)" stopOpacity="0.75" />
          <stop offset="1" stopColor="var(--color-wash-lavender)" stopOpacity="0.9" />
        </linearGradient>
        <linearGradient id={`${id}-front`} x1="0" y1="0" x2="1" y2="0.25">
          <stop offset="0" stopColor="var(--color-wash-lavender)" />
          <stop offset="0.4" stopColor="var(--color-wash-lilac)" />
          <stop offset="1" stopColor="var(--color-wash-saffron)" />
        </linearGradient>
      </defs>

      {/* top-right sweep, in two layers */}
      <path d="M210 0C236 74 322 122 412 108S548 150 600 232V0Z" fill={`url(#${id}-top)`} opacity="0.55" />
      <path d="M352 0C372 46 430 78 488 70S574 96 600 150V0Z" fill={`url(#${id}-top)`} opacity="0.7" />

      {/* three swells along the bottom, back to front */}
      {/* Kept low, so on a phone they stay under the form's button and link. */}
      <path d="M0 758C104 706 214 800 348 766S524 672 600 708V900H0Z" fill={`url(#${id}-back)`} opacity="0.6" />
      <path d="M0 818C118 768 236 856 380 822S536 752 600 780V900H0Z" fill={`url(#${id}-mid)`} opacity="0.7" />
      <path d="M0 868C132 834 262 896 410 870S552 822 600 838V900H0Z" fill={`url(#${id}-front)`} />
    </svg>
  )
}
