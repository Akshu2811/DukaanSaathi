import type {
  AssistantConversation,
  AssistantMessage,
  AssistantReply,
  CapabilitiesResponse,
  Confirmation,
  CustomerLedger,
  CustomerWithBalance,
  DailySummary,
  HealthResponse,
  IdentifyRequest,
  IdentifyResponse,
  OutstandingCustomer,
  RecordResult,
  RegisterCustomerRequest,
  RegisterCustomerResponse,
  RepaymentPreview,
  RepaymentRequest,
  ReversalPreview,
  SalePreview,
  SaleRequest,
  Transaction,
  TransactionKind,
  TransliterateResponse,
  CustomerAlias,
  LanguageCode,
  NamePart,
  TranscriptionResponse,
  UpdateCustomerRequest,
} from './types.ts'

/** A failed API call. `code` is the backend's stable error code (for example CASH_EXCEEDS_TOTAL). */
export class ApiError extends Error {
  readonly status: number
  readonly code: string
  readonly details: Record<string, unknown>

  constructor(status: number, code: string, message: string, details: Record<string, unknown> = {}) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
    this.details = details
  }
}

interface RequestOptions {
  body?: unknown
  signal?: AbortSignal
  acceptStatuses?: number[]
}

function toApiError(status: number, data: unknown): ApiError {
  const error = (data as { error?: { code?: string; message?: string; details?: Record<string, unknown> } })
    ?.error
  if (error?.code) return new ApiError(status, error.code, error.message ?? error.code, error.details ?? {})
  if (status === 422) {
    return new ApiError(status, 'VALIDATION_ERROR', 'Invalid input', {
      detail: (data as { detail?: unknown })?.detail,
    })
  }
  return new ApiError(status, 'UNKNOWN', `Request failed with status ${status}`)
}

async function request<T>(method: string, path: string, options: RequestOptions = {}): Promise<T> {
  const { body, signal, acceptStatuses = [] } = options
  let response: Response
  try {
    response = await fetch(`/api${path}`, {
      method,
      signal,
      headers: {
        Accept: 'application/json',
        ...(body === undefined ? {} : { 'Content-Type': 'application/json' }),
      },
      body: body === undefined ? undefined : JSON.stringify(body),
    })
  } catch (error) {
    if (signal?.aborted) throw error
    throw new ApiError(0, 'NETWORK_ERROR', error instanceof Error ? error.message : String(error))
  }
  const data: unknown = response.status === 204 ? null : await response.json().catch(() => null)
  if (!response.ok && !acceptStatuses.includes(response.status)) throw toApiError(response.status, data)
  return data as T
}

const get = <T>(path: string, signal?: AbortSignal) => request<T>('GET', path, { signal })
const post = <T>(path: string, body: unknown) => request<T>('POST', path, { body })

// --- System ------------------------------------------------------------------------------

// /health returns 503 with a JSON body when the backend is degraded, so it still parses.
export const getHealth = (signal?: AbortSignal) =>
  request<HealthResponse>('GET', '/health', { signal, acceptStatuses: [503] })

export const getCapabilities = (signal?: AbortSignal) => get<CapabilitiesResponse>('/capabilities', signal)

// --- Customers ---------------------------------------------------------------------------

export function listCustomers(search: string, signal?: AbortSignal) {
  const query = search.trim() ? `?q=${encodeURIComponent(search.trim())}` : ''
  return get<CustomerWithBalance[]>(`/customers${query}`, signal)
}

export const getCustomer = (id: number, signal?: AbortSignal) =>
  get<CustomerWithBalance>(`/customers/${id}`, signal)

export const registerCustomer = (body: RegisterCustomerRequest) =>
  post<RegisterCustomerResponse>('/customers', body)

export const identifyCustomer = (body: IdentifyRequest) => post<IdentifyResponse>('/customers/identify', body)

/** Latin-script proposals for names typed in Telugu or Hindi. Saves nothing. */
export const transliterateNames = (firstName: string, lastName: string) =>
  post<TransliterateResponse>('/customers/transliterate', { first_name: firstName, last_name: lastName })

/** Updates details; the customer id and the ledger never change. */
export const updateCustomer = (id: number, body: UpdateCustomerRequest) =>
  request<CustomerWithBalance>('PATCH', `/customers/${id}`, { body })

/** Saves a verified spelling. Only call after the shopkeeper explicitly confirms it. */
export const addCustomerAlias = (id: number, namePart: NamePart, alias: string) =>
  post<CustomerAlias>(`/customers/${id}/aliases`, { name_part: namePart, alias, confirmed: true })

export const deleteCustomerAlias = (id: number, aliasId: number) =>
  request<null>('DELETE', `/customers/${id}/aliases/${aliasId}`)

