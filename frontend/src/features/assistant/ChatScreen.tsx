import { CornerDownLeft, MessageSquareText, Mic, Plus, SendHorizontal } from 'lucide-react'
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
import { Button, ErrorBanner, Loading } from '../../components/ui.tsx'
import { Decor } from '../../components/Decor.tsx'
import { useI18n } from '../../i18n/useI18n.ts'
import { HandsFreeSwitch, ReplyAudio, SpokenRepliesSwitch } from '../voice/SpeechControls.tsx'
import { MicButton, ReviewBanner, VoicePanel } from '../voice/VoiceControls.tsx'
import { useHandsFree } from '../voice/useHandsFree.ts'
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

/** Hands-free: every new assistant turn is read, a preview and its "say yes to save" included. */
function newAssistantTurns(before: AssistantConversation, after: AssistantConversation): number[] {
  const known = new Set(before.turns.map((turn) => turn.id))
  return after.turns.filter((turn) => turn.role === 'assistant' && !known.has(turn.id)).map((turn) => turn.id)
}

/** The assistant has asked something or is waiting for a yes: hands-free listens again. */
function expectsAnswer(conversation: AssistantConversation): boolean {
  return (
    conversation.step !== 'idle' ||
    conversation.pending_action !== null ||
    Boolean(conversation.pending_purchase || conversation.pending_expense)
  )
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
  // Hands-free (OFF by default, only its switch changes it): what is said is sent without a tap,
  // every reply is read aloud, and the microphone opens again when the assistant asked something.
  // Saving still needs an explicit yes, spoken or tapped.
  const [handsFreeChoice, setHandsFree] = useHandsFree()
  const handsFree = handsFreeChoice && voiceInput && voiceOutput
  const voice = useVoiceInput({
    language: languageOverride,
    autoStop: handsFree,
    onTranscript: (heard) => {
      const said = heard.text.trim()
      if (handsFree && said && said.length <= MAX_MESSAGE_CHARS) {
        void send({ text: said }).then((sent) => {
          if (sent) return
          setText(said) // the send failed: keep the words for review, as without hands-free
          setReview({ language: heard.language })
        })
        return
      }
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
  const waiting = Boolean(conversation?.pending_action || conversation?.pending_purchase || conversation?.pending_expense)
  useEffect(() => {
    endRef.current?.scrollIntoView?.({ block: 'nearest' })
  }, [turnCount, waiting])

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
        const eligible = handsFree
          ? newAssistantTurns(conversation, reply.conversation)
          : speakableTurns(conversation, reply.conversation)
        if (eligible.length) setSpeakable((ids) => [...ids, ...eligible])
        const fresh = eligible.filter((id) => !autoSpoken.current.has(id))
        if ((speakNow.current || handsFree) && fresh.length) {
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

  // Hands-free: when a reply has been read to its end and the assistant is waiting for an
  // answer, listen again. Never while something is typed, sending or already recording.
  const listenAgain = useRef(() => {})
  useEffect(() => {
    listenAgain.current = () => {
      if (!handsFree || !conversation || !expectsAnswer(conversation)) return
      if (busy || recording || voice.transcribing || text.trim() !== '') return
      voice.start()
    }
  })
  const finishedReplies = playback.finished
  useEffect(() => {
    if (finishedReplies > 0) listenAgain.current()
  }, [finishedReplies])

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

  /** An example command only fills the message box. It is never sent for the shopkeeper. */
  function fillExample(example: string) {
    setText(example)
    setReview(null)
    inputRef.current?.focus()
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
    <section className="relative isolate flex min-h-0 flex-1 flex-col" aria-label={t.assistant}>
      {/* On a phone the switches drop to their own row, so the title is never squeezed. */}
      <div className="flex flex-wrap items-center justify-between gap-2 pb-3">
        {/* Who you are talking to: the saffron microphone is the assistant everywhere in the app. */}
        <div className="flex min-w-0 items-center gap-3">
          <span aria-hidden className="flex size-11 shrink-0 items-center justify-center rounded-full bg-accent text-on-accent">
            <Mic className="size-5" />
          </span>
          <div className="min-w-0">
            <h2 className="text-xl leading-tight font-bold tracking-tight">{t.assistant}</h2>
            <p className="truncate text-xs text-muted">DukaanSaathi · {t.tagline}</p>
          </div>
        </div>
        <div className="ml-auto flex shrink-0 gap-2">
          {voiceInput && voiceOutput && (
            <HandsFreeSwitch
              enabled={handsFreeChoice}
              onChange={(on) => {
                setHandsFree(on)
                if (!on) playback.stop()
              }}
            />
          )}
          {voiceOutput && !handsFree && (
            <SpokenRepliesSwitch
              enabled={spokenReplies}
              onChange={(on) => {
                setSpokenReplies(on) // applies to the next replies; nothing already shown is read
                if (!on) playback.stop()
              }}
            />
          )}
          <Button variant="secondary" className="min-h-11 px-3 text-sm" onClick={() => void startNew()} disabled={busy}>
            <Plus aria-hidden className="size-4" />
            <span className="sr-only sm:not-sr-only">{t.chatNew}</span>
          </Button>
        </div>
      </div>

      {/* The conversation scrolls; the message box below it stays in view. */}
      <div className="-mx-4 min-h-0 flex-1 overflow-y-auto px-4 sm:-mx-6 sm:px-6">
        {/* The inner column takes its own height, so a card is never squeezed to fit the screen. */}
        <div className="flex min-h-full flex-col gap-3 pb-3">
          {conversation.turns.length === 0 ? (
            <div className="m-auto flex w-full max-w-lg flex-col gap-6 py-6">
              <div className="flex flex-col items-center gap-2 text-center">
                {/* The microphone inside faint sound rings: the assistant's mark. Still, not a live meter. */}
                <div aria-hidden className="relative flex size-44 items-center justify-center">
                  <Decor kind="rings" className="inset-0 text-brand-fg opacity-35" />
                  <span className="relative flex size-20 items-center justify-center rounded-full bg-accent text-on-accent shadow-raised">
                    <Mic className="size-8" />
                  </span>
                </div>
                <div>
                  <h3 className="text-3xl font-bold tracking-tight">{t.assistantHello}</h3>
                  <p className="mt-2 text-sm leading-relaxed text-muted">{t.chatEmpty}</p>
                </div>
              </div>
              <div className="flex flex-col gap-2">
                <p className="text-xs font-semibold tracking-wider text-muted uppercase">{t.examplesLabel}</p>
                {t.examples.map((example) => (
                  // A suggestion card: a white card that stands clear of the page, with a tinted icon
                  // badge. It lifts a little under the pointer and settles when pressed.
                  // It only fills the message box; nothing is sent.
                  <button
                    key={example}
                    type="button"
                    disabled={recording}
                    onClick={() => fillExample(example)}
                    className="group flex min-h-14 items-center gap-3 rounded-2xl border border-line-strong bg-surface px-3 py-2.5 text-left text-sm font-semibold text-ink shadow-card transition duration-150 hover:-translate-y-0.5 hover:border-brand-fg/50 hover:shadow-lift active:translate-y-0 active:scale-[0.99] active:shadow-soft disabled:pointer-events-none disabled:opacity-50"
                  >
                    <span
                      aria-hidden
                      className="flex size-9 shrink-0 items-center justify-center rounded-xl bg-brand-soft text-brand-fg transition-colors group-hover:bg-accent group-hover:text-on-accent"
                    >
                      <MessageSquareText className="size-4" />
                    </span>
                    <span className="min-w-0 flex-1">{example}</span>
                    <CornerDownLeft
                      aria-hidden
                      className="size-4 shrink-0 text-muted opacity-0 transition-opacity group-hover:opacity-100 group-focus-visible:opacity-100"
                    />
                  </button>
                ))}
                <p className="text-xs text-muted">{t.exampleHint}</p>
              </div>
            </div>
          ) : (
            <ol className="flex flex-col gap-3" data-testid="assistant-turns">
              {conversation.turns.map((turn) => (
                <li
                  key={turn.id}
                  className={`flex max-w-[88%] items-end gap-2 sm:max-w-[70%] ${
                    turn.role === 'user' ? 'self-end' : 'self-start'
                  }`}
                >
                  {turn.role === 'assistant' && (
                    <span aria-hidden className="flex size-7 shrink-0 items-center justify-center rounded-full bg-accent text-on-accent">
                      <Mic className="size-3.5" />
                    </span>
                  )}
                  <div
                    className={`min-w-0 rounded-2xl px-4 py-2.5 text-[15px] leading-relaxed whitespace-pre-line ${
                      turn.role === 'user'
                        ? 'rounded-br-md bg-brand text-on-solid'
                        : 'rounded-bl-md border border-line/80 bg-surface text-ink shadow-soft'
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
                  </div>
                </li>
              ))}
            </ol>
          )}
          {busy && (
            <p className="flex items-center gap-2 text-sm text-muted" role="status">
              <span aria-hidden className="size-2 animate-pulse rounded-full bg-accent" />
              {t.chatThinking}
            </p>
          )}

          {/* Answers and reviews keep a readable width on a wide screen. */}
          <div className="flex w-full max-w-xl flex-col gap-3 empty:hidden">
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
          </div>
          <ErrorBanner error={error} />
          <div ref={endRef} />
        </div>
      </div>

      <div className="flex flex-col gap-2 pt-2">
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
          <p role="alert" className="text-sm text-danger">
            {t.voice.tooLong(MAX_MESSAGE_CHARS)}
          </p>
        )}

        {/* One box holds the message, the microphone and Send, like a messaging app. */}
        <form
          className="flex items-center gap-1.5 rounded-2xl border border-line-strong bg-surface p-1.5 shadow-lift focus-within:border-brand-fg"
          onSubmit={(event) => void submit(event)}
        >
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
            className="min-h-12 min-w-0 flex-1 bg-transparent px-3 text-base placeholder:text-muted/70 focus-visible:outline-none"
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
          <button
            type="submit"
            className="flex size-12 shrink-0 items-center justify-center rounded-full bg-brand text-on-solid transition-colors hover:bg-brand-hover disabled:cursor-not-allowed disabled:bg-sunken disabled:text-muted"
            disabled={busy || recording || voice.transcribing || !text.trim() || text.length > MAX_MESSAGE_CHARS}
          >
            <SendHorizontal aria-hidden className="size-5" />
            <span className="sr-only">{t.chatSend}</span>
          </button>
        </form>
      </div>
    </section>
  )
}
