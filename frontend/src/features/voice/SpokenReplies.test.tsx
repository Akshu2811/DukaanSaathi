import { act, cleanup, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { AssistantConversation, AssistantPendingAction } from '../../api/types.ts'
import { ChatScreen } from '../assistant/ChatScreen.tsx'
import { installMedia, removeMedia } from '../../test/fakeMedia.ts'
import { apiError, en, mockApi, renderWithI18n } from '../../test/helpers.tsx'
import { SPOKEN_REPLIES_KEY } from './useSpokenReplies.ts'
import { MAX_CACHED_REPLIES } from './useVoicePlayback.ts'

// --- Fakes ------------------------------------------------------------------------------------

class FakeAudio {
  static instances: FakeAudio[] = []
  static refuse: 'autoplay' | 'broken' | null = null
  src = ''
  preload = ''
  paused = true
  currentTime = 0
  playCalls: string[] = []
  pauseCalls = 0
  private listeners: Record<string, Array<() => void>> = {}

  constructor() {
    FakeAudio.instances.push(this)
  }

  addEventListener(type: string, listener: () => void) {
    ;(this.listeners[type] ??= []).push(listener)
  }

  removeEventListener(type: string, listener: () => void) {
    this.listeners[type] = (this.listeners[type] ?? []).filter((l) => l !== listener)
  }

  getAttribute(name: string) {
    return name === 'src' && this.src ? this.src : null
  }

  removeAttribute(name: string) {
    if (name === 'src') this.src = ''
  }

  load() {}

  play(): Promise<void> {
    this.playCalls.push(this.src)
    const refuse = FakeAudio.refuse
    if (refuse === 'autoplay') {
      FakeAudio.refuse = null // the next (user) attempt is allowed
      return Promise.reject(new DOMException('play() needs a user gesture', 'NotAllowedError'))
    }
    if (refuse === 'broken') return Promise.reject(new DOMException('bad audio', 'NotSupportedError'))
    this.paused = false
    return Promise.resolve()
  }

  pause() {
    this.pauseCalls += 1
    this.paused = true
  }

  emit(type: string) {
    ;(this.listeners[type] ?? []).forEach((listener) => listener())
  }
}

const player = () => FakeAudio.instances[0]
const MP3 = () => new Blob([new Uint8Array([0x49, 0x44, 0x33, 4, 0, 0, 0xff, 0xfb])], { type: 'audio/mpeg' })
let created: string[] = []
let revoked: string[] = []

beforeEach(() => {
  window.localStorage.clear()
  FakeAudio.instances = []
  FakeAudio.refuse = null
  created = []
  revoked = []
  vi.stubGlobal('Audio', FakeAudio)
  Object.defineProperty(URL, 'createObjectURL', {
    configurable: true,
    value: vi.fn((blob: Blob) => {
      const url = `blob:reply-${created.length + 1}-${blob.type}`
      created.push(url)
      return url
    }),
  })
  Object.defineProperty(URL, 'revokeObjectURL', { configurable: true, value: vi.fn((url: string) => revoked.push(url)) })
})

afterEach(() => {
  cleanup() // unmount first: it releases the object URLs through the fakes below
  Object.defineProperty(URL, 'createObjectURL', { configurable: true, value: undefined })
  Object.defineProperty(URL, 'revokeObjectURL', { configurable: true, value: undefined })
})

// --- Conversations ----------------------------------------------------------------------------

function conversation(overrides: Partial<AssistantConversation> = {}): AssistantConversation {
  return { id: 7, language: 'en', step: 'idle', state_version: 0, turns: [], pending_action: null, offer: null, ...overrides }
}

const turn = (id: number, role: 'user' | 'assistant', text: string) => ({ id, role, text, source: 'text', created_at: '2026-11-28T06:00:00Z' })
const reply = (c: AssistantConversation) => ({ body: { conversation: c, transaction: null, customer_balance_paise: null, replayed: false } })

const balanceAnswer = conversation({ turns: [turn(1, 'user', 'How much does Ramesh owe?'), turn(2, 'assistant', 'Ramesh Kumar (C-0001) owes you ₹300.')] })

const pendingSale: AssistantPendingAction = {
  id: 5,
  kind: 'sale',
  status: 'pending',
  preview: { customer: { id: 1, code: 'C-0001', full_name: 'Ramesh Kumar', mobile: null }, total_paise: 50_000, cash_paise: 20_000, credit_paise: 30_000, balance_before_paise: 0, balance_after_paise: 30_000 },
  evidence: {
    total: { paise: 50_000, source: 'explicit', text: 'goods for 500' },
    cash: { paise: 20_000, source: 'explicit', text: '200 cash' },
    credit: { paise: 30_000, source: 'derived', text: 'total − cash' },
  },
  expires_at: '2026-11-28T06:10:00Z',
}

/** A message route answering with each conversation in turn. */
function scripted(...answers: AssistantConversation[]) {
  let next = 0
  return () => reply(answers[Math.min(next++, answers.length - 1)])
}

function api(routes: Parameters<typeof mockApi>[0] = {}) {
  return mockApi({
    'POST /assistant/conversations': { status: 201, body: conversation() },
    'GET /assistant/conversations/7': { body: conversation() }, // a remount reopens it
    'POST /voice/speech': () => ({ body: null, blob: MP3() }),
    ...routes,
  })
}

async function openChat(props: Partial<Parameters<typeof ChatScreen>[0]> = {}) {
  renderWithI18n(<ChatScreen voiceOutput {...props} />)
  return (await screen.findByLabelText(en.chatPlaceholder)) as HTMLInputElement
}

async function say(text: string) {
  await userEvent.type(screen.getByLabelText(en.chatPlaceholder), text)
  await userEvent.click(screen.getByRole('button', { name: en.chatSend }))
}

const toggle = () => screen.getByRole('switch', { name: new RegExp(en.speech.switchLabel) })
const controls = (turnId: number) => screen.queryByTestId(`reply-audio-${turnId}`)
const speechRequests = (calls: ReturnType<typeof api>) => calls.to('POST /voice/speech').map((c) => c.body)

// --- Preference -------------------------------------------------------------------------------

describe('spoken replies preference', () => {
  it('is OFF by default: replies stay text and nothing is requested', async () => {
    const calls = api({ 'POST /assistant/conversations/7/messages': reply(balanceAnswer) })
    await openChat()
    expect(toggle().getAttribute('aria-checked')).toBe('false')
    await say('How much does Ramesh owe?')
    await screen.findByText(/owes you/)
    expect(speechRequests(calls)).toEqual([])
    expect(FakeAudio.instances).toHaveLength(0)
    expect(controls(2)).toBeTruthy() // manual Play is still offered for an eligible reply
  })

  it('is changed only by the switch, and remembered on this browser', async () => {
    api()
    await openChat()
    await userEvent.click(toggle())
    expect(toggle().getAttribute('aria-checked')).toBe('true')
    expect(window.localStorage.getItem(SPOKEN_REPLIES_KEY)).toBe('on')
    cleanup()
    await openChat()
    expect(toggle().getAttribute('aria-checked')).toBe('true') // after a reload
    await userEvent.click(toggle())
    expect(window.localStorage.getItem(SPOKEN_REPLIES_KEY)).toBe('off')
  })

  it.each(['yes', 'true', '1', 'ON', ''])('treats a stored %j as OFF', async (stored) => {
    window.localStorage.setItem(SPOKEN_REPLIES_KEY, stored)
    api()
    await openChat()
    expect(toggle().getAttribute('aria-checked')).toBe('false')
  })

  it('works, OFF, when storage is blocked', async () => {
    vi.spyOn(Storage.prototype, 'getItem').mockImplementation(() => {
      throw new DOMException('blocked', 'SecurityError')
    })
    vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => {
      throw new DOMException('blocked', 'SecurityError')
    })
    api()
    await openChat()
    expect(toggle().getAttribute('aria-checked')).toBe('false')
    await userEvent.click(toggle())
    expect(toggle().getAttribute('aria-checked')).toBe('true') // still works for this page view
  })

  it('is not shown without a text-to-speech provider', async () => {
    api({ 'POST /assistant/conversations/7/messages': reply(balanceAnswer) })
    renderWithI18n(<ChatScreen />)
    await screen.findByLabelText(en.chatPlaceholder)
    expect(screen.queryByRole('switch')).toBeNull()
    await say('How much does Ramesh owe?')
    await screen.findByText(/owes you/)
    expect(controls(2)).toBeNull()
  })

  it('is never turned on by using the microphone', async () => {
    vi.useFakeTimers({ toFake: ['setInterval', 'clearInterval', 'Date'] })
    installMedia()
    try {
      const calls = api({ 'POST /voice/transcriptions': { body: { text: 'Ramesh 500', language: 'en', language_probability: 0.9 } } })
      const input = await openChat({ voiceInput: true })
      await userEvent.click(screen.getByRole('button', { name: en.voice.record }))
      await screen.findByRole('timer')
      act(() => vi.advanceTimersByTime(2_000))
      await userEvent.click(screen.getByRole('button', { name: en.voice.stop }))
      await waitFor(() => expect(input.value).toBe('Ramesh 500'))
      expect(toggle().getAttribute('aria-checked')).toBe('false')
      expect(window.localStorage.getItem(SPOKEN_REPLIES_KEY)).toBe('off')
      expect(speechRequests(calls)).toEqual([])
    } finally {
      vi.useRealTimers()
      removeMedia()
    }
  })
})

