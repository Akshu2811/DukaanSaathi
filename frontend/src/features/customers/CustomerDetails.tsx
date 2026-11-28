import { useState, type FormEvent } from 'react'
import { addCustomerAlias, deleteCustomerAlias, transliterateNames, updateCustomer } from '../../api/client.ts'
import type { Customer, NamePart } from '../../api/types.ts'
import { Button, Card, ErrorBanner, Field } from '../../components/ui.tsx'
import { useI18n } from '../../i18n/useI18n.ts'

interface Props {
  customer: Customer
  onChanged: () => void
}

/**
 * Customer details: edit the canonical (English) name and mobile, confirm an English name
 * for legacy customers, and manage verified spellings. The customer id and the ledger are
 * never changed by anything here.
 */
export function CustomerDetails({ customer, onChanged }: Props) {
  const { t } = useI18n()
  const [editing, setEditing] = useState<{ first: string; last: string; mobile: string; keepOld: boolean } | null>(
    null,
  )
  const [aliasPart, setAliasPart] = useState<NamePart>('first')
  const [aliasText, setAliasText] = useState('')
  const [aliasConfirmed, setAliasConfirmed] = useState(false)
  const [error, setError] = useState<unknown>(null)
  const [busy, setBusy] = useState(false)

  async function run(action: () => Promise<unknown>) {
    setBusy(true)
    setError(null)
    try {
      await action()
      return true
    } catch (err) {
      setError(err)
      return false
    } finally {
      setBusy(false)
    }
  }

  function startEdit() {
    setEditing({ first: customer.first_name, last: customer.last_name, mobile: customer.mobile ?? '', keepOld: false })
  }

  async function startEnglishNameReview() {
    await run(async () => {
      const proposals = await transliterateNames(customer.first_name, customer.last_name)
      setEditing({
        first: proposals.first_name.proposal,
        last: proposals.last_name.proposal,
        mobile: customer.mobile ?? '',
        keepOld: true,
      })
    })
  }

  async function saveDetails(event: FormEvent) {
    event.preventDefault()
    if (!editing) return
    const ok = await run(() =>
      updateCustomer(customer.id, {
        first_name: editing.first,
        last_name: editing.last,
        mobile: editing.mobile.trim() || null,
        keep_previous_name_as_alias: editing.keepOld,
      }),
    )
    if (ok) {
      setEditing(null)
      onChanged()
    }
  }

  async function saveAlias(event: FormEvent) {
    event.preventDefault()
    if (!aliasConfirmed || !aliasText.trim()) return
    const ok = await run(() => addCustomerAlias(customer.id, aliasPart, aliasText))
    if (ok) {
      setAliasText('')
      setAliasConfirmed(false)
      onChanged()
    }
  }

  async function removeAlias(aliasId: number) {
    if (await run(() => deleteCustomerAlias(customer.id, aliasId))) onChanged()
  }

  return (
    <Card>
      {customer.name_needs_review && !editing && (
        <div className="mb-3 flex flex-col gap-2 rounded-xl bg-amber-50 p-3 text-sm text-amber-900 dark:bg-amber-950 dark:text-amber-200">
          <p>{t.nameNeedsReview}</p>
          <Button onClick={() => void startEnglishNameReview()} disabled={busy}>
            {t.fixEnglishName}
          </Button>
        </div>
      )}

      {editing ? (
        <form className="flex flex-col gap-3" onSubmit={saveDetails} noValidate data-testid="edit-customer">
          <Field label={t.firstName} value={editing.first} onChange={(e) => setEditing({ ...editing, first: e.target.value })} />
          <Field label={t.lastName} value={editing.last} onChange={(e) => setEditing({ ...editing, last: e.target.value })} />
          <Field
            label={`${t.mobile} (${t.optional})`}
            inputMode="tel"
            value={editing.mobile}
            hint={t.mobileHelp}
            onChange={(e) => setEditing({ ...editing, mobile: e.target.value })}
          />
          <label className="flex min-h-11 items-center gap-3 text-sm">
            <input
              type="checkbox"
              className="size-5 accent-orange-700"
              checked={editing.keepOld}
              onChange={(e) => setEditing({ ...editing, keepOld: e.target.checked })}
            />
            {t.keepOldName}
          </label>
          <ErrorBanner error={error} />
          <div className="flex gap-3">
            <Button variant="secondary" className="flex-1" onClick={() => setEditing(null)} disabled={busy}>
              {t.cancel}
            </Button>
            <Button type="submit" className="flex-1" disabled={busy || !editing.first.trim() || !editing.last.trim()}>
              {busy ? t.saving : t.save}
            </Button>
          </div>
        </form>
      ) : (
        <>
          <div className="mb-3 flex items-center justify-between gap-3">
            <h3 className="font-semibold">{t.spellings}</h3>
            <Button variant="secondary" onClick={startEdit}>
              {t.editDetails}
            </Button>
          </div>
          {customer.aliases.length === 0 ? (
            <p className="text-sm text-stone-500">{t.noSpellings}</p>
          ) : (
            <ul className="flex flex-wrap gap-2" data-testid="aliases">
              {customer.aliases.map((alias) => (
                <li
                  key={alias.id}
                  className="flex items-center gap-2 rounded-full border border-stone-300 py-1 pr-1 pl-3 text-sm dark:border-stone-700"
                >
                  <span>{alias.alias}</span>
                  <span className="text-xs text-stone-500">{alias.name_part === 'first' ? t.firstName : t.lastName}</span>
                  <button
                    type="button"
                    aria-label={`${t.remove} ${alias.alias}`}
                    className="min-h-8 min-w-8 rounded-full text-stone-500 hover:bg-stone-100 dark:hover:bg-stone-800"
                    onClick={() => void removeAlias(alias.id)}
                    disabled={busy}
                  >
                    ×
                  </button>
                </li>
              ))}
            </ul>
          )}

          <form className="mt-4 flex flex-col gap-3" onSubmit={saveAlias} noValidate>
            <p className="text-sm font-medium">{t.addSpelling}</p>
            <div className="flex gap-2">
              <select
                aria-label={t.addSpelling}
                value={aliasPart}
                onChange={(e) => setAliasPart(e.target.value as NamePart)}
                className="min-h-12 rounded-xl border border-stone-300 bg-white px-3 dark:border-stone-700 dark:bg-stone-950"
              >
                <option value="first">{t.firstName}</option>
                <option value="last">{t.lastName}</option>
              </select>
              <Field
                className="flex-1"
                label={t.spelling}
                value={aliasText}
                onChange={(e) => {
                  setAliasText(e.target.value)
                  setAliasConfirmed(false)
                }}
              />
            </div>
            <label className="flex min-h-11 items-center gap-3 text-sm">
              <input
                type="checkbox"
                className="size-5 accent-orange-700"
                checked={aliasConfirmed}
                onChange={(e) => setAliasConfirmed(e.target.checked)}
              />
              {t.confirmSpelling}
            </label>
            {!editing && <ErrorBanner error={error} />}
            <Button type="submit" variant="secondary" disabled={busy || !aliasConfirmed || !aliasText.trim()}>
              {t.addSpelling}
            </Button>
          </form>
        </>
      )}
    </Card>
  )
}
