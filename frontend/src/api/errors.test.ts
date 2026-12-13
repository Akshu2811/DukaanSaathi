import { afterEach, describe, expect, it, vi } from 'vitest'
import { UI_STRINGS } from '../i18n/strings.ts'
import { errorMessage } from '../i18n/useI18n.ts'
import { mockApi } from '../test/helpers.tsx'
import { ApiError, getCustomer } from './client.ts'

afterEach(() => vi.unstubAllGlobals())

async function failure(status: number, body: unknown): Promise<ApiError> {
  mockApi({ 'GET /customers/1': { status, body } })
  const error = await getCustomer(1).catch((e: unknown) => e)
  if (!(error instanceof ApiError)) throw new Error('expected an ApiError')
  return error
}

describe('backend error replies', () => {
  it('reads an invalid-input reply: code, and where the problem is', async () => {
    const errors = [{ loc: ['path', 'customer_id'], type: 'less_than_equal', msg: 'Input should be less than …' }]
    const error = await failure(422, {
      error: { code: 'VALIDATION_ERROR', message: 'Some details are not valid.', details: { errors } },
    })
    expect([error.status, error.code]).toEqual([422, 'VALIDATION_ERROR'])
    expect(error.details.errors).toEqual(errors)
    expect(errorMessage(UI_STRINGS.hi, error)).toBe(UI_STRINGS.hi.errors.VALIDATION_ERROR)
  })

  it.each([
    [500, 'INTERNAL_ERROR', 'SERVER_ERROR'],
    [404, 'ROUTE_NOT_FOUND', 'SERVER_OUTDATED'],
    [405, 'METHOD_NOT_ALLOWED', 'SERVER_OUTDATED'],
    [400, 'BAD_REQUEST', 'UNKNOWN'],
    [418, 'HTTP_ERROR', 'UNKNOWN'],
  ])('shows a server-side message in the chosen language for %i %s', async (status, code, key) => {
    const error = await failure(status, { error: { code, message: 'English server text', details: {} } })
    expect(error.code).toBe(code)
    for (const t of [UI_STRINGS.en, UI_STRINGS.hi, UI_STRINGS.te, UI_STRINGS.kn]) {
      expect(t.errors[key]).toBeTruthy()
      expect(errorMessage(t, error)).toBe(t.errors[key])
    }
  })

  it('still understands the older invalid-input shape', async () => {
    const error = await failure(422, { detail: [{ loc: ['body'], msg: 'x' }] })
    expect(error.code).toBe('VALIDATION_ERROR')
  })
})
