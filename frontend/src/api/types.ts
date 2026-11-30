// Mirrors the backend response models (app/api/system.py, app/modules/*/schemas.py).
// Every money field is integer paise.

export type LanguageCode = 'te' | 'hi' | 'en'
export type LanguagePreference = LanguageCode | 'auto'

export interface DatabaseHealth {
  ok: boolean
  revision: string | null
  head_revision: string | null
  migrations_current: boolean
  error: string | null
}

export interface HealthResponse {
  status: 'ok' | 'degraded'
  app: string
  version: string
  database: DatabaseHealth
}

export interface LanguageInfo {
  code: LanguageCode
  bcp47: string
  english_name: string
  native_name: string
}

export interface ProviderInfo {
  kind: 'stt' | 'tts' | 'llm'
  requested: string
  active: string
  available: boolean
  reason: string | null
}

export interface CapabilitiesResponse {
  languages: LanguageInfo[]
  default_language: LanguageCode
  typed_input: boolean
  providers: ProviderInfo[]
}

// --- Customers ---------------------------------------------------------------------------

export interface CustomerBrief {
  id: number
  code: string
  full_name: string
  mobile: string | null
}

export type NamePart = 'first' | 'last'

/** A verified alternative spelling (Telugu, Hindi or English) of a first name or surname. */
export interface CustomerAlias {
  id: number
  name_part: NamePart
  alias: string
  normalized: string
  script: string
  language: string | null
  verified_at: string
}

export interface Customer extends CustomerBrief {
  /** Canonical names, in Latin script. */
  first_name: string
  last_name: string
  is_active: boolean
  created_at: string
  aliases: CustomerAlias[]
  /** Legacy customer whose canonical name is not yet in Latin script. */
  name_needs_review: boolean
}

export interface CustomerWithBalance extends Customer {
  balance_paise: number
}

export interface RegisterCustomerRequest {
  first_name: string
  last_name: string
  mobile: string | null
  /** The original Telugu/Hindi spellings, saved as verified aliases. */
  native_first_name?: string | null
  native_last_name?: string | null
  transliteration_confirmed?: boolean
}

export interface UpdateCustomerRequest {
  first_name?: string
  last_name?: string
  mobile?: string | null
  keep_previous_name_as_alias?: boolean
}

export interface NameProposal {
  input: string
  script: string
  language: string | null
  proposal: string
  needs_confirmation: boolean
}

export interface TransliterateResponse {
  first_name: NameProposal
  last_name: NameProposal
  needs_confirmation: boolean
}

export interface RegisterCustomerResponse {
  customer: Customer
  warnings: string[]
}

export interface IdentifyRequest {
  first_name: string
  last_name: string | null
  mobile: string | null
}

export interface IdentifyResponse {
  status: 'matched' | 'needs_surname' | 'needs_mobile' | 'not_found'
  customer: Customer | null
  matched_via: 'canonical' | 'alias' | null
  candidates: Customer[]
  /** The mobile number cannot separate the candidates; the shopkeeper must pick one. */
  requires_explicit_selection: boolean
  not_found_at: 'first_name' | 'last_name' | 'mobile' | null
  /** Possible matches by transliteration or sound. Never selected automatically. */
  suggestions: Customer[]
}

// --- Ledger ------------------------------------------------------------------------------

export type TransactionKind = 'sale' | 'repayment' | 'reversal'

export interface Transaction {
  id: number
  kind: TransactionKind
  customer: CustomerBrief | null
  total_paise: number
  cash_paise: number
  /** Declared by the shopkeeper as paid by UPI. Not verified. */
  upi_paise: number
  credit_paise: number
  repayment_paise: number
  /** 'cash' / 'upi' on repayments and their reversals; null otherwise. */
  repayment_method: PaymentMethod | null
  balance_delta_paise: number
  note: string | null
  reason: string | null
  reverses_id: number | null
  reversed_by_id: number | null
  occurred_at: string
  created_at: string
}

export interface LedgerEntry extends Transaction {
  balance_after_paise: number
}

export interface CustomerLedger {
  customer: CustomerBrief
  balance_paise: number
  entries: LedgerEntry[]
}

