import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import { en, makeCustomer, mockApi, renderWithI18n, identifyReply } from '../../test/helpers.tsx'
import { CustomerFinder } from './CustomerFinder.tsx'

const kumar = makeCustomer({ id: 1, last_name: 'Kumar' })
const reddy = makeCustomer({ id: 2, last_name: 'Reddy' })

describe('CustomerFinder', () => {
  it('selects the customer when the first name matches exactly one', async () => {
    const api = mockApi({
      'POST /customers/identify': identifyReply({ status: 'matched', customer: kumar, candidates: [], not_found_at: null }),
    })
    const onChange = vi.fn()
    renderWithI18n(<CustomerFinder value={null} onChange={onChange} />)

    await userEvent.type(screen.getByLabelText(en.enterFirstName), 'Ramesh')
    await userEvent.click(screen.getByRole('button', { name: en.find }))

    expect(api.to('POST /customers/identify')[0].body).toEqual({
      first_name: 'Ramesh',
      last_name: null,
      mobile: null,
    })
    expect(onChange).toHaveBeenCalledWith(kumar)
  })

  it('asks for the surname when first names are shared, then matches on it', async () => {
    const api = mockApi({
      'POST /customers/identify': (body) =>
        (body as { last_name: string | null }).last_name
          ? identifyReply({ status: 'matched', customer: reddy, candidates: [], not_found_at: null })
          : identifyReply({ status: 'needs_surname', customer: null, candidates: [kumar, reddy], not_found_at: null }),
    })
    const onChange = vi.fn()
    renderWithI18n(<CustomerFinder value={null} onChange={onChange} />)

    await userEvent.type(screen.getByLabelText(en.enterFirstName), 'Ramesh{Enter}')
    expect(await screen.findByText(en.needsSurname)).toBeTruthy()
    expect(onChange).not.toHaveBeenCalled() // never auto-picks one of several

    await userEvent.type(screen.getByLabelText(en.lastName), 'Reddy')
    await userEvent.click(screen.getByRole('button', { name: en.find }))

    expect(api.to('POST /customers/identify')[1].body).toEqual({
      first_name: 'Ramesh',
      last_name: 'Reddy',
      mobile: null,
    })
    expect(onChange).toHaveBeenCalledWith(reddy)
  })

  it('lets the shopkeeper pick a candidate explicitly', async () => {
    mockApi({
      'POST /customers/identify': identifyReply({ status: 'needs_surname', customer: null, candidates: [kumar, reddy], not_found_at: null }),
    })
    const onChange = vi.fn()
    renderWithI18n(<CustomerFinder value={null} onChange={onChange} />)

    await userEvent.type(screen.getByLabelText(en.enterFirstName), 'Ramesh{Enter}')
    await userEvent.click(await screen.findByRole('button', { name: /Ramesh Kumar/ }))
    expect(onChange).toHaveBeenCalledWith(kumar)
  })

  it('asks for the mobile number when full names are shared', async () => {
    mockApi({
      'POST /customers/identify': {
        body: {
          status: 'needs_mobile',
          customer: null,
          candidates: [makeCustomer({ id: 3, mobile: '9876543210' }), makeCustomer({ id: 4 })],
          not_found_at: null,
        },
      },
    })
    renderWithI18n(<CustomerFinder value={null} onChange={vi.fn()} />)
    await userEvent.type(screen.getByLabelText(en.enterFirstName), 'Ramesh{Enter}')
    expect(await screen.findByText(en.needsMobile)).toBeTruthy()
    expect(screen.getByLabelText(en.mobile)).toBeTruthy()
  })

  it('offers registration when no customer matches', async () => {
    mockApi({
      'POST /customers/identify': identifyReply({ status: 'not_found', customer: null, candidates: [], not_found_at: 'first_name' }),
    })
    const onChange = vi.fn()
    renderWithI18n(<CustomerFinder value={null} onChange={onChange} />)
    await userEvent.type(screen.getByLabelText(en.enterFirstName), 'Mahesh{Enter}')
    expect(await screen.findByText(en.notFoundFirst, { exact: false })).toBeTruthy()
    expect(screen.getByRole('link', { name: en.registerNew }).getAttribute('href')).toBe('#/customers/new')
    expect(screen.getByText(en.correctSpelling, { exact: false })).toBeTruthy()
    expect(onChange).not.toHaveBeenCalled()
  })

  it('never selects a suggestion without explicit confirmation', async () => {
    const api = mockApi({
      'POST /customers/identify': identifyReply({ status: 'not_found', not_found_at: 'first_name', suggestions: [kumar] }),
    })
    const onChange = vi.fn()
    renderWithI18n(<CustomerFinder value={null} onChange={onChange} />)
    await userEvent.type(screen.getByLabelText(en.enterFirstName), 'रमेश{Enter}')

    // Shown as a suggestion only.
    await userEvent.click(await within(await screen.findByTestId('suggestions')).findByRole('button', { name: /Ramesh Kumar/ }))
    expect(onChange).not.toHaveBeenCalled()
    expect(screen.getByText(en.useThisCustomer('Ramesh Kumar'))).toBeTruthy()

    await userEvent.click(screen.getByRole('button', { name: en.yesUse }))
    expect(onChange).toHaveBeenCalledWith(kumar)
    expect(api.to('POST /customers/1/aliases')).toHaveLength(0) // not remembered unless asked
  })

  it('remembers the typed spelling as a verified alias only when asked', async () => {
    const api = mockApi({
      'POST /customers/identify': identifyReply({ status: 'not_found', not_found_at: 'first_name', suggestions: [kumar] }),
      'POST /customers/1/aliases': { status: 201, body: { id: 9, name_part: 'first', alias: 'रमेश' } },
    })
    const onChange = vi.fn()
    renderWithI18n(<CustomerFinder value={null} onChange={onChange} />)
    await userEvent.type(screen.getByLabelText(en.enterFirstName), 'रमेश{Enter}')
    await userEvent.click(await screen.findByRole('button', { name: /Ramesh Kumar/ }))
    await userEvent.click(screen.getByRole('button', { name: en.yesUseAndRemember('रमेश') }))

    expect(api.to('POST /customers/1/aliases')[0].body).toEqual({ name_part: 'first', alias: 'रमेश', confirmed: true })
    expect(onChange).toHaveBeenCalledWith(kumar)
  })

  it('asks for an explicit pick when mobile numbers cannot separate namesakes', async () => {
    mockApi({
      'POST /customers/identify': identifyReply({
        status: 'needs_mobile',
        candidates: [makeCustomer({ id: 3 }), makeCustomer({ id: 4, mobile: '9876543210' })],
        requires_explicit_selection: true,
      }),
    })
    const onChange = vi.fn()
    renderWithI18n(<CustomerFinder value={null} onChange={onChange} />)
    await userEvent.type(screen.getByLabelText(en.enterFirstName), 'Ramesh{Enter}')
    expect(await screen.findByText(en.pickFromList)).toBeTruthy()
    expect(onChange).not.toHaveBeenCalled()
    await userEvent.click(screen.getByRole('button', { name: /C-0003/ }))
    expect(onChange).toHaveBeenCalledWith(expect.objectContaining({ id: 3 }))
  })
})
