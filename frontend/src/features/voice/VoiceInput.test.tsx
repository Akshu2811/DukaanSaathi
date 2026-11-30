import { act, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { AssistantConversation, AssistantPendingAction } from '../../api/types.ts'
import { ChatScreen } from '../assistant/ChatScreen.tsx'
import { FakeMediaRecorder, domError, installMedia, removeMedia, type FakeStream } from '../../test/fakeMedia.ts'
import { apiError, en, mockApi, renderWithI18n } from '../../test/helpers.tsx'
import { MAX_RECORDING_MS, backendAccepts } from './useVoiceRecorder.ts'

function conversation(overrides: Partial<AssistantConversation> = {}): AssistantConversation {
  return { id: 7, language: 'en', step: 'idle', state_version: 0, turns: [], pending_action: null, offer: null, ...overrides }
}

const turn = (id: number, role: 'user' | 'assistant', text: string) => ({
  id, role, text, source: 'text', created_at: '2026-11-28T06:00:00Z',
})

const reply = (c: AssistantConversation) => ({ body: { conversation: c, transaction: null, customer_balance_paise: null, replayed: false } })

const heard = (text: string, language: 'en' | 'hi' | 'te' | null = 'en') => ({
  body: { text, language, language_probability: language ? 0.93 : null },
})

const pendingSale: AssistantPendingAction = {
  id: 5,
  kind: 'sale',
  status: 'pending',
  preview: {
    customer: { id: 1, code: 'C-0001', full_name: 'Ramesh Kumar', mobile: null },
    total_paise: 50_000, cash_paise: 20_000, credit_paise: 30_000, balance_before_paise: 0, balance_after_paise: 30_000,
  },
  evidence: {
    total: { paise: 50_000, source: 'explicit', text: 'goods for 500' },
    cash: { paise: 20_000, source: 'explicit', text: '200 cash' },
    credit: { paise: 30_000, source: 'derived', text: 'total − cash' },
  },
  expires_at: '2026-11-28T06:10:00Z',
}

let media: ReturnType<typeof installMedia>

beforeEach(() => {
  window.localStorage.clear()
  // Fake only the clock and the recording timer; promises and RTL's polling stay real.
  vi.useFakeTimers({ toFake: ['setInterval', 'clearInterval', 'Date'] })
  media = installMedia()
})

afterEach(() => {
  vi.useRealTimers()
  removeMedia()
})

function api(routes: Parameters<typeof mockApi>[0] = {}) {
  return mockApi({ 'POST /assistant/conversations': { status: 201, body: conversation() }, ...routes })
}

async function openChat(props: Partial<Parameters<typeof ChatScreen>[0]> = {}) {
  renderWithI18n(<ChatScreen voiceInput {...props} />)
  return (await screen.findByLabelText(en.chatPlaceholder)) as HTMLInputElement
}

const micButton = () => screen.getByRole('button', { name: en.voice.record }) as HTMLButtonElement
const sendButton = () => screen.getByRole('button', { name: en.chatSend }) as HTMLButtonElement
const tick = (ms: number) => act(() => vi.advanceTimersByTime(ms))

async function startRecording() {
  await userEvent.click(micButton())
  await screen.findByRole('timer')
}

async function recordFor(ms: number) {
  await startRecording()
  tick(ms)
  await userEvent.click(screen.getByRole('button', { name: en.voice.stop }))
}

const recorder = () => FakeMediaRecorder.instances[FakeMediaRecorder.instances.length - 1]
const stream = (): FakeStream => media.streams[media.streams.length - 1]

describe('voice input: recording', () => {
  it('is not shown unless the backend has speech-to-text', async () => {
    api()
    renderWithI18n(<ChatScreen />)
    await screen.findByLabelText(en.chatPlaceholder)
    expect(screen.queryByRole('button', { name: en.voice.record })).toBeNull()
  })

  it('asks for the microphone, records WebM/Opus and shows the time', async () => {
    api()
    await openChat()
    expect(media.getUserMedia).not.toHaveBeenCalled()
    await startRecording()
    expect(media.getUserMedia).toHaveBeenCalledWith({ audio: true })
    expect(recorder().mimeType).toBe('audio/webm;codecs=opus')
    expect(recorder().startCalls).toBe(1)
    expect(screen.getByRole('status').textContent).toBe(en.voice.recording)
    expect(screen.getByRole('timer').textContent).toBe('0:00 / 0:28')
    tick(5_200)
    expect(screen.getByRole('timer').textContent).toBe('0:05 / 0:28')
    expect(screen.getByRole('button', { name: en.voice.cancel })).toBeTruthy()
    expect(sendButton().disabled).toBe(true) // nothing can be sent while recording
  })

  it.each([
    [['audio/ogg;codecs=opus'], 'audio/ogg;codecs=opus'], // Firefox
    [['audio/mp4;codecs=mp4a.40.2', 'audio/mp4'], 'audio/mp4;codecs=mp4a.40.2'], // Safari
    [['audio/mp4'], 'audio/mp4'],
  ])('picks the first supported format (%j) and uploads it under its real type', async (types, expected) => {
    media = installMedia({ types })
    const calls = api({ 'POST /voice/transcriptions': heard('Ramesh 500') })
    await openChat()
    await recordFor(2_000)
    await screen.findByText(en.voice.reviewTitle)
    expect(recorder().mimeType).toBe(expected)
    const upload = calls.to('POST /voice/transcriptions')[0]
    expect(upload.headers['content-type']).toBe(expected)
    expect((upload.body as Blob).type).toBe(expected)
  })

  it('never renames a format the backend does not accept', async () => {
    FakeMediaRecorder.reportedType = 'audio/x-unknown' // the browser recorded something else
    const calls = api()
    await openChat()
    await recordFor(2_000)
    expect(await screen.findByText(en.voice.errors.unsupported_format)).toBeTruthy()
    expect(calls.to('POST /voice/transcriptions')).toHaveLength(0)
    expect(backendAccepts('audio/webm;codecs=opus') && backendAccepts('audio/mp4') && !backendAccepts('video/webm')).toBe(true)
  })

  it('stops the microphone and uploads once when Stop is pressed', async () => {
    const calls = api({ 'POST /voice/transcriptions': heard('Ramesh bought goods for 500, paid 200 cash') })
    await openChat()
    await startRecording()
    tick(3_000)
    const stop = screen.getByRole('button', { name: en.voice.stop })
    await userEvent.click(stop)
    expect(stream().tracks.every((t) => t.stopped)).toBe(true)
    await screen.findByText(en.voice.reviewTitle)
    const uploads = calls.to('POST /voice/transcriptions')
    expect(uploads).toHaveLength(1)
    expect(uploads[0].body).toBeInstanceOf(Blob)
    expect((uploads[0].body as Blob).size).toBe(4096)
    expect(uploads[0].query).toBe('') // Auto mode: no language hint
  })

  it('discards the recording on Cancel', async () => {
    const calls = api()
    const input = await openChat()
    await startRecording()
    tick(4_000)
    await userEvent.click(screen.getByRole('button', { name: en.voice.cancel }))
    expect(stream().tracks.every((t) => t.stopped)).toBe(true)
    expect(screen.queryByRole('timer')).toBeNull()
    expect(calls.to('POST /voice/transcriptions')).toHaveLength(0)
    expect(input.value).toBe('')
    expect(micButton().disabled).toBe(false) // ready to record again
  })

  it('stops by itself at 28 seconds, transcribes, and still does not send', async () => {
    const calls = api({ 'POST /voice/transcriptions': heard('Suresh paid 300 UPI') })
    const input = await openChat()
    await startRecording()
    tick(MAX_RECORDING_MS - 1_000)
    expect(recorder().state).toBe('recording')
    tick(1_200)
    expect(recorder().stopCalls).toBe(1)
    expect(stream().tracks.every((t) => t.stopped)).toBe(true)
    await waitFor(() => expect(input.value).toBe('Suresh paid 300 UPI'))
    expect(calls.to('POST /assistant/conversations/7/messages')).toHaveLength(0)
  })

  it('releases the microphone and uploads nothing when the screen goes away mid-recording', async () => {
    const calls = api()
    await openChat()
    await startRecording()
    tick(2_000)
    const { cleanup } = await import('@testing-library/react')
    cleanup() // unmount, as when navigating to another screen
    expect(stream().tracks.every((t) => t.stopped)).toBe(true)
    expect(calls.to('POST /voice/transcriptions')).toHaveLength(0)
  })

  it('cancels an upload still running when the screen goes away', async () => {
    api()
    let signal: AbortSignal | undefined
    const original = globalThis.fetch
    vi.stubGlobal('fetch', vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      if (String(input).includes('/voice/transcriptions')) {
        signal = init?.signal ?? undefined
        return new Promise<Response>(() => {}) // never answers
      }
      return original(input, init)
    }))
    await openChat()
    await recordFor(2_000)
    await screen.findByText(en.voice.transcribing)
    const { cleanup } = await import('@testing-library/react')
    cleanup()
    expect(signal?.aborted).toBe(true)
  })

  it('treats a very short or empty recording as nothing heard', async () => {
    const calls = api()
    await openChat()
    await recordFor(300)
    expect(await screen.findByText(en.voice.errors.too_short)).toBeTruthy()
    await userEvent.click(screen.getByRole('button', { name: en.voice.dismiss }))
    FakeMediaRecorder.chunks = []
    await recordFor(2_000)
    expect(await screen.findByText(en.voice.errors.empty)).toBeTruthy()
    expect(calls.to('POST /voice/transcriptions')).toHaveLength(0)
  })
})

