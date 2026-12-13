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
  AdjustmentRequest,
  BrainSummary,
  MonthlyPerformance,
  MovementHistory,
  Product,
  ProductAlias,
  ProductInput,
  ProductListItem,
  SmartStockOverview,
  SmartStockProduct,
  StockMovementResult,
  StockPreview,
  Purchase,
  PurchasePreview,
  PurchaseRequest,
  PurchaseResult,
  Expense,
  ExpensePreview,
  ExpenseRequest,
  ExpenseResult,
  Finances,
  SignedInUser,
} from './types.ts'

// --- Session (Round 3, Module 4) ------------------------------------------------------------

const sessionEvents = new EventTarget()

/**
 * Called when any business request answers 401: the session expired, was revoked or never
 * existed. The app then shows the sign-in screen. Returns a function that stops listening.
 */
export function onSignedOut(listener: () => void): () => void {
  sessionEvents.addEventListener('signed-out', listener)
  return () => sessionEvents.removeEventListener('signed-out', listener)
}

function noteStatus(status: number, path: string): void {
  if (status === 401 && !path.startsWith('/auth/')) sessionEvents.dispatchEvent(new Event('signed-out'))
}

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
  noteStatus(response.status, path)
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

// --- Sign-in (Round 3, Module 4). The session lives in an HttpOnly cookie the page cannot read.

export const getMe = (signal?: AbortSignal) => get<SignedInUser>('/auth/me', signal)

export const signIn = (username: string, password: string) =>
  post<SignedInUser>('/auth/login', { username, password })

/** Sign-up: a new shop and its owner, then signed in. Works only where the server has sign-up turned on. */
export const signUp = (body: { shop_name: string; username: string; password: string }) =>
  post<SignedInUser>('/auth/register', body)

export const signOut = () => request<null>('POST', '/auth/logout')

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

/** Round 3: purchase previews have their own endpoints (ids are not pending-action ids). */
export const confirmAssistantPurchase = (actionId: number) =>
  post<AssistantReply>(`/assistant/purchase-actions/${actionId}/confirm`, {})

export const cancelAssistantPurchase = (actionId: number) =>
  post<AssistantReply>(`/assistant/purchase-actions/${actionId}/cancel`, {})

/** Round 3 Module 3: expense previews have their own endpoints (ids are not pending-action ids). */
export const confirmAssistantExpense = (actionId: number) =>
  post<AssistantReply>(`/assistant/expense-actions/${actionId}/confirm`, {})

export const cancelAssistantExpense = (actionId: number) =>
  post<AssistantReply>(`/assistant/expense-actions/${actionId}/cancel`, {})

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
  noteStatus(response.status, '/voice/transcriptions')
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
  noteStatus(response.status, '/voice/speech')
  if (!response.ok) throw toApiError(response.status, await response.json().catch(() => null))
  const type = (response.headers.get('Content-Type') ?? '').split(';', 1)[0].trim().toLowerCase()
  const audio = await response.blob()
  if (type !== 'audio/mpeg' || audio.size === 0) {
    throw new ApiError(response.status, 'INVALID_AUDIO', 'The server did not return playable audio')
  }
  return audio
}

// --- Round 3 Module 2: purchases ---------------------------------------------------------------

export const listProducts = (signal?: AbortSignal) => get<ProductListItem[]>('/products', signal)
export const previewPurchase = (body: PurchaseRequest) => post<PurchasePreview>('/purchases/preview', body)
export const recordPurchase = (body: PurchaseRequest & Confirmation) => post<PurchaseResult>('/purchases', body)
export const listPurchases = (signal?: AbortSignal) => get<Purchase[]>('/purchases?limit=20', signal)

// --- Round 3 Module 3: expenses and the finances report ----------------------------------------

export const previewExpense = (body: ExpenseRequest) => post<ExpensePreview>('/expenses/preview', body)
export const recordExpense = (body: ExpenseRequest & Confirmation) => post<ExpenseResult>('/expenses', body)
export const listExpenses = (signal?: AbortSignal) => get<Expense[]>('/expenses?limit=20', signal)

/** Without dates: today (the backend's business day). */
export function getFinances(range: { from?: string; to?: string }, signal?: AbortSignal) {
  const params = new URLSearchParams()
  if (range.from) params.set('from', range.from)
  if (range.to) params.set('to', range.to)
  const query = params.toString()
  return get<Finances>(`/reports/finances${query ? `?${query}` : ''}`, signal)
}

// --- Products and stock ----------------------------------------------------------------------

export function listAllProducts(options: { q?: string; includeInactive?: boolean }, signal?: AbortSignal) {
  const params = new URLSearchParams()
  if (options.q) params.set('q', options.q)
  if (options.includeInactive) params.set('include_inactive', 'true')
  const query = params.toString()
  return get<Product[]>(`/products${query ? `?${query}` : ''}`, signal)
}

export const getProduct = (id: number, signal?: AbortSignal) => get<Product>(`/products/${id}`, signal)
export const createProduct = (body: ProductInput) => post<Product>('/products', body)
export const updateProduct = (id: number, body: Partial<ProductInput> & { is_active?: boolean }) =>
  request<Product>('PATCH', `/products/${id}`, { body })
export const getLowStock = (signal?: AbortSignal) => get<Product[]>('/products/low-stock', signal)

/** Saved only after the shopkeeper's explicit yes: the caller sends `confirmed: true`. */
export const addProductAlias = (id: number, alias: string) =>
  post<ProductAlias>(`/products/${id}/aliases`, { alias, confirmed: true })
export const deleteProductAlias = (id: number, aliasId: number) =>
  request<null>('DELETE', `/products/${id}/aliases/${aliasId}`)

export const getProductMovements = (id: number, signal?: AbortSignal) =>
  get<MovementHistory>(`/products/${id}/movements`, signal)
export const previewAdjustment = (body: AdjustmentRequest) =>
  post<StockPreview>('/inventory/adjustments/preview', body)
export const recordAdjustment = (body: AdjustmentRequest & Confirmation) =>
  post<StockMovementResult>('/inventory/adjustments', body)
export const previewMovementReversal = (movementId: number, reason: string) =>
  post<StockPreview>(`/inventory/movements/${movementId}/reversal/preview`, { reason })
export const recordMovementReversal = (movementId: number, body: { reason: string } & Confirmation) =>
  post<StockMovementResult>(`/inventory/movements/${movementId}/reversal`, body)

// --- Read-only insight (SmartStock, Business Brain) -------------------------------------------

export const getSmartStock = (signal?: AbortSignal) => get<SmartStockOverview>('/smartstock/overview', signal)
/** 409 SMARTSTOCK_NOT_ELIGIBLE (stock not tracked, inactive) is a normal answer: null. */
export const getSmartStockProduct = async (id: number, signal?: AbortSignal) => {
  try {
    return await get<SmartStockProduct>(`/smartstock/products/${id}`, signal)
  } catch (error) {
    if (error instanceof ApiError && error.code === 'SMARTSTOCK_NOT_ELIGIBLE') return null
    throw error
  }
}
export const getBrainSummary = (period: 'day' | 'week', signal?: AbortSignal) =>
  get<BrainSummary>(`/business-brain/summary?period=${period}`, signal)

/** Monthly profit and loss for `month` (YYYY-MM; default this month) and the months before it. */
export const getMonthlyPerformance = (month: string | null, signal?: AbortSignal) =>
  get<MonthlyPerformance>(`/business-performance/monthly${month ? `?month=${month}` : ''}`, signal)