export const getCustomerLedger = (id: number, signal?: AbortSignal) =>
  get<CustomerLedger>(`/customers/${id}/ledger`, signal)

// --- Ledger: every write is preview → explicit confirm ------------------------------------

export const previewSale = (body: SaleRequest) => post<SalePreview>('/ledger/sales/preview', body)
export const recordSale = (body: SaleRequest & Confirmation) => post<RecordResult>('/ledger/sales', body)

export const previewRepayment = (body: RepaymentRequest) =>
  post<RepaymentPreview>('/ledger/repayments/preview', body)
export const recordRepayment = (body: RepaymentRequest & Confirmation) =>
  post<RecordResult>('/ledger/repayments', body)

export const previewReversal = (transactionId: number, reason: string) =>
  post<ReversalPreview>(`/ledger/transactions/${transactionId}/reversal/preview`, { reason })
export const recordReversal = (transactionId: number, body: { reason: string } & Confirmation) =>
  post<RecordResult>(`/ledger/transactions/${transactionId}/reversal`, body)

export function listTransactions(
  filters: { kind?: TransactionKind; beforeId?: number; limit?: number },
  signal?: AbortSignal,
) {
  const params = new URLSearchParams()
  if (filters.kind) params.set('kind', filters.kind)
  if (filters.beforeId) params.set('before_id', String(filters.beforeId))
  params.set('limit', String(filters.limit ?? 30))
  return get<Transaction[]>(`/ledger/transactions?${params}`, signal)
}

// --- Reports -----------------------------------------------------------------------------

export const getDailySummary = (signal?: AbortSignal) => get<DailySummary>('/reports/daily', signal)

export const getOutstanding = (limit: number, signal?: AbortSignal) =>
  get<OutstandingCustomer[]>(`/reports/outstanding?limit=${limit}`, signal)

// --- Assistant -------------------------------------------------------------------------------

export const createConversation = () => post<AssistantConversation>('/assistant/conversations', {})

export const getConversation = (id: number, signal?: AbortSignal) =>
  get<AssistantConversation>(`/assistant/conversations/${id}`, signal)

export const sendAssistantMessage = (id: number, message: AssistantMessage) =>
  post<AssistantReply>(`/assistant/conversations/${id}/messages`, message)

/** The only way the chat saves a transaction: an explicit Confirm on a pending action. */
export const confirmAssistantAction = (actionId: number) =>
  post<AssistantReply>(`/assistant/actions/${actionId}/confirm`, {})

export const cancelAssistantAction = (actionId: number) =>
  post<AssistantReply>(`/assistant/actions/${actionId}/cancel`, {})

// --- Voice (milestone 2E) ------------------------------------------------------------------

/**
 * Upload a recording for transcription. The body is the raw audio with its real MIME type as
 * the Content-Type (the backend checks both). This only returns text for the shopkeeper to
 * review: it never sends anything to the assistant and never saves anything.
 */
export async function transcribeAudio(
  audio: Blob,
  language: LanguageCode | null,
  signal?: AbortSignal,
): Promise<TranscriptionResponse> {
  const query = language ? `?language=${language}` : ''
  let response: Response
  try {
    response = await fetch(`/api/voice/transcriptions${query}`, {
      method: 'POST',
      signal,
      headers: { Accept: 'application/json', 'Content-Type': audio.type },
      body: audio,
    })
  } catch (error) {
    if (signal?.aborted) throw error
    throw new ApiError(0, 'NETWORK_ERROR', error instanceof Error ? error.message : String(error))
  }
  const data: unknown = await response.json().catch(() => null)
  if (!response.ok) throw toApiError(response.status, data)
  return data as TranscriptionResponse
}

/**
 * MP3 audio of one stored assistant reply (POST /voice/speech). Only the turn's id is sent:
 * the backend builds the spoken text itself and picks the voice from the turn's language.
 * Read only: it never changes the conversation, a preview or the ledger.
 */
export async function synthesizeSpeech(turnId: number, signal?: AbortSignal): Promise<Blob> {
  let response: Response
  try {
    response = await fetch('/api/voice/speech', {
      method: 'POST',
      signal,
      headers: { Accept: 'audio/mpeg, application/json', 'Content-Type': 'application/json' },
      body: JSON.stringify({ turn_id: turnId }),
    })
  } catch (error) {
    if (signal?.aborted) throw error
    throw new ApiError(0, 'NETWORK_ERROR', error instanceof Error ? error.message : String(error))
  }
  if (!response.ok) throw toApiError(response.status, await response.json().catch(() => null))
  const type = (response.headers.get('Content-Type') ?? '').split(';', 1)[0].trim().toLowerCase()
  const audio = await response.blob()
  if (type !== 'audio/mpeg' || audio.size === 0) {
    throw new ApiError(response.status, 'INVALID_AUDIO', 'The server did not return playable audio')
  }
  return audio
}