// --- Manual playback --------------------------------------------------------------------------

describe('playing a reply', () => {
  it('sends only the turn id, plays the MP3 and reuses it for Replay', async () => {
    const calls = api({ 'POST /assistant/conversations/7/messages': reply(balanceAnswer) })
    await openChat()
    await say('How much does Ramesh owe?')
    await userEvent.click(within(controls(2)!).getByRole('button', { name: en.speech.play }))
    expect(await screen.findByText(en.speech.playing)).toBeTruthy()
    expect(speechRequests(calls)).toEqual([{ turn_id: 2 }]) // never any text
    expect(calls.to('POST /voice/speech')[0].headers['content-type']).toBe('application/json')
    expect(created).toEqual(['blob:reply-1-audio/mpeg'])
    expect(player().playCalls).toEqual(['blob:reply-1-audio/mpeg'])

    act(() => player().emit('ended'))
    const replay = await within(controls(2)!).findByRole('button', { name: en.speech.replay })
    await userEvent.click(replay)
    expect(await screen.findByText(en.speech.playing)).toBeTruthy()
    expect(speechRequests(calls)).toHaveLength(1) // Replay reuses the audio
    expect(player().playCalls).toHaveLength(2)
  })

  it('stops immediately during playback, without touching the conversation', async () => {
    const calls = api({ 'POST /assistant/conversations/7/messages': reply(balanceAnswer) })
    await openChat()
    await say('How much does Ramesh owe?')
    await userEvent.click(within(controls(2)!).getByRole('button', { name: en.speech.play }))
    await screen.findByText(en.speech.playing)
    await userEvent.click(within(controls(2)!).getByRole('button', { name: en.speech.stop }))
    expect(player().paused).toBe(true)
    expect(screen.queryByText(en.speech.playing)).toBeNull()
    expect(screen.getByText(/owes you ₹300/)).toBeTruthy() // the reply text is unchanged
    expect(calls.calls.filter((c) => c.path.includes('/actions/'))).toEqual([])
  })

  it('stops while loading: the request is cancelled and nothing plays later', async () => {
    api({ 'POST /assistant/conversations/7/messages': reply(balanceAnswer) })
    let answer: (r: Response) => void = () => {}
    let signal: AbortSignal | undefined
    const original = globalThis.fetch
    vi.stubGlobal('fetch', vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      if (!String(input).endsWith('/voice/speech')) return original(input, init)
      signal = init?.signal ?? undefined
      return new Promise<Response>((resolve) => (answer = resolve))
    }))
    await openChat()
    await say('How much does Ramesh owe?')
    await userEvent.click(within(controls(2)!).getByRole('button', { name: en.speech.play }))
    expect(await screen.findByText(en.speech.loading)).toBeTruthy()
    await userEvent.click(within(controls(2)!).getByRole('button', { name: en.speech.stop }))
    expect(signal?.aborted).toBe(true)
    await act(async () => answer(new Response(MP3(), { headers: { 'Content-Type': 'audio/mpeg' } })))
    expect(FakeAudio.instances.flatMap((a) => a.playCalls)).toEqual([])
    expect(screen.queryByText(en.speech.loading)).toBeNull()
  })

  it('never requests the same reply twice at once', async () => {
    api({ 'POST /assistant/conversations/7/messages': reply(balanceAnswer) })
    let answer: (r: Response) => void = () => {}
    let requests = 0
    const original = globalThis.fetch
    vi.stubGlobal('fetch', vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      if (!String(input).endsWith('/voice/speech')) return original(input, init)
      requests += 1
      return new Promise<Response>((resolve) => (answer = resolve))
    }))
    await openChat()
    await say('How much does Ramesh owe?')
    const play = within(controls(2)!).getByRole('button', { name: en.speech.play })
    await userEvent.dblClick(play)
    expect(requests).toBe(1)
    await act(async () => answer(new Response(MP3(), { headers: { 'Content-Type': 'audio/mpeg' } })))
    expect(await screen.findByText(en.speech.playing)).toBeTruthy()
    expect(requests).toBe(1)
  })

  it('stops the previous reply when another one starts', async () => {
    const second = conversation({ turns: [...balanceAnswer.turns, turn(3, 'user', 'and Suresh?'), turn(4, 'assistant', 'Suresh Rao (C-0002) owes you ₹50.')] })
    api({ 'POST /assistant/conversations/7/messages': scripted(balanceAnswer, second) })
    await openChat()
    await say('How much does Ramesh owe?')
    await say('and Suresh?')
    await userEvent.click(within(controls(2)!).getByRole('button', { name: en.speech.play }))
    await within(controls(2)!).findByText(en.speech.playing)
    const pausesBefore = player().pauseCalls
    await userEvent.click(within(controls(4)!).getByRole('button', { name: en.speech.play }))
    await within(controls(4)!).findByText(en.speech.playing)
    expect(player().pauseCalls).toBeGreaterThan(pausesBefore)
    expect(within(controls(2)!).queryByText(en.speech.playing)).toBeNull() // only one plays
    expect(FakeAudio.instances).toHaveLength(1) // one shared element, never overlapping
  })

  it.each([
    [apiError(503, 'VOICE_UNAVAILABLE', { reason: 'timeout' }), en.speech.errors.unavailable],
    [apiError(429, 'VOICE_RATE_LIMITED', { retry_after_seconds: 30 }), en.speech.errors.rate_limited],
    [apiError(404, 'TURN_NOT_FOUND'), en.speech.errors.cannot_play],
    [apiError(422, 'TURN_NOT_SPEAKABLE'), en.speech.errors.cannot_play],
    [apiError(422, 'NOTHING_TO_SPEAK'), en.speech.errors.cannot_play],
    [apiError(500, 'UNKNOWN'), en.speech.errors.failed],
    [{ body: { not: 'audio' } }, en.speech.errors.cannot_play], // 200 but JSON, not MP3
    [{ body: null, blob: new Blob([], { type: 'audio/mpeg' }) }, en.speech.errors.cannot_play], // empty audio
  ])('explains a failed request and keeps the text (%#)', async (speech, message) => {
    const calls = api({ 'POST /assistant/conversations/7/messages': reply(balanceAnswer), 'POST /voice/speech': speech })
    await openChat()
    await say('How much does Ramesh owe?')
    await userEvent.click(within(controls(2)!).getByRole('button', { name: en.speech.play }))
    expect(await within(controls(2)!).findByText(message)).toBeTruthy()
    expect(screen.getByText(/owes you ₹300/)).toBeTruthy()
    expect(FakeAudio.instances.flatMap((a) => a.playCalls)).toEqual([])
    expect(calls.to('POST /voice/speech')).toHaveLength(1) // no automatic retry
    expect(within(controls(2)!).getByRole('button', { name: en.speech.play })).toBeTruthy() // the user may retry
  })

  it('explains a network failure', async () => {
    api({ 'POST /assistant/conversations/7/messages': reply(balanceAnswer) })
    const original = globalThis.fetch
    vi.stubGlobal('fetch', vi.fn(async (input: RequestInfo | URL, init?: RequestInit) =>
      String(input).endsWith('/voice/speech') ? Promise.reject(new TypeError('offline')) : original(input, init)))
    await openChat()
    await say('How much does Ramesh owe?')
    await userEvent.click(within(controls(2)!).getByRole('button', { name: en.speech.play }))
    expect(await screen.findByText(en.speech.errors.network)).toBeTruthy()
  })

  it('handles audio the browser cannot decode', async () => {
    api({ 'POST /assistant/conversations/7/messages': reply(balanceAnswer) })
    await openChat()
    await say('How much does Ramesh owe?')
    FakeAudio.refuse = 'broken'
    await userEvent.click(within(controls(2)!).getByRole('button', { name: en.speech.play }))
    expect(await screen.findByText(en.speech.errors.cannot_play)).toBeTruthy()
    FakeAudio.refuse = null
    await userEvent.click(within(controls(2)!).getByRole('button', { name: en.speech.replay }))
    await screen.findByText(en.speech.playing)
    act(() => player().emit('error')) // a decoding error during playback
    expect(await screen.findByText(en.speech.errors.cannot_play)).toBeTruthy()
  })

  it('releases the audio and every object URL on unmount', async () => {
    api({ 'POST /assistant/conversations/7/messages': reply(balanceAnswer) })
    await openChat()
    await say('How much does Ramesh owe?')
    await userEvent.click(within(controls(2)!).getByRole('button', { name: en.speech.play }))
    await screen.findByText(en.speech.playing)
    cleanup()
    expect(player().paused).toBe(true)
    expect(player().src).toBe('')
    expect(revoked).toEqual(created)
  })

  it(`keeps at most ${MAX_CACHED_REPLIES} replies' audio and releases the oldest`, async () => {
    const turns = [turn(1, 'user', 'q')]
    const answers: AssistantConversation[] = []
    for (let i = 0; i < MAX_CACHED_REPLIES + 1; i++) {
      turns.push(turn(10 + i, 'assistant', `answer ${i}`))
      answers.push(conversation({ turns: [...turns] }))
    }
    api({ 'POST /assistant/conversations/7/messages': scripted(...answers) })
    await openChat()
    for (let i = 0; i < answers.length; i++) {
      await say(`q${i}`)
      await userEvent.click(within(await screen.findByTestId(`reply-audio-${10 + i}`)).getByRole('button', { name: en.speech.play }))
      await within(controls(10 + i)!).findByText(en.speech.playing)
    }
    expect(created).toHaveLength(MAX_CACHED_REPLIES + 1)
    expect(revoked).toEqual([created[0]]) // only the oldest was released
  })
})

