import { vi } from 'vitest'

/** A microphone track that records whether it was stopped. */
export class FakeTrack {
  stopped = false
  stop() {
    this.stopped = true
  }
}

export class FakeStream {
  readonly tracks = [new FakeTrack()]
  getTracks() {
    return this.tracks
  }
}

/**
 * A MediaRecorder stand-in. `stop()` delivers `chunks` (4 KB of bytes by default) as one
 * dataavailable event, then fires onstop, like a browser at the end of a recording.
 */
export class FakeMediaRecorder {
  static supported = new Set<string>(['audio/webm;codecs=opus'])
  static instances: FakeMediaRecorder[] = []
  static chunks: BlobPart[] = [new Uint8Array(4096)]
  static reportedType: string | null = null // what recorder.mimeType reports, if not the request

  static isTypeSupported(type: string) {
    return FakeMediaRecorder.supported.has(type)
  }

  state: 'inactive' | 'recording' = 'inactive'
  readonly mimeType: string
  ondataavailable: ((event: { data: Blob }) => void) | null = null
  onstop: (() => void) | null = null
  onerror: (() => void) | null = null
  startCalls = 0
  stopCalls = 0

  readonly stream: FakeStream

  constructor(stream: FakeStream, options?: { mimeType?: string }) {
    this.stream = stream
    this.mimeType = FakeMediaRecorder.reportedType ?? options?.mimeType ?? ''
    FakeMediaRecorder.instances.push(this)
  }

  start() {
    this.startCalls += 1
    this.state = 'recording'
  }

  stop() {
    this.stopCalls += 1
    if (this.state === 'inactive') return
    this.state = 'inactive'
    this.ondataavailable?.({ data: new Blob(FakeMediaRecorder.chunks, { type: this.mimeType }) })
    this.onstop?.()
  }
}

interface Setup {
  /** Types isTypeSupported() accepts. */
  types?: string[]
  /** Replaces getUserMedia (for example to reject with a NotAllowedError). */
  getUserMedia?: () => Promise<FakeStream>
  secure?: boolean
  /** false: no MediaRecorder or no mediaDevices at all. */
  supported?: boolean
}

/** Install a fake microphone. Returns the getUserMedia mock and the streams it handed out. */
export function installMedia({ types, getUserMedia, secure = true, supported = true }: Setup = {}) {
  FakeMediaRecorder.supported = new Set(types ?? ['audio/webm;codecs=opus'])
  FakeMediaRecorder.instances = []
  FakeMediaRecorder.chunks = [new Uint8Array(4096)]
  FakeMediaRecorder.reportedType = null
  const streams: FakeStream[] = []
  const request = vi.fn(
    getUserMedia ??
      (async () => {
        const stream = new FakeStream()
        streams.push(stream)
        return stream
      }),
  )
  vi.stubGlobal('isSecureContext', secure)
  if (supported) vi.stubGlobal('MediaRecorder', FakeMediaRecorder)
  else vi.stubGlobal('MediaRecorder', undefined)
  Object.defineProperty(navigator, 'mediaDevices', {
    configurable: true,
    value: supported ? { getUserMedia: request } : undefined,
  })
  return { getUserMedia: request, streams }
}

export function removeMedia() {
  Object.defineProperty(navigator, 'mediaDevices', { configurable: true, value: undefined })
}

export function domError(name: string): DOMException {
  return new DOMException(name, name)
}