export interface Confirmation {
  confirmed: true
  idempotency_key: string
}

export type PaymentMethod = 'cash' | 'upi'

export interface SaleRequest {
  customer_id: number | null
  total_paise: number
  cash_paise: number
  /** Omitted by older clients: 0. */
  upi_paise?: number
  /** Optional cross-check: the server verifies cash + UPI + credit = total. */
  credit_paise?: number
  note: string | null
  /** Required when another customer has the same full name. */
  identity_confirmed?: boolean
}

export interface SalePreview {
  customer: CustomerBrief | null
  total_paise: number
  cash_paise: number
  upi_paise: number
  credit_paise: number
  note: string | null
  balance_before_paise: number | null
  balance_after_paise: number | null
}

export interface RepaymentRequest {
  customer_id: number
  amount_paise: number
  /** Omitted by older clients: cash. */
  method?: PaymentMethod
  note: string | null
  identity_confirmed?: boolean
}

export interface RepaymentPreview {
  customer: CustomerBrief
  amount_paise: number
  method: PaymentMethod
  note: string | null
  balance_before_paise: number
  balance_after_paise: number
}

export interface ReversalPreview {
  original: Transaction
  balance_before_paise: number | null
  balance_after_paise: number | null
}

export interface RecordResult {
  transaction: Transaction
  customer_balance_paise: number | null
  replayed: boolean
}

// --- Reports -----------------------------------------------------------------------------

export interface DailySummary {
  date: string
  timezone: string
  // Gross figures recorded that day
  total_sales_paise: number
  cash_sales_paise: number
  upi_sales_paise: number
  credit_given_paise: number
  sale_count: number
  repayments_paise: number
  cash_repayments_paise: number
  upi_repayments_paise: number
  repayment_count: number
  // Reversals recorded that day, as positive amounts of what they undid
  reversal_count: number
  reversed_sales_paise: number
  reversed_cash_sales_paise: number
  reversed_upi_sales_paise: number
  reversed_credit_paise: number
  reversed_repayments_paise: number
  reversed_cash_repayments_paise: number
  reversed_upi_repayments_paise: number
  // Net = gross − reversals
  net_sales_paise: number
  net_cash_sales_paise: number
  net_upi_sales_paise: number
  net_credit_given_paise: number
  net_repayments_paise: number
  net_cash_repayments_paise: number
  net_upi_repayments_paise: number
  /** Net cash sales plus net cash repayments. Cash only, and not cash in hand. */
  cash_collected_paise: number
  /** Net UPI sales plus net UPI repayments, as declared (not verified). */
  upi_collected_paise: number
  /** Cash + UPI collected. Credit (udhaar) is never collected money. */
  total_collected_paise: number
  outstanding_end_of_day_paise: number
  current_outstanding_paise: number
  customers_with_outstanding: number
}

export interface OutstandingCustomer {
  customer: CustomerBrief
  balance_paise: number
}

// --- Assistant (milestone 2A) ----------------------------------------------------------------

export interface AssistantTurn {
  id: number
  role: 'user' | 'assistant'
  text: string
  source: string
  created_at: string
}

/** Where an amount in a preview came from. */
export interface AmountEvidence {
  paise: number
  /** model: the amount is in the message; its role was understood by the LLM (2D). */
  source: 'explicit' | 'structural' | 'answer' | 'derived' | 'model'
  text: string
}

export interface AssistantSalePreview {
  customer: CustomerBrief | null
  total_paise: number
  cash_paise: number
  /** Missing on previews saved before 2U. */
  upi_paise?: number
  credit_paise: number
  balance_before_paise: number | null
  balance_after_paise: number | null
}

export interface AssistantRepaymentPreview {
  customer: CustomerBrief
  amount_paise: number
  method: PaymentMethod
  balance_before_paise: number
  balance_after_paise: number
}

