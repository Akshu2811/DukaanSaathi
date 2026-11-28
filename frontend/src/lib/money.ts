// Money crosses the API as integer paise. The UI parses typed rupees by splitting the
// string, so floating-point arithmetic never touches an amount.

export const MAX_AMOUNT_PAISE = 1_000_000_000 // ₹1 crore, the backend's per-transaction cap

const AMOUNT = /^(\d{1,8})(?:\.(\d{1,2}))?$/

/** "250" → 25000, "250.5" → 25050, "₹1,250.75" → 125075. Returns null if the input isn't a valid amount. */
export function parseRupeesToPaise(input: string): number | null {
  const text = input
    .trim()
    .replace(/^(rs\.?|inr)/i, '')
    .replace(/[₹,\s]/g, '')
  const match = AMOUNT.exec(text)
  if (!match) return null
  const rupees = Number(match[1])
  const fraction = Number((match[2] ?? '').padEnd(2, '0'))
  const paise = rupees * 100 + fraction
  return paise <= MAX_AMOUNT_PAISE ? paise : null
}

const grouping = new Intl.NumberFormat('en-IN')

/** 12505050 → "₹1,25,050.50"; whole rupees omit the paise: 25000 → "₹250". */
export function formatPaise(paise: number): string {
  const abs = Math.abs(paise)
  const fraction = abs % 100
  const rupees = (abs - fraction) / 100
  const text = `₹${grouping.format(rupees)}${fraction ? `.${String(fraction).padStart(2, '0')}` : ''}`
  return paise < 0 ? `−${text}` : text
}
