import { useEffect, useRef, useState, type FormEvent } from 'react'
import {
  ApiError,
  cancelAssistantAction,
  confirmAssistantAction,
  createConversation,
  getConversation,
  sendAssistantMessage,
} from '../../api/client.ts'
import type {
  AssistantConversation,
  AssistantMessage,
  AssistantOffer,
  AssistantReply,
  AssistantResult,
  CustomerBrief,
  LanguageCode,
} from '../../api/types.ts'
import { Button, Card, ErrorBanner, Loading } from '../../components/ui.tsx'
import { useI18n } from '../../i18n/useI18n.ts'
import { AssistantResultCard } from './AssistantResultCard.tsx'
import { ChoiceCards } from './ChoiceCards.tsx'
import { PendingActionCard } from './PendingActionCard.tsx'
import { ProposalCard } from './ProposalCard.tsx'

/** Offers answered with a customer card; the others belong to a proposal card. */
const CUSTOMER_OFFERS: AssistantOffer['type'][] = ['candidate', 'suggestion', 'verify_namesake']

const STORAGE_KEY = 'dukaansaathi.conversation'

function storedId(): number | null {
  try {
    const value = Number(window.localStorage.getItem(STORAGE_KEY))
    return Number.isInteger(value) && value > 0 ? value : null
  } catch {
    return null
  }
}

function storeId(id: number): void {
  try {
    window.localStorage.setItem(STORAGE_KEY, String(id))
  } catch {
    // Storage can be blocked; the conversation still works for this page view.
  }
}

async function openConversation(): Promise<AssistantConversation> {
  const id = storedId()
  if (id !== null) {
    try {
      return await getConversation(id)
    } catch (error) {
      if (!(error instanceof ApiError && error.status === 404)) throw error
    }
  }
  const created = await createConversation()
  storeId(created.id)
  return created
}

interface Props {
  /** Called after the chat saves a new ledger row, so other panels can refresh. */
  onSaved?: () => void
  /** The app's manual language choice; null in Auto mode (the backend detects each message). */
  languageOverride?: LanguageCode | null
  /** Reports the conversation's language, so the app can follow it in Auto mode. */
  onLanguage?: (language: LanguageCode) => void
}

/**
 * The text assistant (milestone 2A). The backend decides everything: what was understood,
 * which customer, which amount is which. This screen only shows the conversation and sends
 * text, card taps, and explicit Confirm / Cancel.
 */
