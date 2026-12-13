// Mirrors the backend response models (app/api/system.py, app/modules/*/schemas.py).
// Every money field is integer paise.

export type LanguageCode = 'te' | 'hi' | 'en'
/** A language the screens can be shown in. Kannada (`kn`) is screens-only: never send it to the API. */
export type UiLanguage = LanguageCode | 'kn'
export type LanguagePreference = UiLanguage | 'auto'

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
  /** True when the server offers sign-up. Absent on older servers. */
  signup_enabled?: boolean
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
  /** Required: the shopkeeper always says cash or UPI; the backend refuses a missing one (QA D-01). */
  method: PaymentMethod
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
  /** Round 3 Module 2: present only when the sale names one known product and a quantity. */
  lines?: LinePreview[]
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

/** One product's stock in a read-only stock answer (Round 3 Module 1). Quantities are integer thousandths. */
export interface AssistantStockItem {
  id: number
  code: string
  name: string
  unit: string
  track_stock: boolean
  stock_milli: number | null
  stock_status: 'ok' | 'low' | 'out' | 'untracked'
  low_stock_threshold_milli: number | null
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
  | {
      type: 'stock'
      /** The product words the backend searched for; null = every stock-tracked product. */
      query: string | null
      total_count: number
      products: AssistantStockItem[]
      /** Similar names only: never chosen for the shopkeeper. */
      suggestions: { id: number; code: string; name: string; unit: string }[]
    }
  | { type: 'low_stock'; total_count: number; products: AssistantStockItem[] }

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
  /** Round 3: a purchase waiting for confirmation (its own ids; absent when there is none). */
  pending_purchase?: AssistantPendingPurchase | null
  /** Round 3 Module 3: an expense waiting for confirmation (its own ids; absent when there is none). */
  pending_expense?: AssistantPendingExpense | null
}

/** An expense proposed in the chat, exactly as it will be saved (built by the backend). */
export interface AssistantPendingExpense {
  id: number
  status: string
  preview: ExpensePreview
  expires_at: string
}

/** A purchase proposed in the chat, exactly as it will be saved (built by the backend). */
export interface AssistantPendingPurchase {
  id: number
  status: string
  preview: Omit<PurchasePreview, 'note'>
  expires_at: string
}