describe('voice input: browser problems', () => {
  it.each([
    ['NotAllowedError', en.voice.errors.denied],
    ['SecurityError', en.voice.errors.denied],
    ['NotFoundError', en.voice.errors.no_microphone],
    ['NotReadableError', en.voice.errors.mic_unavailable],
  ])('explains a %s from getUserMedia', async (name, message) => {
    media = installMedia({ getUserMedia: async () => Promise.reject(domError(name)) })
    const calls = api()
    await openChat()
    await userEvent.click(micButton())
    expect(await screen.findByText(message)).toBeTruthy()
    expect(FakeMediaRecorder.instances).toHaveLength(0)
    expect(calls.to('POST /voice/transcriptions')).toHaveLength(0)
    expect(micButton().disabled).toBe(false) // typing still works, and recording can be retried
  })

  it('explains a browser without recording support', async () => {
    media = installMedia({ supported: false })
    api()
    await openChat()
    await userEvent.click(micButton())
    expect(await screen.findByText(en.voice.errors.unsupported)).toBeTruthy()
  })

  it('explains an insecure (non-https, non-localhost) page', async () => {
    media = installMedia({ secure: false })
    api()
    await openChat()
    await userEvent.click(micButton())
    expect(await screen.findByText(en.voice.errors.insecure)).toBeTruthy()
    expect(media.getUserMedia).not.toHaveBeenCalled()
  })

  it('explains when no recording format is available', async () => {
    media = installMedia({ types: ['audio/flac'] })
    api()
    await openChat()
    await userEvent.click(micButton())
    expect(await screen.findByText(en.voice.errors.unsupported_format)).toBeTruthy()
    expect(media.getUserMedia).not.toHaveBeenCalled()
  })

  it('stops the tracks if the recording is cancelled while permission is still being asked', async () => {
    let grant: (s: FakeStream) => void = () => {}
    const granted = new (await import('../../test/fakeMedia.ts')).FakeStream()
    media = installMedia({ getUserMedia: () => new Promise((resolve) => (grant = resolve)) })
    const calls = api()
    await openChat()
    await userEvent.click(micButton())
    expect(screen.getByRole('status').textContent).toBe(en.voice.starting)
    await userEvent.click(screen.getByRole('button', { name: en.voice.cancel }))
    await act(async () => grant(granted))
    expect(granted.tracks.every((t) => t.stopped)).toBe(true)
    expect(FakeMediaRecorder.instances).toHaveLength(0)
    expect(calls.to('POST /voice/transcriptions')).toHaveLength(0)
  })
})