export type AssistantPendingAction =
  | {
      id: number
      kind: 'sale'
      status: string
      preview: AssistantSalePreview
      evidence: Record<'total' | 'cash' | 'credit', AmountEvidence> & { upi?: AmountEvidence }
      expires_at: string
    }
  | {
      id: number
      kind: 'repayment'
      status: string
      preview: AssistantRepaymentPreview
      evidence: Record<'repayment', AmountEvidence>
      expires_at: string
    }

export interface AssistantOffer {
  offer_id: string
  /**
   * candidate: one of several matches; suggestion: a possible match by spelling or sound;
   * verify_namesake: confirm a customer who shares a full name; remember_alias /
   * confirm_registration: Yes on a proposal card (milestone 2C).
   */
  type: 'candidate' | 'suggestion' | 'verify_namesake' | 'remember_alias' | 'confirm_registration'
  customers: CustomerBrief[]
}

/** An alias or a new customer waiting for the shopkeeper's yes (milestone 2C). Not saved yet. */
export type AssistantProposal =
  | {
      kind: 'alias'
      customer: CustomerBrief | null
      aliases: { name_part: 'first' | 'last'; alias: string }[]
      /** Other customers who answer to the same name: the alias will not pick one silently. */
      shared_with: CustomerBrief[]
    }
  | {
      kind: 'registration'
      /** 'name' / 'surname' / 'mobile' while details are still missing, else null. */
      awaiting: string | null
      first_name: string | null
      last_name: string | null
      mobile: string | null
      /** The spellings as said, when the English name is a transliteration. */
      native_first_name: string | null
      native_last_name: string | null
      same_name: CustomerBrief[]
    }

export interface AssistantHistoryItem {
  id: number
  kind: 'sale' | 'repayment' | 'reversal'
  occurred_at: string
  business_date: string
  total_paise: number
  cash_paise: number
  upi_paise?: number
  credit_paise: number
  repayment_paise: number
  repayment_method?: PaymentMethod | null
  balance_delta_paise: number
  balance_after_paise: number
  reverses_id: number | null
  reversed_by_id: number | null
}

/** A read-only answer computed by the backend from the ledger (milestone 2C). */
export type AssistantResult =
  | { type: 'balance'; customer: CustomerBrief; balance_paise: number }
  | {
      type: 'history'
      customer: CustomerBrief
      balance_paise: number
      total_count: number
      transactions: AssistantHistoryItem[]
    }
  | {
      type: 'summary'
      date: string
      sales_paise: number
      cash_sales_paise: number
      upi_sales_paise?: number
      credit_given_paise: number
      repayments_paise: number
      cash_repayments_paise?: number
      upi_repayments_paise?: number
      cash_collected_paise: number
      upi_collected_paise?: number
      total_collected_paise?: number
      sale_count: number
      repayment_count: number
      reversal_count: number
      current_outstanding_paise: number
      customers_with_outstanding: number
    }

export interface AssistantConversation {
  id: number
  /** The conversation's reply language (detected, or the manual choice). */
  language: LanguageCode
  step: string
  state_version: number
  turns: AssistantTurn[]
  pending_action: AssistantPendingAction | null
  offer: AssistantOffer | null
  proposal?: AssistantProposal | null
}

export interface AssistantReply {
  conversation: AssistantConversation
  transaction: Transaction | null
  customer_balance_paise: number | null
  replayed: boolean
  /** A read-only answer (milestone 2C); computed by the backend, never by the screen. */
  result?: AssistantResult | null
}

export type AssistantSelectionType = AssistantOffer['type'] | 'decline'

/** Exactly one of text (a typed message) or selection (a tapped card). */
export type AssistantMessage = (
  | { text: string }
  | { selection: { offer_id: string; type: AssistantSelectionType; customer_id?: number } }
) & {
  /** The app's manual language choice; omitted in Auto mode. */
  language_override?: LanguageCode
}

// --- Voice (milestone 2E) --------------------------------------------------------------------

/** POST /voice/transcriptions: what the shopkeeper said, for review. Nothing is saved or sent. */
export interface TranscriptionResponse {
  text: string
  /** te / hi / en; null if another language was detected or none was reported. */
  language: LanguageCode | null
  /** Sarvam's confidence in the detected LANGUAGE (0 to 1), not in the words. */
  language_probability: number | null
}
