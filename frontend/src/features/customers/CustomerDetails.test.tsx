import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import { en, makeCustomer, mockApi, renderWithI18n } from '../../test/helpers.tsx'
import { CustomerDetails } from './CustomerDetails.tsx'

describe('CustomerDetails', () => {
  it('updates name and mobile on the same customer id', async () => {
    const api = mockApi({
      'PATCH /customers/4': { body: { ...makeCustomer({ id: 4, first_name: 'Rameshwar' }), balance_paise: 0 } },
    })
    const onChanged = vi.fn()
    renderWithI18n(<CustomerDetails customer={makeCustomer({ id: 4 })} onChanged={onChanged} />)

    await userEvent.click(screen.getByRole('button', { name: en.editDetails }))
    const first = screen.getByLabelText(en.firstName)
    await userEvent.clear(first)
    await userEvent.type(first, 'Rameshwar')
    await userEvent.type(screen.getByLabelText(`${en.mobile} (${en.optional})`), '9876543210')
    await userEvent.click(screen.getByRole('button', { name: en.save }))

    expect(api.to('PATCH /customers/4')[0].body).toEqual({
      first_name: 'Rameshwar',
      last_name: 'Kumar',
      mobile: '9876543210',
      keep_previous_name_as_alias: false,
    })
    expect(onChanged).toHaveBeenCalled()
  })

  it('adds a spelling only after the confirmation box is ticked', async () => {
    const api = mockApi({ 'POST /customers/4/aliases': { status: 201, body: { id: 1 } } })
    renderWithI18n(<CustomerDetails customer={makeCustomer({ id: 4 })} onChanged={vi.fn()} />)

    await userEvent.type(screen.getByLabelText(en.spelling), 'రమేష్')
    const add = screen.getByRole('button', { name: en.addSpelling }) as HTMLButtonElement
    expect(add.disabled).toBe(true)
    await userEvent.click(screen.getByLabelText(en.confirmSpelling))
    await userEvent.click(add)

    expect(api.to('POST /customers/4/aliases')[0].body).toEqual({
      name_part: 'first',
      alias: 'రమేష్',
      confirmed: true,
    })
  })

  it('offers to confirm an English name for a legacy customer, keeping the old spelling', async () => {
    const legacy = makeCustomer({ id: 7, first_name: 'రమేష్', last_name: 'కుమార్', name_needs_review: true })
    const api = mockApi({
      'POST /customers/transliterate': {
        body: {
          first_name: { input: 'రమేష్', script: 'telugu', language: 'te', proposal: 'Ramesh', needs_confirmation: true },
          last_name: { input: 'కుమార్', script: 'telugu', language: 'te', proposal: 'Kumar', needs_confirmation: true },
          needs_confirmation: true,
        },
      },
      'PATCH /customers/7': { body: { ...makeCustomer({ id: 7 }), balance_paise: 0 } },
    })
    renderWithI18n(<CustomerDetails customer={legacy} onChanged={vi.fn()} />)

    expect(screen.getByText(en.nameNeedsReview)).toBeTruthy()
    await userEvent.click(screen.getByRole('button', { name: en.fixEnglishName }))
    expect((await screen.findByLabelText(en.firstName) as HTMLInputElement).value).toBe('Ramesh')
    await userEvent.click(screen.getByRole('button', { name: en.save }))

    expect(api.to('PATCH /customers/7')[0].body).toMatchObject({
      first_name: 'Ramesh',
      last_name: 'Kumar',
      keep_previous_name_as_alias: true,
    })
  })

  it('removes a saved spelling', async () => {
    const api = mockApi({ 'DELETE /customers/4/aliases/3': { status: 204, body: null } })
    const customer = makeCustomer({
      id: 4,
      aliases: [
        {
          id: 3,
          name_part: 'first',
          alias: 'रमेश',
          normalized: 'रमेश',
          script: 'devanagari',
          language: 'hi',
          verified_at: '2026-11-28T06:00:00Z',
        },
      ],
    })
    renderWithI18n(<CustomerDetails customer={customer} onChanged={vi.fn()} />)
    await userEvent.click(screen.getByRole('button', { name: `${en.remove} रमेश` }))
    expect(api.to('DELETE /customers/4/aliases/3')).toHaveLength(1)
  })
})