export interface AssistantReply {
  conversation: AssistantConversation
  transaction: Transaction | null
  customer_balance_paise: number | null
  replayed: boolean
  /** A read-only answer (milestone 2C); computed by the backend, never by the screen. */
  result?: AssistantResult | null
  /** Round 3: the purchase saved (or replayed) by this turn; absent when there is none. */
  purchase_result?: { purchase: Purchase; replayed: boolean } | null
  /** Round 3 Module 3: the expense saved (or replayed) by this turn; absent when there is none. */
  expense_result?: ExpenseResult | null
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

// --- Round 3 Module 2: purchases and product lines on sales ---------------------------------

export interface ProductBrief {
  id: number
  code: string
  name: string
  unit: string
}

/** A product as listed by GET /api/products (only the fields the screens use). */
export interface ProductListItem extends ProductBrief {
  is_active: boolean
  track_stock: boolean
  whole_units_only: boolean
  stock_milli: number | null
}

/** One product line in a preview. Stock is computed by the backend (integer thousandths). */
export interface LinePreview {
  product: ProductBrief
  quantity_milli: number
  line_total_paise: number
  track_stock: boolean
  stock_before_milli: number | null
  stock_after_milli: number | null
}

export interface PurchaseLineRequest {
  product_id: number
  quantity_milli: number
  line_total_paise: number
}

export type PurchasePaymentStatus = 'paid' | 'partial' | 'unpaid'

export interface PurchaseRequest {
  lines: PurchaseLineRequest[]
  paid_paise: number
  /** Required when something was paid; never assumed. UPI is declared, not verified. */
  paid_method: PaymentMethod | null
  supplier_name: string | null
  purchased_on: string | null
  note: string | null
}

export interface PurchasePreview {
  supplier_name: string | null
  purchased_on: string
  total_paise: number
  paid_paise: number
  paid_method: PaymentMethod | null
  payment_status: PurchasePaymentStatus
  outstanding_paise: number
  note: string | null
  lines: LinePreview[]
}

export interface Purchase {
  id: number
  kind: 'purchase' | 'reversal'
  supplier_name: string | null
  purchased_on: string
  total_paise: number
  paid_paise: number
  paid_method: PaymentMethod | null
  payment_status: string
  outstanding_paise: number
  note: string | null
  reverses_id: number | null
  reversed_by_id: number | null
  reason: string | null
  created_at: string
  lines: { id: number; product: ProductBrief; quantity_milli: number; line_total_paise: number; movement_id: number | null }[]
}

export interface PurchaseResult {
  purchase: Purchase
  replayed: boolean
}

// --- Round 3 Module 3: expenses and the finances report ----------------------------------------

export const EXPENSE_CATEGORIES = ['rent', 'electricity', 'salary', 'transport', 'maintenance', 'supplies', 'other'] as const
export type ExpenseCategory = (typeof EXPENSE_CATEGORIES)[number]

export interface ExpenseRequest {
  category: ExpenseCategory
  amount_paise: number
  /** Always required: an expense is money already paid, and the method is never assumed. */
  paid_method: PaymentMethod
  spent_on: string | null
  note: string | null
}

export interface ExpensePreview {
  category: ExpenseCategory
  amount_paise: number
  paid_method: PaymentMethod
  spent_on: string
  note: string | null
}

export interface Expense extends ExpensePreview {
  id: number
  kind: 'expense' | 'reversal'
  reverses_id: number | null
  reversed_by_id: number | null
  reason: string | null
  created_at: string
}

export interface ExpenseResult {
  expense: Expense
  replayed: boolean
}

/** GET /reports/finances. Net movement is recorded movement only: never cash in hand, never profit. */
export interface Finances {
  from: string
  to: string
  timezone: string
  cash_collected_paise: number
  upi_collected_paise: number
  total_collected_paise: number
  credit_given_paise: number
  cash_expenses_paise: number
  upi_expenses_paise: number
  total_expenses_paise: number
  expense_count: number
  expenses_by_category: Record<ExpenseCategory, number>
  cash_paid_to_suppliers_paise: number
  upi_paid_to_suppliers_paise: number
  total_paid_to_suppliers_paise: number
  purchases_total_paise: number
  purchases_unpaid_paise: number
  purchase_count: number
  net_cash_movement_paise: number
  net_upi_movement_paise: number
  net_total_movement_paise: number
  customers_owe_paise: number
  customers_with_outstanding: number
  owed_to_suppliers_paise: number
}

/** GET /api/auth/me and POST /api/auth/login (Round 3, Module 4). Never contains a password or token. */
export interface SignedInUser {
  user_id: number
  username: string
  shop_id: number
  shop_name: string
}

// --- Products and stock (screens added 12 Dec 2026) ---------------------------------------------

export type ProductUnit = 'piece' | 'packet' | 'kg' | 'g' | 'litre' | 'ml' | 'dozen' | 'bag' | 'bottle' | 'box'

export const PRODUCT_UNITS: ProductUnit[] = ['piece', 'packet', 'kg', 'g', 'litre', 'ml', 'dozen', 'bag', 'bottle', 'box']

/** The backend's stock status. `untracked` = stock is not counted for this product. */
export type StockStatus = 'ok' | 'low' | 'out' | 'untracked'

export interface ProductAlias {
  id: number
  alias: string
  script: string
  language: string | null
  created_at: string
}

/** A product with its stock, exactly as GET /api/products returns it. */
export interface Product extends ProductBrief {
  sku: string | null
  category: string | null
  whole_units_only: boolean
  selling_price_paise: number | null
  cost_price_paise: number | null
  track_stock: boolean
  low_stock_threshold_milli: number | null
  is_active: boolean
  aliases: ProductAlias[]
  stock_milli: number | null
  stock_status: StockStatus | string
}

export interface ProductInput {
  name: string
  unit: ProductUnit
  selling_price_paise: number | null
  cost_price_paise: number | null
  track_stock: boolean
  low_stock_threshold_milli: number | null
}

export interface StockMovement {
  id: number
  product_id: number
  kind: string
  quantity_delta_milli: number
  counted_milli: number | null
  reason: string | null
  reverses_id: number | null
  reversed_by_id: number | null
  stock_after_milli: number | null
  created_at: string
}

export interface MovementHistory {
  product: ProductBrief
  stock_milli: number | null
  movements: StockMovement[]
}

/** Opening stock, or a correction given as what was counted. One of the two shapes only. */
export type AdjustmentRequest =
  | { product_id: number; kind: 'opening'; quantity_milli: number }
  | { product_id: number; kind: 'adjustment'; counted_milli: number; reason: string }

export interface StockPreview {
  product: ProductBrief
  kind: string
  delta_milli: number
  counted_milli: number | null
  stock_before_milli: number
  stock_after_milli: number
  reason: string | null
  reverses_id: number | null
}

export interface StockMovementResult {
  movement: StockMovement
  stock_milli: number | null
  replayed: boolean
}

/** One product's SmartStock entry. Every estimate carries the backend's own explanation. */
export interface SmartStockProduct {
  product_id: number
  code: string
  name: string
  unit: string
  stock_milli: number
  low_stock_threshold_milli: number | null
  stock_status: string
  stockout: { state: string; days_remaining: number | null; estimated_date: string | null; explanation: string }
  reorder: { state: string; quantity_milli: number | null; explanation: string }
}

export interface SmartStockOverview {
  as_of: string
  summary: { tracked_products: number; low_stock: number; out_of_stock: number; reorder_recommended: number }
  products: SmartStockProduct[]
}

export interface BestSeller {
  rank: number
  product_id: number
  name: string
  unit: string
  quantity_milli: number
  sales_paise: number
}

/** GET /api/business-brain/summary: only the fields the dashboard shows. Profit is never shown. */
export interface BrainSummary {
  period: { kind: string; from: string; to: string; days: number }
  sales: { net_sales_paise: number; sale_count: number; net_repayments_paise: number }
  money: {
    cash_collected_paise: number
    upi_collected_paise: number
    total_collected_paise: number
    cash_expenses_paise: number
    upi_expenses_paise: number
    total_expenses_paise: number
    expense_count: number
    total_paid_to_suppliers_paise: number
    purchase_count: number
  }
  best_sellers: { items: BestSeller[]; sales_without_product_lines: number }
}

/** GET /api/business-performance/monthly: monthly profit and loss, all figures from the backend. */
export type PerformanceResult = 'profit' | 'loss' | 'break_even' | 'no_activity' | 'unknown'

export interface PerformanceMonth {
  month: string
  from: string
  to: string
  days: number
  days_in_month: number
  is_current: boolean
  sales: {
    net_sales_paise: number
    gross_sales_paise: number
    reversed_sales_paise: number
    sale_count: number
    reversal_count: number
    credit_paise: number
  }
  /** null when the cost of some sales is unknown (then profit is null too). */
  cost_of_goods_paise: number | null
  known_cost_of_goods_paise: number
  gross_profit_paise: number | null
  expenses: { total_paise: number; count: number; by_category: Record<string, number> }
  total_costs_paise: number | null
  net_profit_paise: number | null
  profit_known: boolean
  result: PerformanceResult
  cost_coverage: {
    sales_without_cost_paise: number
    sales_without_products: number
    lines_without_cost: number
    products_without_cost: string[]
  }
  purchases_paise: number
}

export interface PerformanceReason {
  code:
    | 'costs_unknown'
    | 'no_sales_with_expenses'
    | 'sales_up'
    | 'sales_down'
    | 'product_costs_up'
    | 'product_costs_down'
    | 'expenses_up'
    | 'expenses_down'
    | 'top_product'
    | 'sold_below_cost'
    | 'low_margin_product'
  effect: 'helped' | 'hurt' | 'info'
  amount_paise?: number
  count?: number
  current_paise?: number
  previous_paise?: number
  change_paise?: number
  percent?: number | null
  current_per_100_paise?: number
  previous_per_100_paise?: number
  per_100_paise?: number
  overall_per_100_paise?: number
  category?: string | null
  product?: string
  products?: string[]
  profit_paise?: number
}

export interface MonthlyPerformance {
  timezone: string
  today: string
  selected: PerformanceMonth
  comparison: {
    basis: 'same_days' | 'full_month'
    month: string
    from: string
    to: string
    net_sales_paise: number
    sales_change_paise: number
    sales_change_percent: number | null
    expenses_paise: number
    net_profit_paise: number | null
    profit_known: boolean
  }
  reasons: PerformanceReason[]
  months: PerformanceMonth[]
}
