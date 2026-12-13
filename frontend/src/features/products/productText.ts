import type { UiStrings } from '../../i18n/strings.ts'
import { formatQuantity } from '../../lib/quantity.ts'

/** "44 packet": the backend's quantity (integer thousandths) with the unit's word in the screen language. */
export function quantityText(t: UiStrings, milli: number, unit: string): string {
  return `${formatQuantity(milli)} ${t.products.units[unit] ?? unit}`
}

/** A typed count that may be zero ("0", "2", "2.5") as integer thousandths, without float math. */
export function parseCountToMilli(text: string): number | null {
  const match = /^(\d{1,7})(?:\.(\d{1,3}))?$/.exec(text.trim())
  if (!match) return null
  return Number(match[1]) * 1000 + Number((match[2] ?? '').padEnd(3, '0'))
}

/** Integer paise as the text a rupee input holds ("14", "14.50"). */
export function paiseToInput(paise: number | null): string {
  if (paise === null) return ''
  const rest = paise % 100
  return `${Math.floor(paise / 100)}${rest ? `.${String(rest).padStart(2, '0')}` : ''}`
}

export const STATUS_TONE: Record<string, 'success' | 'warning' | 'danger' | 'neutral'> = {
  ok: 'success',
  low: 'warning',
  out: 'danger',
  untracked: 'neutral',
}
