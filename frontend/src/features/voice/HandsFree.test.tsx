import { act, cleanup, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { AssistantConversation, AssistantPendingAction } from '../../api/types.ts'
import { ChatScreen } from '../assistant/ChatScreen.tsx'
import { FakeMediaRecorder, installMedia, removeMedia } from '../../test/fakeMedia.ts'
import { en, mockApi, renderWithI18n } from '../../test/helpers.tsx'
import { HANDS_FREE_KEY } from './useHandsFree.ts'
import {
  GIVE_UP_WITHOUT_SPEECH_MS,
  SILENCE_AFTER_SPEECH_MS,
  SPEECH_LEVEL,
  createSilenceWatch,
  loudness,
} from './useVoiceRecorder.ts'

// Hands-free: speak, hear the preview, say yes. OFF by default; saving still needs a yes.

class FakeAudio {
  static instances: FakeAudio[] = []
  src = ''
  preload = ''
  currentTime = 0
  private listeners: Record<string, Array<() => void>> = {}
  constructor() {
    FakeAudio.instances.push(this)
  }
  addEventListener(type: string, listener: () => void) {
    ;(this.listeners[type] ??= []).push(listener)
  }
  getAttribute(name: string) {
    return name === 'src' && this.src ? this.src : null
  }
  removeAttribute() {
    this.src = ''
  }
  load() {}
  play() {
    return Promise.resolve()
  }
  pause() {}
  emit(type: string) {
    ;(this.listeners[type] ?? []).forEach((listener) => listener())
  }
}

const MP3 = () => new Blob([new Uint8Array([0x49, 0x44, 0x33, 4])], { type: 'audio/mpeg' })
const turn = (id: number, role: 'user' | 'assistant', text: string) => ({ id, role, text, source: 'text', created_at: '2026-11-28T06:00:00Z' })

function conversation(overrides: Partial<AssistantConversation> = {}): AssistantConversation {
  return { id: 7, language: 'en', step: 'idle', state_version: 0, turns: [], pending_action: null, offer: null, ...overrides }
}

const pendingSale: AssistantPendingAction = {
  id: 5,
  kind: 'sale',
  status: 'pending',
  preview: {
    customer: { id: 1, code: 'C-0001', full_name: 'Ramesh Kumar', mobile: null },
    total_paise: 12_000, cash_paise: 12_000, credit_paise: 0, balance_before_paise: 0, balance_after_paise: 0,
  },
  evidence: {
    total: { paise: 12_000, source: 'explicit', text: '120' },
    cash: { paise: 12_000, source: 'explicit', text: 'cash sale' },
    credit: { paise: 0, source: 'derived', text: 'total − cash' },
  },
  expires_at: '2026-11-28T06:10:00Z',
}

const preview = conversation({
  step: 'awaiting_confirmation',
  turns: [turn(1, 'user', 'cash sale of 120'), turn(2, 'assistant', 'Please check this sale: total ₹120. Say yes to save.')],
  pending_action: pendingSale,
})
const saved = conversation({
  turns: [...preview.turns, turn(3, 'user', 'yes'), turn(4, 'assistant', 'Saved the walk-in sale.')],
})
const reply = (c: AssistantConversation, transaction: unknown = null) => ({
  body: { conversation: c, transaction, customer_balance_paise: null, replayed: false },
})

let heard: string[] = []

function api() {
  let next = 0
  const answers = [reply(preview), reply(saved, { id: 9 })]
  return mockApi({
    'POST /assistant/conversations': { status: 201, body: conversation() },
    'POST /voice/transcriptions': () => ({ body: { text: heard.shift() ?? '', language: 'en', language_probability: 0.99 } }),
    'POST /assistant/conversations/7/messages': () => answers[Math.min(next++, answers.length - 1)],
    'POST /voice/speech': () => ({ body: null, blob: MP3() }),
  })
}

const tick = (ms: number) => act(() => vi.advanceTimersByTime(ms))
const micButton = () => screen.getByRole('button', { name: en.voice.record })
const handsFreeSwitch = () => screen.getByRole('switch', { name: new RegExp(en.handsFree.label) })

async function speak(ms = 1500) {
  await screen.findByRole('timer')
  tick(ms)
  await userEvent.click(screen.getByRole('button', { name: en.voice.stop }))
}

beforeEach(() => {
  window.localStorage.clear()
  FakeAudio.instances = []
  FakeMediaRecorder.instances = []
  heard = []
  vi.useFakeTimers({ toFake: ['setInterval', 'clearInterval', 'Date'] })
  vi.stubGlobal('Audio', FakeAudio)
  Object.defineProperty(URL, 'createObjectURL', { configurable: true, value: vi.fn(() => 'blob:reply') })
  Object.defineProperty(URL, 'revokeObjectURL', { configurable: true, value: vi.fn() })
  installMedia()
})

afterEach(() => {
  cleanup()
  vi.useRealTimers()
  removeMedia()
})

describe('silence watch', () => {
  it('measures loudness from centred samples', () => {
    expect(loudness(new Uint8Array([128, 128, 128]))).toBe(0)
    expect(loudness(new Uint8Array([255, 1, 255, 1]))).toBeGreaterThan(0.9)
    expect(loudness(new Uint8Array([]))).toBe(0)
  })

  it('stops after a pause that follows speech, never in the middle of it', () => {
    const watch = createSilenceWatch()
    const loud = SPEECH_LEVEL * 3
    expect(watch(0, 200)).toBe('continue') // quiet before anyone speaks
    expect(watch(loud, 400)).toBe('continue')
    expect(watch(loud, 600)).toBe('continue')
    expect(watch(0, 800)).toBe('continue') // a short pause between words
    expect(watch(loud, 1000)).toBe('continue')
    expect(watch(0, 1200)).toBe('continue')
    expect(watch(0, 1200 + SILENCE_AFTER_SPEECH_MS - 200)).toBe('continue')
    expect(watch(0, 1200 + SILENCE_AFTER_SPEECH_MS)).toBe('stop')
  })

  it('gives up quietly when nobody speaks, and ignores one loud click', () => {
    const watch = createSilenceWatch()
    expect(watch(SPEECH_LEVEL * 3, 200)).toBe('continue') // a single spike is not speech
    expect(watch(0, GIVE_UP_WITHOUT_SPEECH_MS - 200)).toBe('continue')
    expect(watch(0, GIVE_UP_WITHOUT_SPEECH_MS)).toBe('cancel')
  })
})

describe('Hands-free', () => {
  it('is off by default: a transcript only fills the message box', async () => {
    const calls = api()
    heard = ['cash sale of 120']
    renderWithI18n(<ChatScreen voiceInput voiceOutput />)
    const box = (await screen.findByLabelText(en.chatPlaceholder)) as HTMLInputElement
    expect(handsFreeSwitch().getAttribute('aria-checked')).toBe('false')
    await userEvent.click(micButton())
    await speak()
    await waitFor(() => expect(box.value).toBe('cash sale of 120'))
    expect(calls.to('POST /assistant/conversations/7/messages')).toHaveLength(0)
    expect(calls.to('POST /voice/speech')).toHaveLength(0)
  })

  it('sends what was said, reads the preview aloud, listens again, and saves only on a spoken yes', async () => {
    const calls = api()
    heard = ['cash sale of 120', 'yes']
    const onSaved = vi.fn()
    renderWithI18n(<ChatScreen voiceInput voiceOutput onSaved={onSaved} />)
    await screen.findByLabelText(en.chatPlaceholder)
    await userEvent.click(handsFreeSwitch())
    expect(window.localStorage.getItem(HANDS_FREE_KEY)).toBe('on')

    await userEvent.click(micButton())
    await speak()
    // Sent without a tap on Send, exactly as a typed message.
    await waitFor(() => expect(calls.to('POST /assistant/conversations/7/messages')).toHaveLength(1))
    expect(calls.to('POST /assistant/conversations/7/messages')[0].body).toEqual({ text: 'cash sale of 120' })
    // The preview (turn 2) is read aloud, and nothing has been saved.
    await waitFor(() => expect(calls.to('POST /voice/speech').map((c) => c.body)).toEqual([{ turn_id: 2 }]))
    expect(onSaved).not.toHaveBeenCalled()
    expect(await screen.findByText(en.confirm)).toBeTruthy() // the review card is still on screen

    // When the reply has been read, the microphone opens by itself for the answer.
    await waitFor(() => expect(FakeAudio.instances).toHaveLength(1))
    const before = FakeMediaRecorder.instances.length
    act(() => FakeAudio.instances[0].emit('ended'))
    await waitFor(() => expect(FakeMediaRecorder.instances.length).toBe(before + 1))
    await speak()
    await waitFor(() => expect(calls.to('POST /assistant/conversations/7/messages')).toHaveLength(2))
    expect(calls.to('POST /assistant/conversations/7/messages')[1].body).toEqual({ text: 'yes' })
    await waitFor(() => expect(onSaved).toHaveBeenCalledTimes(1))
  })

  it('does not listen again when the assistant is not waiting for anything', async () => {
    api()
    heard = ['cash sale of 120', 'yes']
    renderWithI18n(<ChatScreen voiceInput voiceOutput />)
    await screen.findByLabelText(en.chatPlaceholder)
    await userEvent.click(handsFreeSwitch())
    await userEvent.click(micButton())
    await speak()
    await waitFor(() => expect(FakeAudio.instances).toHaveLength(1))
    act(() => FakeAudio.instances[0].emit('ended'))
    await speak()
    await screen.findByText('Saved the walk-in sale.')
    const count = FakeMediaRecorder.instances.length
    act(() => FakeAudio.instances[0].emit('ended')) // "Saved" was read: the conversation is idle
    await new Promise((resolve) => setTimeout(resolve, 50))
    expect(FakeMediaRecorder.instances.length).toBe(count)
  })

  it('is offered only when both speech input and speech output are available', async () => {
    api()
    renderWithI18n(<ChatScreen voiceInput />)
    await screen.findByLabelText(en.chatPlaceholder)
    expect(screen.queryByRole('switch', { name: new RegExp(en.handsFree.label) })).toBeNull()
  })
})
