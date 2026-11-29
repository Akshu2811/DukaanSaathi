import { parseRupeesToPaise } from './money.ts'

/**
 * A live check of the payment breakdown while typing (integer paise, no float math). It only
 * guides the form; what gets confirmed is always the server's preview.
 */
export function breakdown(total: string, cash: string, upi: string, credit: string, walkIn: boolean) {
  const parse = (v: string) => (v.trim() === '' ? 0 : parseRupeesToPaise(v))
  const values = [parse(total), parse(cash), parse(upi), credit.trim() === '' ? null : parseRupeesToPaise(credit)]
  const [t, c, u] = values as (number | null)[]
  const r = values[3]
  if (t === null || c === null || u === null || (credit.trim() !== '' && r === null) || total.trim() === '') {
    return null // not a complete set of amounts yet
  }
  const remaining = t - c - u - (r ?? 0)
  let problem: 'over' | 'short' | 'walkInCredit' | null = null
  if (remaining < 0) problem = 'over'
  else if (r !== null && remaining > 0) problem = 'short'
  else if (walkIn && (remaining > 0 || (r ?? 0) > 0)) problem = 'walkInCredit'
  return { remaining, creditGiven: r !== null, problem }
}

export type Breakdown = NonNullable<ReturnType<typeof breakdown>>
