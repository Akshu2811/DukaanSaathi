import { describe, expect, it } from 'vitest'
import { formatPaise, parseRupeesToPaise } from './money.ts'

describe('parseRupeesToPaise', () => {
  it.each([
    ['250', 25_000],
    ['250.5', 25_050],
    ['250.50', 25_050],
    ['0.01', 1],
    ['0', 0],
    [' ₹1,250.75 ', 125_075],
    ['Rs. 99', 9_900],
    ['10000000', 1_000_000_000], // ₹1 crore cap is allowed
    ['0.1', 10],
    ['1234.07', 123_407], // a float-based parse would risk 123406.99999
  ])('parses %j as %i paise', (input, expected) => {
    expect(parseRupeesToPaise(input)).toBe(expected)
  })

  it.each(['', 'abc', '-5', '1.234', '1e3', '12.', '.5', '10000000.01', '1,00,00,00,000'])(
    'rejects %j',
    (input) => {
      expect(parseRupeesToPaise(input)).toBeNull()
    },
  )
})

describe('formatPaise', () => {
  it.each([
    [25_000, '₹250'],
    [25_050, '₹250.50'],
    [12_505_050, '₹1,25,050.50'],
    [1, '₹0.01'],
    [0, '₹0'],
    [-30_000, '−₹300'],
  ])('formats %i as %s', (paise, expected) => {
    expect(formatPaise(paise)).toBe(expected)
  })
})
