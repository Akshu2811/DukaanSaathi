import { useEffect, useRef, useState, type FormEvent } from 'react'
import {
  ApiError,
  cancelAssistantAction,
  cancelAssistantExpense,
  cancelAssistantPurchase,
  confirmAssistantAction,
  confirmAssistantExpense,
  confirmAssistantPurchase,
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
import { ReplyAudio, SpokenRepliesSwitch } from '../voice/SpeechControls.tsx'
import { MicButton, ReviewBanner, VoicePanel } from '../voice/VoiceControls.tsx'
import { useSpokenReplies } from '../voice/useSpokenReplies.ts'
import { useVoiceInput } from '../voice/useVoiceInput.ts'
import { useVoicePlayback } from '../voice/useVoicePlayback.ts'
import { AssistantResultCard } from './AssistantResultCard.tsx'
import { ChoiceCards } from './ChoiceCards.tsx'
import { PendingActionCard } from './PendingActionCard.tsx'
import { PendingExpenseCard } from './PendingExpenseCard.tsx'
import { PendingPurchaseCard } from './PendingPurchaseCard.tsx'
import { ProposalCard } from './ProposalCard.tsx'
import { storeConversationId, storedConversationId } from '../../lib/conversationStorage.ts'

/** Offers answered with a customer card; the others belong to a proposal card. */
const CUSTOMER_OFFERS: AssistantOffer['type'][] = ['candidate', 'suggestion', 'verify_namesake']

async function openConversation(): Promise<AssistantConversation> {
  const id = storedConversationId()
  if (id !== null) {
    try {
      return await getConversation(id)
    } catch (error) {
      if (!(error instanceof ApiError && error.status === 404)) throw error
    }
  }
  const created = await createConversation()
  storeConversationId(created.id)
  return created
}

interface Props {
  /** Called after the chat saves a new ledger row, so other panels can refresh. */
  onSaved?: () => void
  /** The app's manual language choice; null in Auto mode (the backend detects each message). */
  languageOverride?: LanguageCode | null
  /** Reports the conversation's language, so the app can follow it in Auto mode. */
  onLanguage?: (language: LanguageCode) => void
  /** Show the microphone: the backend reports speech-to-text as available (2E-3). */
  voiceInput?: boolean
  /** Offer spoken replies: the backend reports text-to-speech as available (2E-4). */
  voiceOutput?: boolean
}

/**
 * The assistant turns of a reply that may be spoken: the new ones, and only when the reply
 * leaves nothing waiting for confirmation. Turns are not marked as previews, so a reply that
 * shows or keeps a pending sale, payment, purchase or expense is never spoken (neither its preview nor its
 * "say yes to save" prompt). History loaded with the page is never classified.
 */
function speakableTurns(before: AssistantConversation, after: AssistantConversation): number[] {
  if (after.pending_action !== null || after.pending_purchase || after.pending_expense) return []
  const known = new Set(before.turns.map((turn) => turn.id))
  return after.turns.filter((turn) => turn.role === 'assistant' && !known.has(turn.id)).map((turn) => turn.id)
}

/** The chat endpoint's limit on one message (MessageIn.text). */
const MAX_MESSAGE_CHARS = 500

/**
 * The text assistant (milestone 2A). The backend decides everything: what was understood,
 * which customer, which amount is which. This screen only shows the conversation and sends
 * text, card taps, and explicit Confirm / Cancel.
 */
export function ChatScreen({ onSaved, languageOverride = null, onLanguage, voiceInput = false, voiceOutput = false }: Props) {
  const { t } = useI18n()
  const [conversation, setConversation] = useState<AssistantConversation | null>(null)
  const [text, setText] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<unknown>(null)
  // The latest read-only answer (balance, history, summary). Replaced by the next reply.
  const [result, setResult] = useState<AssistantResult | null>(null)
  // A transcript in the composer that the shopkeeper has not sent yet (2E-3). It is never
  // sent automatically: only the Send button sends it, as an ordinary typed message.
  const [review, setReview] = useState<{ language: LanguageCode | null } | null>(null)
  const endRef = useRef<HTMLDivElement>(null)
  const inputRef = useRef<HTMLInputElement>(null)
  const voice = useVoiceInput({
    language: languageOverride,
    onTranscript: (heard) => {
      setText(heard.text)
      setReview({ language: heard.language })
      inputRef.current?.focus() // ready to correct names, amounts and cash / UPI
    },
  })
  const recording = voice.recorderState !== 'idle'
  // Spoken replies (2E-4): OFF unless the shopkeeper turns the switch on.
  const [spokenReplies, setSpokenReplies] = useSpokenReplies()
  const playback = useVoicePlayback()
  // Assistant turns received in this page view that may be spoken (see speakableTurns).
  const [speakable, setSpeakable] = useState<number[]>([])
  const autoSpoken = useRef(new Set<number>()) // each turn is read automatically at most once
  const speakNow = useRef(false)
  useEffect(() => {
    speakNow.current = voiceOutput && spokenReplies
  }, [voiceOutput, spokenReplies])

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

  /** Run one assistant call. True if it succeeded. */
  async function run(call: () => Promise<AssistantReply>): Promise<boolean> {
    if (!conversation) return false
    setBusy(true)
    setError(null)
    try {
      const reply = await call()
      setConversation(reply.conversation)
      setResult(reply.result ?? null)
      if (reply.transaction && !reply.replayed) onSaved?.()
      if (reply.purchase_result && !reply.purchase_result.replayed) onSaved?.()
      if (reply.expense_result && !reply.expense_result.replayed) onSaved?.()
      if (voiceOutput) {
        playback.stop() // a new answer: the previous reply stops talking
        const eligible = speakableTurns(conversation, reply.conversation)
        if (eligible.length) setSpeakable((ids) => [...ids, ...eligible])
        const fresh = eligible.filter((id) => !autoSpoken.current.has(id))
        if (speakNow.current && fresh.length) {
          fresh.forEach((id) => autoSpoken.current.add(id))
          playback.playSequence(fresh)
        }
      }
      return true
    } catch (err) {
      setError(err)
      // The backend rejected the step (for example an expired preview): show its current state.
      if (err instanceof ApiError && err.status === 409) {
        setConversation(await getConversation(conversation.id).catch(() => conversation))
      }
      return false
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

  async function submit(event: FormEvent) {
    event.preventDefault()
    const message = text.trim()
    if (!message || busy || recording || voice.transcribing || message.length > MAX_MESSAGE_CHARS) return
    if (!review) {
      setText('') // typed messages: unchanged behaviour
      void send({ text: message })
      return
    }
    // A reviewed transcript goes out exactly like a typed message (the chat API has no voice
    // field). It stays in the composer until the send succeeds, so a failure loses nothing.
    if (await send({ text: message })) {
      setText('')
      setReview(null)
    }
  }

  function discardTranscript() {
    setText('')
    setReview(null)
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
    playback.stop()
    setBusy(true)
    setError(null)
    try {
      const created = await createConversation()
      storeConversationId(created.id)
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
  const purchase = conversation.pending_purchase ?? null
  const expense = conversation.pending_expense ?? null
  return (
    <section className="flex flex-col gap-3" aria-label={t.assistant}>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-lg font-semibold">{t.assistant}</h2>
        <div className="flex flex-wrap gap-2">
          {voiceOutput && (
            <SpokenRepliesSwitch
              enabled={spokenReplies}
              onChange={(on) => {
                setSpokenReplies(on) // applies to the next replies; nothing already shown is read
                if (!on) playback.stop()
              }}
            />
          )}
          <Button variant="secondary" onClick={() => void startNew()} disabled={busy}>
            {t.chatNew}
          </Button>
        </div>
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
                {voiceOutput && turn.role === 'assistant' && speakable.includes(turn.id) && (
                  <ReplyAudio
                    turnId={turn.id}
                    playback={playback.current}
                    hasAudio={playback.cached.includes(turn.id)}
                    onPlay={playback.play}
                    onStop={playback.stop}
                  />
                )}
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
      {purchase && (
        <PendingPurchaseCard
          action={purchase}
          busy={busy}
          onConfirm={() => void run(() => confirmAssistantPurchase(purchase.id))}
          onCancel={() => void run(() => cancelAssistantPurchase(purchase.id))}
        />
      )}
      {expense && (
        <PendingExpenseCard
          action={expense}
          busy={busy}
          onConfirm={() => void run(() => confirmAssistantExpense(expense.id))}
          onCancel={() => void run(() => cancelAssistantExpense(expense.id))}
        />
      )}
      <ErrorBanner error={error} />

      {voiceInput && (
        <VoicePanel
          recording={voice.recorderState === 'recording'}
          starting={voice.recorderState === 'starting'}
          transcribing={voice.transcribing}
          elapsedMs={voice.elapsedMs}
          error={voice.error}
          onStop={voice.stop}
          onCancel={voice.cancel}
          onDismissError={voice.clearError}
        />
      )}
      {review && <ReviewBanner language={review.language} onDiscard={discardTranscript} />}
      {text.length > MAX_MESSAGE_CHARS && (
        <p role="alert" className="text-sm text-red-700 dark:text-red-300">
          {t.voice.tooLong(MAX_MESSAGE_CHARS)}
        </p>
      )}

      <form className="flex gap-2" onSubmit={(event) => void submit(event)}>
        <input
          ref={inputRef}
          aria-label={t.chatPlaceholder}
          placeholder={t.chatPlaceholder}
          value={text}
          maxLength={MAX_MESSAGE_CHARS}
          onChange={(e) => {
            setText(e.target.value)
            if (!e.target.value.trim()) setReview(null) // nothing left to review
          }}
          disabled={recording}
          className="min-h-12 min-w-0 flex-1 rounded-xl border border-stone-300 bg-white px-4 text-base dark:border-stone-700 dark:bg-stone-950"
        />
        {voiceInput && !recording && (
          <MicButton
            // One message at a time: send or clear the composer to record a new one.
            disabled={busy || voice.transcribing || text.trim() !== ''}
            hint={text.trim() ? t.voice.clearFirst : undefined}
            onClick={() => {
              playback.stop() // never record the app's own voice
              voice.start()
            }}
          />
        )}
        <Button
          type="submit"
          disabled={busy || recording || voice.transcribing || !text.trim() || text.length > MAX_MESSAGE_CHARS}
        >
          {t.chatSend}
        </Button>
      </form>
    </section>
  )
}
