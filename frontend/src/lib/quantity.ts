/**
 * Quantities arrive from the backend as integer thousandths ("milli-units": 2500 = 2.5 kg).
 * This only formats them for display, with integer arithmetic; the screen never computes stock.
 */
export function formatQuantity(milli: number): string {
  const negative = milli < 0
  const abs = Math.abs(milli)
  const whole = Math.floor(abs / 1000)
  const fraction = String(abs % 1000).padStart(3, '0').replace(/0+$/, '')
  return `${negative ? '−' : ''}${whole}${fraction ? `.${fraction}` : ''}`
}

/**
 * Parse a typed quantity ("2", "2.5", "0.250") into integer thousandths without float math.
 * Returns null for anything else (negative, more than 3 decimals, letters, zero).
 */
export function parseQuantityToMilli(text: string): number | null {
  const match = /^(\d{1,7})(?:\.(\d{1,3}))?$/.exec(text.trim())
  if (!match) return null
  const milli = Number(match[1]) * 1000 + Number((match[2] ?? '').padEnd(3, '0'))
  return milli > 0 ? milli : null
}