describe('voice input: transcription', () => {
  it('sends the selected language as a hint', async () => {
    const calls = api({ 'POST /voice/transcriptions': heard('రమేష్ 500 నగదు', 'te') })
    await openChat({ languageOverride: 'te' })
    await recordFor(2_000)
    await screen.findByText(en.voice.reviewTitle)
    expect(calls.to('POST /voice/transcriptions')[0].query).toBe('?language=te')
  })

  it('shows the detected language without changing the language setting', async () => {
    api({ 'POST /voice/transcriptions': heard('रमेश ने 500 दिए', 'hi') })
    const onLanguage = vi.fn()
    const input = await openChat({ onLanguage })
    onLanguage.mockClear()
    await recordFor(2_000)
    await waitFor(() => expect(input.value).toBe('रमेश ने 500 दिए'))
    expect(screen.getByText(en.voice.heardIn('hi'))).toBeTruthy()
    expect(onLanguage).not.toHaveBeenCalled() // only the conversation's language drives the app
  })

  it.each([
    [413, 'AUDIO_TOO_LARGE', en.voice.errors.too_large],
    [415, 'AUDIO_FORMAT_UNSUPPORTED', en.voice.errors.unsupported_format],
    [422, 'AUDIO_EMPTY', en.voice.errors.empty],
    [422, 'NOTHING_HEARD', en.voice.errors.empty],
    [422, 'AUDIO_REJECTED', en.voice.errors.not_understood],
    [422, 'AUDIO_MALFORMED', en.voice.errors.not_understood],
    [400, 'AUDIO_INCOMPLETE', en.voice.errors.not_understood],
    [429, 'VOICE_RATE_LIMITED', en.voice.errors.rate_limited],
    [503, 'VOICE_UNAVAILABLE', en.voice.errors.unavailable],
    [500, 'UNKNOWN', en.voice.errors.unavailable],
  ])('explains HTTP %i %s without touching the composer', async (status, code, message) => {
    const calls = api({ 'POST /voice/transcriptions': apiError(status, code, { reason: 'timeout' }) })
    const input = await openChat()
    await recordFor(2_000)
    expect(await screen.findByText(message)).toBeTruthy()
    expect(screen.queryByText(code)).toBeNull() // no raw codes or provider details
    expect(input.value).toBe('')
    expect(screen.queryByText(en.voice.reviewTitle)).toBeNull()
    expect(calls.to('POST /assistant/conversations/7/messages')).toHaveLength(0)
  })

  it('explains a network failure during upload', async () => {
    api()
    const original = globalThis.fetch
    vi.stubGlobal('fetch', vi.fn(async (input: RequestInfo | URL, init?: RequestInit) =>
      String(input).includes('/voice/transcriptions') ? Promise.reject(new TypeError('Failed to fetch')) : original(input, init)))
    await openChat()
    await recordFor(2_000)
    expect(await screen.findByText(en.voice.errors.network)).toBeTruthy()
  })

  it('treats an empty transcript as nothing heard', async () => {
    api({ 'POST /voice/transcriptions': heard('   ') })
    const input = await openChat()
    await recordFor(2_000)
    expect(await screen.findByText(en.voice.errors.empty)).toBeTruthy()
    expect(input.value).toBe('')
  })

  it('uploads once, and blocks the mic and Send while transcribing', async () => {
    api()
    let finish: (r: Response) => void = () => {}
    const uploads: unknown[] = []
    const original = globalThis.fetch
    vi.stubGlobal('fetch', vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      if (!String(input).includes('/voice/transcriptions')) return original(input, init)
      uploads.push(init?.body)
      return new Promise<Response>((resolve) => (finish = resolve))
    }))
    const input = await openChat()
    await startRecording()
    tick(2_000)
    const stop = screen.getByRole('button', { name: en.voice.stop })
    await userEvent.dblClick(stop)
    await screen.findByText(en.voice.transcribing)
    expect(uploads).toHaveLength(1)
    expect(micButton().disabled).toBe(true)
    expect(sendButton().disabled).toBe(true)
    await act(async () => finish(new Response(JSON.stringify({ text: 'Ravi 200', language: 'en', language_probability: 0.9 }))))
    await waitFor(() => expect(input.value).toBe('Ravi 200'))
    expect(uploads).toHaveLength(1)
  })
})