export function ChatScreen({ onSaved, languageOverride = null, onLanguage }: Props) {
  const { t } = useI18n()
  const [conversation, setConversation] = useState<AssistantConversation | null>(null)
  const [text, setText] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<unknown>(null)
  // The latest read-only answer (balance, history, summary). Replaced by the next reply.
  const [result, setResult] = useState<AssistantResult | null>(null)
  const endRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    let active = true
    openConversation().then(
      (c) => {
        if (active) setConversation(c)
      },
      (err: unknown) => {
        if (active) setError(err)
      },
    )
    return () => {
      active = false
    }
  }, [])

  const turnCount = conversation?.turns.length ?? 0
  useEffect(() => {
    endRef.current?.scrollIntoView?.({ block: 'nearest' })
  }, [turnCount])

  async function run(call: () => Promise<AssistantReply>) {
    if (!conversation) return
    setBusy(true)
    setError(null)
    try {
      const reply = await call()
      setConversation(reply.conversation)
      setResult(reply.result ?? null)
      if (reply.transaction && !reply.replayed) onSaved?.()
    } catch (err) {
      setError(err)
      // The backend rejected the step (for example an expired preview): show its current state.
      if (err instanceof ApiError && err.status === 409) {
        setConversation(await getConversation(conversation.id).catch(() => conversation))
      }
    } finally {
      setBusy(false)
    }
  }

  const conversationLanguage = conversation?.language
  useEffect(() => {
    if (conversationLanguage) onLanguage?.(conversationLanguage)
  }, [conversationLanguage, onLanguage])

  const send = (message: AssistantMessage) =>
    run(() =>
      sendAssistantMessage(
        (conversation as AssistantConversation).id,
        languageOverride ? { ...message, language_override: languageOverride } : message,
      ),
    )

  function submit(event: FormEvent) {
    event.preventDefault()
    const message = text.trim()
    if (!message || busy) return
    setText('')
    void send({ text: message })
  }

  function select(customer: CustomerBrief) {
    if (!conversation?.offer) return
    void send({
      selection: { offer_id: conversation.offer.offer_id, type: conversation.offer.type, customer_id: customer.id },
    })
  }

  /** Yes / No on an alias or registration proposal: a selection tied to the current offer. */
  function answerProposal(yes: boolean) {
    const offer = conversation?.offer
    if (!offer) return
    const customerId = offer.customers[0]?.id
    void send({
      selection: {
        offer_id: offer.offer_id,
        type: yes ? offer.type : 'decline',
        ...(yes && customerId !== undefined ? { customer_id: customerId } : {}),
      },
    })
  }

  async function startNew() {
    setBusy(true)
    setError(null)
    try {
      const created = await createConversation()
      storeId(created.id)
      setConversation(created)
      setResult(null)
    } catch (err) {
      setError(err)
    } finally {
      setBusy(false)
    }
  }

  if (!conversation) return error ? <ErrorBanner error={error} /> : <Loading />

  const action = conversation.pending_action
  return (
    <section className="flex flex-col gap-3" aria-label={t.assistant}>
      <div className="flex items-center justify-between gap-3">
        <h2 className="text-lg font-semibold">{t.assistant}</h2>
        <Button variant="secondary" onClick={() => void startNew()} disabled={busy}>
          {t.chatNew}
        </Button>
      </div>

      <Card className="max-h-[28rem] overflow-y-auto">
        {conversation.turns.length === 0 ? (
          <div className="text-sm text-stone-500">
            <p>{t.chatEmpty}</p>
          </div>
        ) : (
          <ol className="flex flex-col gap-2" data-testid="assistant-turns">
            {conversation.turns.map((turn) => (
              <li
                key={turn.id}
                className={`max-w-[85%] rounded-2xl px-3 py-2 text-sm whitespace-pre-line ${
                  turn.role === 'user'
                    ? 'self-end bg-orange-700 text-white'
                    : 'self-start bg-stone-100 text-stone-900 dark:bg-stone-800 dark:text-stone-100'
                }`}
              >
                {turn.text}
              </li>
            ))}
          </ol>
        )}
        {busy && (
          <p className="mt-2 text-sm text-stone-500" role="status">
            {t.chatThinking}
          </p>
        )}
        <div ref={endRef} />
      </Card>

      {result && <AssistantResultCard result={result} />}
      {conversation.offer && CUSTOMER_OFFERS.includes(conversation.offer.type) && (
        <ChoiceCards offer={conversation.offer} busy={busy} onSelect={select} />
      )}
      {conversation.proposal && (
        <ProposalCard
          proposal={conversation.proposal}
          offer={conversation.offer}
          busy={busy}
          onYes={() => answerProposal(true)}
          onNo={() => answerProposal(false)}
        />
      )}
      {action && (
        <PendingActionCard
          action={action}
          busy={busy}
          onConfirm={() => void run(() => confirmAssistantAction(action.id))}
          onCancel={() => void run(() => cancelAssistantAction(action.id))}
        />
      )}
      <ErrorBanner error={error} />

      <form className="flex gap-2" onSubmit={submit}>
        <input
          aria-label={t.chatPlaceholder}
          placeholder={t.chatPlaceholder}
          value={text}
          maxLength={500}
          onChange={(e) => setText(e.target.value)}
          className="min-h-12 min-w-0 flex-1 rounded-xl border border-stone-300 bg-white px-4 text-base dark:border-stone-700 dark:bg-stone-950"
        />
        <Button type="submit" disabled={busy || !text.trim()}>
          {t.chatSend}
        </Button>
      </form>
    </section>
  )
}