// --- Automatic playback -----------------------------------------------------------------------

describe('automatic playback (spoken replies ON)', () => {
  beforeEach(() => window.localStorage.setItem(SPOKEN_REPLIES_KEY, 'on'))

  it('speaks a new eligible reply once, and never the user message', async () => {
    const second = conversation({ turns: [...balanceAnswer.turns, turn(3, 'user', 'thanks'), turn(4, 'assistant', 'You are welcome.')] })
    const calls = api({ 'POST /assistant/conversations/7/messages': scripted(balanceAnswer, second) })
    await openChat()
    await say('How much does Ramesh owe?')
    await waitFor(() => expect(speechRequests(calls)).toEqual([{ turn_id: 2 }]))
    expect(await screen.findByText(en.speech.playing)).toBeTruthy()
    await say('thanks')
    await waitFor(() => expect(speechRequests(calls)).toEqual([{ turn_id: 2 }, { turn_id: 4 }])) // 2 not again
  })

  it('reads the replies of one answer in order', async () => {
    const twoReplies = conversation({ turns: [turn(1, 'user', 'xyz'), turn(2, 'assistant', "Sorry, I didn't understand that."), turn(3, 'assistant', 'Who is the customer?')] })
    const calls = api({ 'POST /assistant/conversations/7/messages': reply(twoReplies) })
    await openChat()
    await say('xyz')
    await waitFor(() => expect(speechRequests(calls)).toEqual([{ turn_id: 2 }]))
    await screen.findByText(en.speech.playing)
    act(() => player().emit('ended'))
    await waitFor(() => expect(speechRequests(calls)).toEqual([{ turn_id: 2 }, { turn_id: 3 }]))
  })

  it('does not read the history of a reopened conversation', async () => {
    window.localStorage.setItem('dukaansaathi.conversation', '7')
    const calls = api({ 'GET /assistant/conversations/7': { body: balanceAnswer } })
    await openChat()
    await screen.findByText(/owes you/)
    await new Promise((resolve) => setTimeout(resolve, 30))
    expect(speechRequests(calls)).toEqual([])
    expect(controls(2)).toBeNull() // old turns are not classified, so no controls either
  })

  it('never speaks a preview waiting for confirmation, and confirmation stays explicit', async () => {
    const withPreview = conversation({
      step: 'awaiting_confirmation',
      turns: [turn(1, 'user', 'Ramesh bought goods for 500, paid 200 cash'), turn(2, 'assistant', 'Please check this sale: …')],
      pending_action: pendingSale,
    })
    const reask = conversation({ ...withPreview, turns: [...withPreview.turns, turn(3, 'user', 'hmm'), turn(4, 'assistant', 'Say "yes" to save this sale or "no" to cancel it.')] })
    const saved = conversation({ turns: [...reask.turns, turn(5, 'user', '[Confirm]'), turn(6, 'assistant', 'Saved. Ramesh now owes ₹300.')] })
    const calls = api({
      'POST /assistant/conversations/7/messages': scripted(withPreview, reask),
      'POST /assistant/actions/5/confirm': reply(saved),
    })
    await openChat()
    await say('Ramesh bought goods for 500, paid 200 cash')
    await screen.findByTestId('assistant-preview')
    await say('hmm')
    await screen.findByText(/Say "yes" to save/)
    await new Promise((resolve) => setTimeout(resolve, 30))
    expect(speechRequests(calls)).toEqual([]) // neither the preview nor its prompt
    expect(controls(2)).toBeNull()
    expect(controls(4)).toBeNull()
    expect(calls.to('POST /assistant/actions/5/confirm')).toHaveLength(0) // speech never confirms

    await userEvent.click(screen.getByRole('button', { name: en.confirm })) // the shopkeeper's own tap
    expect(calls.to('POST /assistant/actions/5/confirm')).toHaveLength(1)
    await waitFor(() => expect(speechRequests(calls)).toEqual([{ turn_id: 6 }])) // the outcome is read
  })

  it('offers Play when the browser blocks autoplay, without retrying', async () => {
    FakeAudio.refuse = 'autoplay'
    const calls = api({ 'POST /assistant/conversations/7/messages': reply(balanceAnswer) })
    await openChat()
    await say('How much does Ramesh owe?')
    expect(await screen.findByText(en.speech.blocked)).toBeTruthy()
    await new Promise((resolve) => setTimeout(resolve, 30))
    expect(player().playCalls).toHaveLength(1) // not retried
    await userEvent.click(within(controls(2)!).getByRole('button', { name: en.speech.replay }))
    expect(await screen.findByText(en.speech.playing)).toBeTruthy()
    expect(speechRequests(calls)).toHaveLength(1) // the user's tap plays the audio already fetched
  })

  it('stops the previous reply when a new answer arrives', async () => {
    const second = conversation({ turns: [...balanceAnswer.turns, turn(3, 'user', 'and Suresh?'), turn(4, 'assistant', 'Suresh owes you ₹50.')] })
    api({ 'POST /assistant/conversations/7/messages': scripted(balanceAnswer, second) })
    await openChat()
    await say('How much does Ramesh owe?')
    await within(controls(2)!).findByText(en.speech.playing)
    const pauses = player().pauseCalls
    await say('and Suresh?')
    await within(await screen.findByTestId('reply-audio-4')).findByText(en.speech.playing)
    expect(player().pauseCalls).toBeGreaterThan(pauses)
    expect(within(controls(2)!).queryByText(en.speech.playing)).toBeNull()
  })

  it('turning the switch ON does not read a reply that is already on screen', async () => {
    window.localStorage.setItem(SPOKEN_REPLIES_KEY, 'off')
    const calls = api({ 'POST /assistant/conversations/7/messages': reply(balanceAnswer) })
    await openChat()
    await say('How much does Ramesh owe?')
    await screen.findByText(/owes you/)
    await userEvent.click(toggle())
    await new Promise((resolve) => setTimeout(resolve, 30))
    expect(speechRequests(calls)).toEqual([])
  })

  it('a speech failure changes nothing in the conversation or the ledger', async () => {
    const speech = vi.fn()
    vi.stubGlobal('speechSynthesis', { speak: speech, cancel: vi.fn() })
    const calls = api({
      'POST /assistant/conversations/7/messages': reply(balanceAnswer),
      'POST /voice/speech': apiError(503, 'VOICE_UNAVAILABLE', { reason: 'quota' }),
    })
    await openChat()
    await say('How much does Ramesh owe?')
    expect(await screen.findByText(en.speech.errors.unavailable)).toBeTruthy()
    expect(screen.getByText(/owes you ₹300/)).toBeTruthy()
    const others = calls.calls.filter((c) => !['/assistant/conversations', '/assistant/conversations/7/messages', '/voice/speech'].includes(c.path))
    expect(others).toEqual([]) // no confirm, cancel or ledger calls
    expect(speech).not.toHaveBeenCalled() // no browser speech synthesis
  })
})
