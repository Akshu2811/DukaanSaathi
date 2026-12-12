import type { ReactNode } from 'react'
import { SendHorizontal } from 'lucide-react'
import { PageHeader } from '../../components/ui.tsx'
import { MicButton, ReviewBanner, VoicePanel } from './VoiceControls.tsx'

/**
 * DEVELOPMENT ONLY (`#/dev/voice`, shown only by `npm run dev`). The real voice controls, each
 * held in one fixed state with sample values, so their styling can be reviewed without a
 * microphone or a speech provider. Nothing here records, uploads or sends anything, and the
 * route does not exist in a production build.
 */
const noop = () => {}

function State({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="flex flex-col gap-2">
      <h3 className="text-xs font-semibold tracking-wider text-muted uppercase">{title}</h3>
      {children}
    </section>
  )
}

/** A stand-in for the message box, so the microphone is seen where it lives. Not a form. */
function Composer({ text, mic }: { text: string; mic: ReactNode }) {
  return (
    <div className="flex items-center gap-1.5 rounded-2xl border border-line-strong bg-surface p-1.5 shadow-card">
      <input
        readOnly
        aria-label="Sample message box"
        value={text}
        placeholder="Type a sale or payment…"
        className="min-h-12 min-w-0 flex-1 bg-transparent px-3 text-base placeholder:text-muted/70 focus-visible:outline-none"
      />
      {mic}
      <span
        aria-hidden
        className={`flex size-12 shrink-0 items-center justify-center rounded-full ${
          text ? 'bg-brand text-on-solid' : 'bg-sunken text-muted'
        }`}
      >
        <SendHorizontal className="size-5" />
      </span>
    </div>
  )
}

export function VoiceStatesPreview() {
  const panel = { starting: false, recording: false, transcribing: false, elapsedMs: 0, error: null } as const
  const handlers = { onStop: noop, onCancel: noop, onDismissError: noop }
  return (
    <div className="flex max-w-2xl flex-col gap-8">
      <PageHeader
        title="Voice states (development preview)"
        subtitle="Fixed sample states of the real components. Not live speech: nothing is recorded or sent."
      />

      <State title="1. Idle microphone">
        <Composer text="" mic={<MicButton disabled={false} onClick={noop} />} />
      </State>

      <State title="2. Waiting for microphone permission">
        <VoicePanel {...panel} {...handlers} starting />
      </State>

      <State title="3. Listening / recording (sample time 0:07)">
        <VoicePanel {...panel} {...handlers} recording elapsedMs={7000} />
      </State>

      <State title="4. Transcribing">
        <VoicePanel {...panel} {...handlers} transcribing />
      </State>

      <State title="5. Editable transcript, waiting for Send (microphone disabled until it is sent or cleared)">
        <ReviewBanner language="te" onDiscard={noop} />
        <Composer
          text="రమేష్ 500 సరుకులు తీసుకున్నాడు, 200 నగదు ఇచ్చాడు"
          mic={<MicButton disabled onClick={noop} hint="Send or clear the message to record a new one" />}
        />
      </State>

      <State title="6. Error, then retry with the microphone">
        <VoicePanel {...panel} {...handlers} error="empty" />
        <Composer text="" mic={<MicButton disabled={false} onClick={noop} />} />
      </State>

      <State title="7. Error: microphone access denied">
        <VoicePanel {...panel} {...handlers} error="denied" />
      </State>
    </div>
  )
}
