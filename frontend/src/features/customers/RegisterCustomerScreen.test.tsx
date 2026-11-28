import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { apiError, en, makeCustomer, mockApi, renderWithI18n } from '../../test/helpers.tsx'
import { RegisterCustomerScreen } from './RegisterCustomerScreen.tsx'

async function fill(first: string, last: string, mobile?: string) {
  await userEvent.type(screen.getByLabelText(en.firstName), first)
  await userEvent.type(screen.getByLabelText(en.lastName), last)
  if (mobile) await userEvent.type(screen.getByLabelText(`${en.mobile} (${en.optional})`), mobile)
  await userEvent.click(screen.getByRole('button', { name: en.register }))
}

describe('RegisterCustomerScreen', () => {
  it('registers a customer with an optional mobile', async () => {
    const api = mockApi({
      'POST /customers': { status: 201, body: { customer: makeCustomer({ id: 5 }), warnings: [] } },
    })
    renderWithI18n(<RegisterCustomerScreen />)
    await fill('Ramesh', 'Kumar')
    expect(api.to('POST /customers')[0].body).toEqual({ first_name: 'Ramesh', last_name: 'Kumar', mobile: null })
    expect(await screen.findByText(en.registered)).toBeTruthy()
    expect(screen.getByRole('link', { name: en.recordSale }).getAttribute('href')).toBe('#/sale?customer=5')
  })

  it('cannot submit without a surname', async () => {
    mockApi({})
    renderWithI18n(<RegisterCustomerScreen />)
    await userEvent.type(screen.getByLabelText(en.firstName), 'Ramesh')
    const submit = screen.getByRole('button', { name: en.register }) as HTMLButtonElement
    expect(submit.disabled).toBe(true)
  })

  it('explains that a duplicate full name needs a mobile number', async () => {
    mockApi({
      'POST /customers': apiError(422, 'MOBILE_REQUIRED_FOR_DUPLICATE_NAME', { existing_customer_ids: [1] }),
    })
    renderWithI18n(<RegisterCustomerScreen />)
    await fill('Ramesh', 'Kumar')
    expect((await screen.findByRole('alert')).textContent).toContain(
      en.errors.MOBILE_REQUIRED_FOR_DUPLICATE_NAME,
    )
  })

  it('rejects a mobile number already registered', async () => {
    mockApi({ 'POST /customers': apiError(409, 'MOBILE_ALREADY_REGISTERED', { customer_id: 1 }) })
    renderWithI18n(<RegisterCustomerScreen />)
    await fill('Suresh', 'Rao', '9876543210')
    expect((await screen.findByRole('alert')).textContent).toContain(en.errors.MOBILE_ALREADY_REGISTERED)
  })

  it('warns when an existing same-name customer has no mobile', async () => {
    mockApi({
      'POST /customers': {
        status: 201,
        body: {
          customer: makeCustomer({ id: 6, mobile: '9876543210' }),
          warnings: ['SAME_NAME_CUSTOMER_WITHOUT_MOBILE'],
        },
      },
    })
    renderWithI18n(<RegisterCustomerScreen />)
    await fill('Ramesh', 'Kumar', '9876543210')
    expect(await screen.findByText(en.sameNameWarning)).toBeTruthy()
  })

  it('renders in Telugu', async () => {
    mockApi({})
    renderWithI18n(<RegisterCustomerScreen />, 'te')
    expect(screen.getByLabelText('మొదటి పేరు')).toBeTruthy()
  })

  it.each([
    ['Telugu', 'రమేష్', 'రెడ్డి', 'telugu', 'te'],
    ['Hindi', 'रमेश', 'रेड्डी', 'devanagari', 'hi'],
  ])(
    'registers a %s name only after the English spelling is confirmed',
    async (_language, nativeFirst, nativeLast, script, lang) => {
      const proposal = (input: string, latin: string) => ({
        input,
        script,
        language: lang,
        proposal: latin,
        needs_confirmation: true,
      })
      const api = mockApi({
        'POST /customers/transliterate': {
          body: {
            first_name: proposal(nativeFirst, 'Ramesh'),
            last_name: proposal(nativeLast, 'Reddi'),
            needs_confirmation: true,
          },
        },
        'POST /customers': {
          status: 201,
          body: { customer: makeCustomer({ id: 8, last_name: 'Reddy' }), warnings: [] },
        },
      })
      renderWithI18n(<RegisterCustomerScreen />)
      await fill(nativeFirst, nativeLast)

      // The proposal is shown for confirmation; nothing is registered yet.
      const confirmBox = await screen.findByTestId('transliteration-confirm')
      expect(confirmBox.textContent).toContain(nativeFirst)
      expect(api.to('POST /customers')).toHaveLength(0)

      // The shopkeeper corrects the proposed surname, then confirms.
      const surname = screen.getByLabelText(en.lastName)
      await userEvent.clear(surname)
      await userEvent.type(surname, 'Reddy')
      await userEvent.click(screen.getByRole('button', { name: en.confirmRegister }))

      expect(api.to('POST /customers')[0].body).toEqual({
        first_name: 'Ramesh',
        last_name: 'Reddy',
        mobile: null,
        native_first_name: nativeFirst,
        native_last_name: nativeLast,
        transliteration_confirmed: true,
      })
      expect(await screen.findByText(en.registered)).toBeTruthy()
    },
  )

  it('does not call transliteration for English names', async () => {
    const api = mockApi({
      'POST /customers': { status: 201, body: { customer: makeCustomer({ id: 5 }), warnings: [] } },
    })
    renderWithI18n(<RegisterCustomerScreen />)
    await fill('Ramesh', 'Kumar')
    await screen.findByText(en.registered)
    expect(api.to('POST /customers/transliterate')).toHaveLength(0)
  })

  it('cancelling the confirmation saves nothing', async () => {
    const api = mockApi({
      'POST /customers/transliterate': {
        body: {
          first_name: { input: 'రమేష్', script: 'telugu', language: 'te', proposal: 'Ramesh', needs_confirmation: true },
          last_name: { input: 'Kumar', script: 'latin', language: 'en', proposal: 'Kumar', needs_confirmation: false },
          needs_confirmation: true,
        },
      },
    })
    renderWithI18n(<RegisterCustomerScreen />)
    await fill('రమేష్', 'Kumar')
    await screen.findByTestId('transliteration-confirm')
    await userEvent.click(screen.getByRole('button', { name: en.cancel }))
    expect(screen.getByRole('button', { name: en.register })).toBeTruthy()
    expect(api.to('POST /customers')).toHaveLength(0)
  })
})