describe('voice input: review and send', () => {
  it('puts the transcript in the composer for review and never sends it by itself', async () => {
    const calls = api({ 'POST /voice/transcriptions': heard('Ramesh bought goods for 500, paid 200 cash') })
    const input = await openChat()
    await recordFor(2_000)
    await waitFor(() => expect(input.value).toBe('Ramesh bought goods for 500, paid 200 cash'))
    expect(screen.getByText(en.voice.reviewTitle)).toBeTruthy()
    expect(document.activeElement).toBe(input) // ready to correct
    expect(micButton().disabled).toBe(true) // one message at a time
    tick(60_000)
    await new Promise((resolve) => setTimeout(resolve, 50))
    expect(calls.to('POST /assistant/conversations/7/messages')).toHaveLength(0)
  })

  it('sends the edited text, through the normal chat request, only on Send', async () => {
    const withPreview = conversation({
      step: 'awaiting_confirmation',
      turns: [turn(1, 'user', 'Ramesh bought goods for 500, paid 200 cash'), turn(2, 'assistant', 'Please check this sale')],
      pending_action: pendingSale,
    })
    const calls = api({
      'POST /voice/transcriptions': heard('Ramesh bought goods for 5000, paid 200 cash'),
      'POST /assistant/conversations/7/messages': reply(withPreview),
    })
    const input = await openChat({ languageOverride: 'en' })
    await recordFor(2_000)
    await waitFor(() => expect(input.value).toContain('5000'))
    await userEvent.clear(input)
    await userEvent.type(input, 'Ramesh bought goods for 500, paid 200 cash') // corrected amount
    expect(calls.to('POST /assistant/conversations/7/messages')).toHaveLength(0)
    await userEvent.click(sendButton())
    const sent = calls.to('POST /assistant/conversations/7/messages')
    expect(sent).toHaveLength(1)
    // Exactly a typed message: the chat API has no voice field, so none is invented.
    expect(sent[0].body).toEqual({ text: 'Ramesh bought goods for 500, paid 200 cash', language_override: 'en' })
    await waitFor(() => expect(input.value).toBe(''))
    expect(screen.queryByText(en.voice.reviewTitle)).toBeNull()
    // The usual confirmation still decides: nothing is confirmed by voice.
    expect(await screen.findByTestId('assistant-preview')).toBeTruthy()
    expect(calls.to('POST /assistant/actions/5/confirm')).toHaveLength(0)
  })

  it('keeps the edited text when sending fails, so it can be retried', async () => {
    let fail = true
    const calls = api({
      'POST /voice/transcriptions': heard('Suresh paid 300'),
      'POST /assistant/conversations/7/messages': () =>
        fail ? apiError(500, 'UNKNOWN') : reply(conversation({ turns: [turn(1, 'user', 'Suresh paid 300 UPI')] })),
    })
    const input = await openChat()
    await recordFor(2_000)
    await waitFor(() => expect(input.value).toBe('Suresh paid 300'))
    await userEvent.type(input, ' UPI')
    await userEvent.click(sendButton())
    expect(await screen.findByText(en.errors.UNKNOWN)).toBeTruthy()
    expect(input.value).toBe('Suresh paid 300 UPI') // nothing lost
    expect(screen.getByText(en.voice.reviewTitle)).toBeTruthy()
    fail = false
    await userEvent.click(sendButton())
    await waitFor(() => expect(input.value).toBe(''))
    expect(calls.to('POST /assistant/conversations/7/messages').map((c) => c.body)).toEqual([
      { text: 'Suresh paid 300 UPI' },
      { text: 'Suresh paid 300 UPI' },
    ])
  })

  it('discards the transcript without sending anything', async () => {
    const calls = api({ 'POST /voice/transcriptions': heard('Ramesh 500') })
    const input = await openChat()
    await recordFor(2_000)
    await waitFor(() => expect(input.value).toBe('Ramesh 500'))
    await userEvent.click(screen.getByRole('button', { name: en.voice.discard }))
    expect(input.value).toBe('')
    expect(screen.queryByText(en.voice.reviewTitle)).toBeNull()
    expect(micButton().disabled).toBe(false)
    expect(calls.to('POST /assistant/conversations/7/messages')).toHaveLength(0)
  })

  it('keeps typed messages exactly as before', async () => {
    const calls = api({ 'POST /assistant/conversations/7/messages': reply(conversation()) })
    const input = await openChat()
    await userEvent.type(input, 'Ravi paid 100 cash')
    expect(micButton().disabled).toBe(true) // the composer holds a message
    await userEvent.click(sendButton())
    expect(input.value).toBe('') // cleared at once, as before
    expect(calls.to('POST /assistant/conversations/7/messages')[0].body).toEqual({ text: 'Ravi paid 100 cash' })
    expect(calls.to('POST /voice/transcriptions')).toHaveLength(0)
    expect(media.getUserMedia).not.toHaveBeenCalled()
  })

  it('refuses to send a transcript longer than the chat allows, without cutting it', async () => {
    const long = 'Ramesh paid 100 cash '.repeat(30).trim() // > 500 characters
    const calls = api({ 'POST /voice/transcriptions': heard(long) })
    const input = await openChat()
    await recordFor(2_000)
    await waitFor(() => expect(input.value).toBe(long))
    expect(screen.getByText(en.voice.tooLong(500))).toBeTruthy()
    expect(sendButton().disabled).toBe(true)
    expect(calls.to('POST /assistant/conversations/7/messages')).toHaveLength(0)
  })

  it('uses no browser speech recognition and plays no audio', async () => {
    const recognition = vi.fn()
    const speak = vi.fn()
    vi.stubGlobal('SpeechRecognition', recognition)
    vi.stubGlobal('webkitSpeechRecognition', recognition)
    vi.stubGlobal('speechSynthesis', { speak, cancel: vi.fn() })
    const play = vi.spyOn(HTMLMediaElement.prototype, 'play').mockResolvedValue()
    const calls = api({
      'POST /voice/transcriptions': heard('Ramesh 500'),
      'POST /assistant/conversations/7/messages': reply(conversation({ turns: [turn(1, 'user', 'Ramesh 500'), turn(2, 'assistant', 'OK')] })),
    })
    const input = await openChat()
    await recordFor(2_000)
    await waitFor(() => expect(input.value).toBe('Ramesh 500'))
    await userEvent.click(sendButton())
    await screen.findByText('OK')
    expect(recognition).not.toHaveBeenCalled()
    expect(speak).not.toHaveBeenCalled()
    expect(play).not.toHaveBeenCalled()
    expect(calls.to('POST /voice/speech')).toHaveLength(0) // spoken replies are 2E-4
  })
})
