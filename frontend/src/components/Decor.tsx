import storefront from '../assets/brand/kirana-storefront.svg'

/**
 * Decorative brand artwork. Everything here is hidden from screen readers and never takes a
 * click (`.deco` in index.css), so it cannot change what a screen does. Position and colour come
 * from the caller's classes: put it in a `relative` parent, and keep content above it.
 */
export function Decor({ kind, className = '' }: { kind: 'rings' | 'dots'; className?: string }) {
  return <span aria-hidden data-decor={kind} className={`deco deco-${kind} ${className}`} />
}

/** The golden kirana storefront (src/assets/brand/kirana-storefront.svg). Decorative. */
export function Storefront({ className = '' }: { className?: string }) {
  return (
    <img
      src={storefront}
      alt=""
      aria-hidden
      draggable={false}
      data-decor="storefront"
      className={`pointer-events-none select-none ${className}`}
    />
  )
}
