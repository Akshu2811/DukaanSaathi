# DukaanSaathi Architecture

DukaanSaathi is a voice-first business assistant for Indian kirana and small-shop owners.
It supports Telugu, Hindi and English. This document records the approved architecture
and the product rules the code must follow.

## System overview

```
React + TypeScript + Vite + Tailwind (frontend/)
  - typed input (always available), voice capture, language selector (Auto / te / hi / en)
  - chat thread, confirmation card, customer candidate picker, ledger screens
        |  REST (JSON; multipart audio later)
FastAPI (backend/app/)
  api/         thin HTTP routers
  core/        config, database, language constants
  providers/   STT / TTS / LLM interfaces with mock defaults (Sarvam planned)
  modules/     one package per business domain (customers, ledger, reports in Round 2)
  assistant/   dialogue state machine + pending actions        (Phase 2)
  nlu/         LLM extractor + rule-based fallback parser       (Phase 2/3)
  i18n/        language detection, response templates          (Phase 2)
        |  SQLAlchemy 2.x + Alembic
SQLite (WAL mode; Docker named volume)
```

## Non-negotiable rules

1. **The LLM proposes and the backend decides.** The LLM only turns language into a
   structured, schema-validated proposal. It has no tools and no database access.
2. **Ledger writes happen only after explicit confirmation.** Every financial change is
   held as a server-side pending action, read back to the user in their language,
   and committed only by the confirm endpoint. Confirmation is idempotent.
3. **Money is stored as integer paise.** Floats are never used for money.
4. **Transactions are append-only.** Corrections are reversal transactions, never
   updates or deletes.
5. **The app must start without any API keys.** Typed input is always available.
6. **Response text that contains money comes from deterministic templates**, not LLM
   free text, so the amount read back is exactly what will be saved.

## Customer identification (approved)

Identification is progressive, uses exact normalized matching, and never guesses.

1. Match the exact normalized **first name**, against the canonical first name or a
   verified first-name alias.
2. If more than one customer matches, ask for the **surname**. It is matched against the
   canonical surname or a verified surname alias.
3. If more than one customer still matches, ask for the **registered mobile number**
   (exact match on the last 10 digits).
4. If the mobile number can't separate them (some have no mobile), show the candidates
   and require an explicit pick (`requires_explicit_selection`).
5. If nobody matches, offer to register a new customer or to correct the spelling.

Rules:
- If the utterance already gives a surname or mobile, the steps it answers are skipped.
- Every detail the user gives must agree with the customer.
- Transliteration and phonetic matching may only produce **suggestions**. They never
  identify, select or merge a customer automatically. Picking a suggestion needs an
  explicit confirmation, and saving the typed spelling as an alias is a separate choice.
- Customers are never merged automatically.
- **Transactions are blocked for namesakes.** If another active customer has the same
  canonical full name, sales and repayments for either customer are blocked
  (`CUSTOMER_VERIFICATION_REQUIRED`) until the shopkeeper confirms the right customer
  (`identity_confirmed: true`). The confirmation screen shows the code and mobile number.
- Every ledger row references an immutable customer ID.

### Canonical names and aliases
- `customers.first_name` and `last_name` are the **canonical names, in Latin (English)
  script**. Names are transliterated, never translated.
- A name typed in Telugu or Hindi gets a proposal from `POST /customers/transliterate`.
  The shopkeeper confirms or corrects it, and the API rejects non-Latin canonical names
  (`CANONICAL_NAME_NOT_LATIN`, with the proposal in `details`).
- On registration, the original spellings are saved as verified aliases, but only when
  `transliteration_confirmed` is true.
- The `customer_aliases` table stores verified spellings per name part (`first` / `last`),
  with their `script` (latin / telugu / devanagari), `language` (en / te / hi) and
  `normalized` form.
  - Aliases are created only after explicit confirmation (`"confirmed": true`).
  - They never change the canonical name, and the shopkeeper can remove them.
- The transliteration proposer (`customers/transliterate.py`) is a small rule-based
  Telugu/Devanagari → Latin converter. It is a proposal only, so it can be imperfect: for
  example it proposes "Reddi" where the usual spelling is "Reddy".
- Customers saved before canonical names existed may still have Telugu or Hindi names.
  The API marks them `name_needs_review`. Confirming an English name with
  `keep_previous_name_as_alias` keeps the old spelling as an alias.

### Customer updates
- `PATCH /customers/{id}` changes the canonical name and the mobile number. Aliases have
  their own endpoints.
- The customer id never changes, and no ledger row is touched. Ledger rows reference the
  id, so history simply shows the new name.
- The duplicate-name and unique-mobile rules apply to updates too. A customer can't take a
  namesake's full name without a mobile number, and can't drop the mobile number that
  separates them from a namesake.
- Registration requires a **first name and surname**. The mobile number is optional,
  **unless** another customer already has the same normalized first name and surname.
  The mobile number is then mandatory, so the customers can be told apart later.
- Mobile numbers, when present, are unique per shop.
- Every customer has a unique internal ID (an integer primary key) and a display code
  (for example `C-0007`).
- Purchases and repayments are separate transactions. They are consolidated under the
  customer ID only when the balance is calculated.

## Payments and balances (approved)

- A sale may be split into cash, UPI and credit: `cash + UPI + credit = total` (milestone
  2U; UPI is declared by the shopkeeper, never verified).
- **A repayment greater than the outstanding balance is never silently accepted.** The
  assistant asks for clarification. An advance payment (a balance below zero) is only
  possible through a separate, explicitly confirmed advance-payment workflow.
- Balance = `SUM(balance_delta_paise)` across the customer's transactions.

## Daily summary (approved)

Day boundaries use `BUSINESS_TIMEZONE` (Asia/Kolkata). The summary keeps separate
categories, so a correction never looks like an unexplained negative sale:

| Category | Fields |
|---|---|
| Sales (gross, recorded that day) | `total_sales_paise`, `cash_sales_paise`, `upi_sales_paise`, `credit_given_paise`, `sale_count` |
| Customer repayments (gross) | `repayments_paise`, `cash_repayments_paise`, `upi_repayments_paise`, `repayment_count` |
| Reversals recorded that day | `reversal_count`, `reversed_sales_paise`, `reversed_cash_sales_paise`, `reversed_credit_paise`, `reversed_repayments_paise`. These are **positive** amounts of what was undone. |
| Net (gross − reversals) | `net_sales_paise`, `net_cash_sales_paise`, `net_credit_given_paise`, `net_repayments_paise` |
| Collected | `cash_collected_paise` = net cash sales + net cash repayments. **Not cash in hand**: expenses and withdrawals aren't tracked. `upi_collected_paise` = net UPI sales + net UPI repayments (declared, not verified). `total_collected_paise` = cash + UPI. Credit is never collected money. |
| Balances | `outstanding_end_of_day_paise`, `current_outstanding_paise`, `customers_with_outstanding` |

- Repayments are never counted as sales.
- A reversal counts on the day it is recorded, and earlier days are never rewritten. A
  net figure can be negative on a day whose only activity was reversing an earlier
  sale; the reversals category explains why.

## Amount grounding validation (approved)

Before any LLM-extracted amount is accepted, the backend checks that the amount is
present in the user's utterance. The check compares **normalized numeric values**, not
literal strings. `200`, `₹200`, `Rs. 200`, `rs200`, `200/-`, `2,00`, `two hundred`,
`do sau` and `రెండు వందలు` must all ground the value 200. Number words in English,
Hindi and Telugu are normalized by the backend (Phase 2/3).

## Language strategy

- Supported: Telugu (`te` / `te-IN`), Hindi (`hi` / `hi-IN`), English (`en` / `en-IN`).
- Auto mode: language detected by STT (Sarvam returns `language_code`) or by Unicode
  script for typed text. The session language only changes on a confident detection of
  a long enough utterance. Short replies ("haan", "200") keep the current language.
- The manual selector always overrides auto mode.
- Responses are rendered in the session language from templates.

## Voice providers

- Sarvam AI is the primary candidate. See `docs/providers.md` for the verified support
  matrix.
- The browser's Web Speech API is not used (decided in 2E: in Chrome it sends audio to
  Google). Typed input always remains available.
- Providers sit behind interfaces in `backend/app/providers/base.py`, so they can be
  replaced.

## Extension strategy (Round 3)

Each business domain is a package under `backend/app/modules/<domain>/` with its own
models, schemas, service, router and (later) intent handlers. Round 3 adds new packages:
`expenses`, `inventory`, `suppliers` and `insights`, plus an extended `reports`. Each
comes with its own Alembic migration. Only Round 2 features are built now. No
speculative abstractions are added for Round 3.

## Phase 1 implementation (ledger core)

### Shops
- Every customer and transaction has a `shop_id`, and every query filters on it.
- The shop comes from the `X-Shop-Id` request header. Without the header, requests use
  the default shop (id 1), which migration 0002 creates.
- **This is demo-level shop selection, not authentication or authorization.** Any client
  that can reach the API can send any shop id. It keeps the shops' data apart, but it does
  not protect it. A production deployment needs real user authentication and per-shop
  authorization, and those are not built.

### Writes: preview, then explicit confirmation
- Each write has two endpoints:
  - `POST …/preview` validates the request and returns exactly what would be saved.
    Nothing is written.
  - `POST …` saves. It requires `"confirmed": true` and a client-generated
    `idempotency_key`.
- Retrying with the same key returns the original row (HTTP 200, `replayed: true`).
- Reusing a key for a different request returns 409.
- The Phase 2 assistant will drive the same two endpoints through its pending actions.
- `backend/app/modules/ledger/service.py` is the only code that writes financial rows.

### Ledger rules
- **Sale:** `total > 0`, `0 <= cash <= total`, `credit = total − cash`. Credit requires a
  customer. Walk-in sales have no customer and must be paid fully in cash.
- **Repayment:** the amount must be greater than 0 and no more than the outstanding
  balance. Otherwise the API returns `REPAYMENT_EXCEEDS_BALANCE` or
  `NO_OUTSTANDING_BALANCE` with the balance in `details`. Advance payments are not supported.
- **Reversal:** a new row that stores the negated amounts and the `reverses_id` of the
  original. A reason is mandatory.
  - A transaction can be reversed only once, and a reversal can't be reversed.
  - A reversal that would push a balance below zero is rejected. For example, to reverse a
    sale that has already been repaid, reverse the repayment first.
- **Balance:** `SUM(balance_delta_paise)` per customer. It is never stored and never
  computed in the frontend.

### Database protections
These back up the service rules at the database level:
- CHECK constraints on each transaction kind's amounts.
- The rule `credit_paise = 0 OR customer_id IS NOT NULL`.
- A UNIQUE constraint on `reverses_id`.
- Triggers that reject any UPDATE or DELETE on `transactions`.
- Every SQLite transaction starts with `BEGIN IMMEDIATE`, so a balance check and the
  insert that depends on it can't interleave with another request's write.

### Daily report (`GET /api/reports/daily?date=YYYY-MM-DD`)
See "Daily summary" above for the categories.
- Reversals are reported separately, as positive amounts.
- Gross sales are never reduced by a reversal; only the net figures are.

### Migrations
- `0002_customers_ledger` creates the shops, customers and transactions tables, the
  append-only triggers, and the default shop.
- `0003_customer_aliases` adds `customer_aliases`. It only adds a table, so existing
  customers, their ids and every ledger row are untouched. A test upgrades a database
  populated at 0002 and compares every row.

## Phase 2, milestone 2A: text assistant for English sales

Code: `backend/app/modules/assistant/`. Endpoints, all under `/api/assistant` and scoped by
`X-Shop-Id`:

| Endpoint | Purpose |
|---|---|
| `POST /conversations` | Create a conversation (state `idle`, `state_version` 0) |
| `GET /conversations/{id}` | Turns, step, live pending action, current card offer |
| `POST /conversations/{id}/messages` | **Exactly one** of `{"text": …}` or `{"selection": {"offer_id", "type": "candidate" or "verify_namesake", "customer_id"}}` |
| `POST /actions/{id}/confirm` | The only path that saves; idempotent |
| `POST /actions/{id}/cancel` | Saves nothing |

### Understanding (no LLM, no API key)
- `nlu/numbers.py` finds every number and keeps only money amounts. It reads ₹, Rs, `/-`,
  Indian comma grouping, decimals, "2k" and English number words, and converts digits in
  Devanagari or Telugu script. Quantities ("5 kg"), mobile numbers, dates and times are
  never treated as amounts.
- `nlu/rules.py` reads the intent, the customer name or walk-in, cue phrases and UPI
  mentions. `nlu/roles.py` links each amount to a field (total, cash, credit or upi) using
  cue words in the same clause, within 3 tokens, with no other amount in between.
- `nlu/grounding.py` labels every field as explicit, structural, an answer, or derived.
  - An amount with no role or two roles, or two amounts claiming the same field, leads to
    **one question at a time**: the total first, then the cash.
  - Before any preview: cash + credit = total, the total is above zero, and **every amount
    the shopkeeper mentioned matches a field** (otherwise `UNEXPLAINED_AMOUNT`).
  - UPI amounts are never recorded as cash. (Until 2U the assistant refused UPI; since 2U it
    records UPI as UPI, see below.)
- `nlu/confirm.py`: "yes" and "no" come from a fixed word list. Anything unclear is asked again.

### Conversation steps (`dialogue.py`)
- idle → collecting → identifying (surname, mobile, or candidate cards) → verifying (namesake
  card) → awaiting_confirmation.
- Identification reuses `customers.service.identify_customer`.
- A namesake (another active customer with the same full name) is always verified with a
  card before any preview, even after a candidate tap.
- Previews use `ledger.plan_sale`, which saves nothing.
- Any later turn invalidates the cards on screen. The offer id is the conversation id plus
  the state version that issued it.

### Confirmation (`pending.py`)
Everything below happens in ONE database transaction:
1. Read the action. Already confirmed → return the original transaction (`replayed: true`).
   Cancelled, superseded or failed → 409. Expired → mark it expired, then 409.
2. `ledger.record_sale(..., idempotency_key=action.idempotency_key, commit=False)`: the
   ledger re-validates everything, then inserts and flushes the row.
3. One conditional `UPDATE pending_actions SET status='confirmed', transaction_id=…
   WHERE id=… AND status='pending' AND expires_at > now`. If no row changes, everything
   rolls back and the turn is retried.
4. Update the conversation state with a conditional write, add the turn rows, then commit once.

If the ledger rejects the sale at step 2 (for example, a namesake was registered after the
preview), everything rolls back, and a new transaction marks the action `failed` with the
error code.

**Database rules (migration 0004):**
- `(status='confirmed') ⇔ (transaction_id IS NOT NULL)`, checked after every statement.
- `UNIQUE(transaction_id)` and `UNIQUE(shop_id, idempotency_key)`. The action's key is also
  the ledger row's key, which the ledger keeps unique too.
- A partial unique index allows only one `pending` action per conversation. A new preview
  first marks the old one `superseded`.

### Conversation state concurrency (`service.py`)
- The shop check's transaction is ended before extraction, so no lock is held while text is
  understood (or, later, while LLM and speech calls run).
- One `BEGIN IMMEDIATE` transaction then reads the **current** state, applies the turn, and
  writes it with `UPDATE … WHERE state_version = :read_version`. If that changes no rows,
  the request gets `CONVERSATION_CHANGED` and everything rolls back.
- On SQLite this lock runs concurrent turns one after another, so none is lost. Tests cover
  10 concurrent messages, 10 concurrent confirmations (one ledger row), a stale write, and
  "no lock during extraction".

### Not in 2A
Telugu and Hindi chat (the assistant says so), repayments, read-only questions, UPI, LLM
extraction, voice, and undo (reversals stay on the ledger and history screens).

## Phase 2, milestone 2B: Telugu, Hindi and payments in the chat

No database migration was needed: `pending_actions.kind` already allows `repayment`, and
`conversations.language` already existed.

### Language-specific understanding (`assistant/nlu/`)
- **`tokens.py`** keeps Telugu and Devanagari vowel signs and viramas inside words. Python's
  `\w` does not, and would split "రమేష్" into pieces. ZWNJ becomes a word break, so
  "రమేష్‌కి" is read as name + suffix. The danda `।` and joining words (और / aur / మరియు)
  are clause boundaries.
- **`lexicon.py`** holds separate English, Hindi and Telugu lists (native script and common
  romanized forms): role cues, sale-wide phrases, sale and payment verbs, name markers,
  yes/no/cancel words and hints. They are merged, so code-mixed messages work. Each list
  follows its own grammar:
  - Hindi marks the customer with postpositions (रमेश **को** / **ने** / **जी**).
    "500 **का सामान दिया**" is one sale phrase, so its "दिया" is never read as a cash payment.
  - Telugu attaches suffixes to the name (రమేష్**కి**, సురేష్ **గారు**). ఇచ్చాను ("I
    gave") describes goods given by the shop; ఇచ్చాడు / కట్టాడు ("he gave / paid") describes
    the customer paying.
- **`numbers.py`** reads amounts as integer paise, never through floats:
  - Hindi words including डेढ़ (1½), ढाई (2½), साढ़े (+½), सवा (+¼) and पौने (−¼), computed in
    quarter-rupees (साढ़े तीन सौ = 350, पौने दो सौ = 175).
  - Telugu words, including one-word hundreds (ఐదొందలు = 500), the genitives వందల / వేల
    and రెండున్నర (2½).
  - Currency words in all three languages (₹, Rs, रुपये, రూపాయలు, rupaye, rupayalu).
  - **A number word counts as money only with a scale word (sau, వంద, hundred, హజార్…) or a
    currency word**, so "दो" ("give" / two) and "ek kilo" are never amounts. Digits are
    always numbers.
- **`language.py`** decides the reply language:
  1. The app's manual choice (`language_override`).
  2. Otherwise Telugu or Devanagari script.
  3. Otherwise romanized keywords, but only with a clear margin and at least 3 words.
  4. Otherwise the conversation keeps its current language, so a reply like "500" or "ok"
     never flips it.

  Detection is pure and runs before the locked transaction.
- **`locales/en.py`, `hi.py`, `te.py`**: templates with the same names in each language. All
  money text is still built by the backend.

### Payments (repayments)
- A payment verb (paid / चुकाए / ने … दिए / కట్టాడు / తీర్చాడు) with a customer and no sale
  wording is a payment.
- Its single field is the amount received. A debt word next to the amount ("udhaar ke 300
  chukaye", "అప్పు 200 తీర్చాడు") still marks it as the payment. Two or more amounts lead to
  a question, and every amount mentioned must be the payment.
- The preview shows "Received in cash" and the balance before and after.
  `ledger.plan_repayment` validates it.
- An overpayment (`REPAYMENT_EXCEEDS_BALANCE`) is never accepted. The assistant states the
  balance and asks for the correct amount, keeping the customer.
- Confirmation uses the same atomic path as sales (`ledger.record_repayment(commit=False)`).
- **Method (until 2U):** the ledger recorded cash only and UPI was refused. Since 2U a
  repayment is cash or UPI, and the method is asked when it was not said.

### Suggestions (pulled forward from 2C, without saving spellings)
- When a name typed in another script has no verified alias, `identify_customer`'s
  suggestions (transliteration and sound) appear as cards of type `suggestion`.
- A tap is an explicit pick for this one task. Namesake verification still applies after it.
- **No alias is saved**: "remember this spelling" stays a separate, confirmed step (2C).

### Frontend
- The language selector (Auto / తెలుగు / हिन्दी / English) is sent as `language_override`;
  Auto sends none.
- In Auto mode, the UI follows the conversation's detected language.
- New: repayment preview cards, suggestion cards, and language-specific examples.

## Phase 2, milestone 2C: customer identity and read-only questions

No schema change and no migration. Proposals live in the versioned conversation state, and
`pending_actions` stays limited to sales and repayments.

### Understanding (`assistant/nlu/requests.py`, pure)
- `understand(text)` = `parse(text)` plus one request: `QueryRequest` (balance, history or
  summary), `AliasRequest`, or `RegisterRequest`. The words live in `nlu/lexicon.py`.
- A message with a money amount is never a question or a record request. It stays a sale or
  a payment ("How much? Ramesh took goods worth 500 on credit").
- Romanized question words used by only one language ("chupinchu", "kitni") count double in
  language detection, because questions are short.

### Identification
- The existing order is unchanged: first name, then surname, then mobile, then explicit pick.
  Suggestions remain suggestions.
- New: a 10-digit mobile number alone identifies a customer, by exact match within the shop
  ("What is the balance of 9876543210?", or a mobile as the answer to "Which customer?").
  Spoken groups such as "+91 98765 43210" are joined when the message holds only digits.
- Taps on customer cards are still validated against the stored offer: the current offer id,
  the offered card type, an offered customer, an active customer in this shop.

### Read-only questions
- Balance (`ledger.customer_balance`), history (`ledger.customer_ledger`, newest first with
  running balances; at most 10 rows in `result`, 5 in the message) and today's summary
  (`reports.daily_summary` for the business day in `BUSINESS_TIMEZONE`, net of reversals,
  "cash collected").
- The reply carries a structured `result`. All amounts are integer paise from these
  functions. Nothing is calculated by the dialogue, the LLM or the UI.
- A question asked while a sale or payment is open is answered only on an exact match. The
  open entry is untouched and its question is asked again.
- Namesake verification is not needed for a read, because a read changes nothing. The customer
  is still identified exactly (cards for ambiguous names).
- Questions never create or change business rows. Tests compare full snapshots of `shops`,
  `customers`, `customer_aliases`, `transactions` and `pending_actions`.

### Aliases ("we call him Ravi anna", "remember this spelling")
- The customer is the one named in the sentence, or else the current task's customer, or else
  the last customer identified in this conversation. Without one, the assistant asks.
- Honorifics (anna, akka, garu, bhai, ji, sahab…) are removed. A spelling equal to the
  canonical name or an existing alias is reported as already saved, never duplicated.
- If another active customer answers to the same first name, the proposal warns about it.
  Identification still asks which customer is meant. An alias never resolves an ambiguous name.
- After a suggestion tap, the typed spelling is kept in the conversation only, with a hint.
  "remember this spelling" then proposes it.
- Saving needs an explicit yes (typed, or a `remember_alias` tap). Saving uses
  `customers.add_alias(..., commit=False)` inside the turn's transaction. A sale or payment
  that was waiting keeps its pending action, and the yes for the alias never confirms the sale.

### Registration ("Add a new customer named Suresh Reddy")
- The assistant asks for a missing name, surname or invalid mobile.
- Telugu/Hindi names get the Latin transliteration proposal. The original becomes a verified
  alias when the shopkeeper confirms.
- Existing customers are searched first, by the English name and by the spelling as said
  (aliases). A same-name customer means a different mobile number is required. A mobile
  already registered in the shop is refused.
- Corrections before confirmation: a mobile number, "surname X", or the full name again.
- An explicit yes (typed, or a `confirm_registration` tap) calls
  `customers.register_customer(..., commit=False)`. The checks run again under the turn's lock,
  and concurrent or repeated confirmations register once.
- A sale or payment that was waiting to identify its customer continues with the new customer.
  The namesake check and the sale's own confirmation still apply.

### Frontend
- Result cards for balance, history (with an empty state) and summary. They show only the
  backend's numbers.
- Proposal cards for aliases (with the shared-name warning) and new customers (with existing
  same-name customers). Yes sends the offer's selection, and No sends `decline`.
- A "Working…" state while a reply is pending.

## Phase 2, milestone 2U: UPI as a payment method

**UPI here is a payment the shopkeeper declares was received by UPI.** DukaanSaathi does not
connect to any bank, payment app or gateway, does not generate or read QR codes, and never
verifies, detects or reconciles a UPI payment. Every screen and assistant reply that shows
UPI says it is recorded as entered and not verified.

### Ledger (migration `0005_upi_payments`)
- `transactions.upi_paise BIGINT NOT NULL DEFAULT 0`: the UPI part of a sale.
  `ck_transactions_sale_split` is now `cash_paise + upi_paise + credit_paise = total_paise`.
- `transactions.repayment_method VARCHAR(8)`: `'cash'` or `'upi'` on every repayment
  (required by `ck_transactions_repayment_amounts`) and on every reversal of a repayment
  (`ck_transactions_reversal_method`); NULL on sales and their reversals. A repayment keeps
  its amount in `repayment_paise`; `upi_paise` stays 0 on repayments.
- A reversal negates `upi_paise` too and copies the original's `repayment_method`, so the
  cash and UPI report lines net out. There is no other reversal mechanism.
- API: `SaleInput.upi_paise` (default 0) and `RepaymentInput.method` (`"cash" | "upi"`,
  default `"cash"`). Older clients that send neither keep working unchanged.
  `credit_paise`, when sent, is checked against `total − cash − UPI`. New errors:
  `UPI_EXCEEDS_TOTAL`, `PAID_EXCEEDS_TOTAL`, `INVALID_PAYMENT_METHOD`. Idempotent replays
  compare `upi_paise` and the method too.

**Migration design.** SQLite cannot alter CHECK constraints, so 0005 rebuilds `transactions`
with SQLite's documented procedure: create `transactions_new`, `INSERT … SELECT` every row
(ids, shop and customer references, amounts, notes, reversal links, reasons, idempotency
keys and timestamps unchanged), compare row counts, drop the old table, rename, and
recreate both indexes and both append-only triggers. `alembic/env.py` turns foreign keys off
on the raw migration connection before any migration transaction (dropping a referenced
table needs it; the app's own engine keeps them on). On SQLite, Alembic commits each
migration in its own transaction, so 0005 runs `PRAGMA foreign_key_check` itself, as the last
step of its upgrade and of its downgrade. A violation raises inside that transaction and
rolls the whole rebuild back: the version stays where it was, the original table, rows,
indexes and triggers are kept, and no `transactions_new` is left (tested with an orphaned
reference in both directions). A failure anywhere else in the rebuild rolls back the same
way. `env.py` also runs a final check after all migrations, but that one can only report:
by then the migrations are committed.

**Legacy repayments.** Every repayment recorded before 0005, and every reversal of one, is
backfilled as `'cash'`. That is what those rows already meant: the forms and the assistant
accepted cash repayments only (UPI was refused since 2A), and the daily summary counted
every repayment as cash collected. No amount is changed. `upi_paise` is 0 on every old row.

**Downgrade** to 0004 rebuilds the old table, but is refused while any UPI amount or UPI
repayment exists: dropping the columns would silently turn UPI money into something else.
Restore a pre-0005 backup instead.

### Daily summary
New fields: `upi_sales_paise`, `cash_repayments_paise`, `upi_repayments_paise`, their
`reversed_*` and `net_*` forms, `upi_collected_paise` and `total_collected_paise`.
- `cash_collected_paise` = net cash sales + net **cash** repayments (cash only, and still
  not cash in hand). For data recorded before 0005 this equals the old figure.
- `upi_collected_paise` = net UPI sales + net UPI repayments.
- `total_collected_paise` = cash + UPI. Credit (udhaar) is never collected money.

### Assistant
- Role cues are split: `cash` and `upi` name a method ("200 cash", "400 through UPI",
  "UPI से", "UPI ద్వారా", PhonePe/GPay/Paytm); `paid` only says money was paid ("paid",
  "दिए", "ఇచ్చాడు"). Sale-wide modes: `fully_paid` (method not said), `fully_cash`,
  `fully_upi`, `all_credit`.
- A sale is cash + UPI + udhaar = total. An amount paid without a method, "fully paid",
  a walk-in sale, or a remainder after the stated udhaar is held and the assistant asks
  **"Was ₹X paid in cash or by UPI?"**. A method is never assumed, and UPI is never
  treated as cash. An unmentioned method is 0 (`"not mentioned"` in the evidence), and
  udhaar can still be derived as total − cash − UPI.
- A repayment with no method ("Ravi paid 500") gets the same question, after the amount
  has been checked against the balance (an overpayment is explained first).
- "how much was paid now?" accepts "0" / "udhaar", "all", "200 cash", "200 by UPI" or
  "200 cash and 100 UPI".
- Corrections while a preview waits ("UPI was 500", "cash 300", "it was UPI", "actually
  300"): the task is updated, the old pending action is superseded (it can no longer be
  confirmed), and a new preview needs its own yes. A method-only correction is applied
  only when exactly one paid amount can move; otherwise the assistant asks for the amount.
- Previews and saved-payment messages show the method and the "not verified" note.
  History lines show the UPI part of sales and each repayment's method; today's summary
  shows cash, UPI and total collected.
- Pending actions saved before 2U (no `upi_paise` or `method` in their payload) still
  confirm as cash.

### Frontend
- Sale form: total, cash, UPI and optional udhaar, with "All cash", "All UPI" and "Full
  udhaar". A live line shows what is left (integer paise only; it guides the form) and
  why a breakdown cannot be saved; Review stays disabled until it can. This display hint is
  not authoritative: the backend validates the complete breakdown on its own, and only the
  backend's preview is what the shopkeeper confirms. For a walk-in sale the udhaar box is
  hidden and any value typed in it earlier is ignored (it applies again if Walk-in is
  unticked).
- Payment form: a Cash / UPI choice (cash by default). Changing it discards a reviewed
  preview.
- Transaction rows, the dashboard and the assistant cards show the UPI part, the
  repayment method and the cash / UPI / total collected split.

## Phase 2, milestone 2D: LLM extraction (Sarvam), checked by the rules

The rules (`nlu/rules.py`, `roles.py`, `grounding.py`) stay the authority. `nlu/llm.py` asks
the LLM only about a sale or payment message they cannot fully read, and uses its answer only
after checks. Extraction (rules, then the LLM) runs before the turn's database transaction,
so a slow call never holds a lock.

- **When it is asked** (`needs_model`): the message has an amount, at least 3 tokens, is not
  a 2C request or a yes/no, and either an amount has no cue word, or there is no customer name
  in a message with a sale or payment word. Answers to questions ("500", "cash", "Kumar")
  never go to it. The live evaluation consulted it for 12 of 60 messages.
- **Schema:** intent (`sale` / `repayment` / `other`), customer name, and each amount with a
  role (`total`, `cash`, `upi`, `credit`, `paid`, `unknown`). Amounts become integer paise via
  Decimal; a 0 amount is dropped; anything malformed rejects the answer.
- **Grounding:** every amount must equal a money amount `numbers.py` found in the message
  (`paanch sau` = 500). One invented amount rejects the whole answer.
- **Agreement:** where a cue word gives a role, the LLM must agree (`paid` is compatible with
  `cash` / `upi`). One disagreement rejects the whole answer.
- **Limits:** the LLM may set a role only for an amount with no cue word, and only `total`
  or `paid`. It **never decides cash or UPI**: a method it suggests becomes `paid`, so the
  assistant still asks. It **never decides udhaar**: a `credit` role from it is dropped, and
  in a sale where any field came from it, the unpaid rest is not derived as udhaar but asked
  ("₹300 is not paid yet. Is it udhaar, or was it paid in cash or by UPI?"; resolve asks
  `remainder`). The shopkeeper's own udhaar words ("baaki", "అప్పు") remain explicit cues.
  Sales the rules read on their own keep the approved 2A behaviour: udhaar = total − cash −
  UPI, shown in the preview and confirmed. A value repeated without cues gets no role. A customer name
  is used only if the rules found none and every word of it is in the message. An intent
  replaces the rules' only when theirs was a weak default: "sale" with no sale or payment
  word, or "repayment" inferred from a word like "gave" in a message with two or more amounts.
- **Evidence:** a role from the LLM has source `model`, shown as `understood from "500"` in the
  preview, distinct from cue words, answers and calculations. Every preview still needs the
  shopkeeper's explicit yes; the LLM never writes anything.
- **Failure:** no key, deadline, network or HTTP protocol error, HTTP status, credits, rate
  limit, malformed or truncated JSON, or any unexpected error in the provider or in
  `llm.improve` (a second boundary): the rule-based result is used unchanged, the message is
  kept, and nothing is saved. Only `Exception` is caught, never cancellation or shutdown.
- **Deadline:** `SARVAM_TIMEOUT_SECONDS` bounds how long the chat waits; after it the rules'
  result is used. Calls run on a dedicated pool of 4 threads (`asyncio.run` does not wait for
  it). A worker can outlive the chat's wait: socket operations time out and the body read
  checks the deadline, but DNS resolution and a slowly sent status line or headers are not
  bounded by it, so no strict worker lifetime is claimed. A bounded semaphore (released when
  each call's future is done, cancellation included) allows at most 4 busy workers; a fifth
  call is refused at once and uses the rules. Backend shutdown waits for busy workers to
  finish. Typed input always works with no key.
- **Evaluation:** see `docs/providers.md`. The application (rules plus checked LLM answers)
  fully and exactly understood 55/60 with 0 wrong fields, against 50/60 with 2 wrong fields
  for the rules alone. The model's raw answers, measured separately before any check, scored
  intent 93% and amount roles 83%; that is the model's accuracy, not the application's. The
  evaluation also led to one lexicon fix: "dues" is a payment word.
- **Remainder answers:** a reply to the remainder question may name an amount only if it is
  exactly the unpaid rest ("cash 300" for ₹300); any other amount ("cash 100", "100 udhaar")
  is not applied, and the question is asked again with the sale's amounts unchanged.

## Phase 2, milestone 2E: voice

Voice is only another input and output channel for the same assistant:
speech → transcript → **the shopkeeper reviews and edits it** → the normal chat message →
the rules and checked LLM → customer identity → preview → explicit confirmation → ledger.
A transcript is never sent automatically and can never confirm anything by itself.

- **2E-1, speech-to-text (backend, done):** `POST /api/voice/transcriptions` takes the raw
  recording and returns `{text, language, language_probability}`. It never opens a
  transaction beyond the shop check (rolled back before the upload is read), never calls the
  assistant, never stores the audio or the transcript, and never writes to the ledger.
  Uploads are checked (media-type allowlist, 2 MiB, 1 KiB minimum, container signature;
  duration and codec are not checked without a decoder). Saaras runs on its own bounded pool,
  independent of the LLM's (`app/providers/pool.py`). An in-memory limit per `X-Shop-Id`
  guards credits; it is not authentication. Details: `docs/providers.md`.
- **2E-2, text-to-speech (backend, done):** `POST /api/voice/speech {"turn_id"}` returns MP3
  for one stored **assistant** turn of the requesting shop's conversation (another shop's or
  an unknown turn: 404; a user message: 422). Text from the browser is never accepted. The
  spoken text is built on the backend from the visible reply (`voice/speech_text.py`: no
  evidence brackets, customer codes or `#` references; amounts with the backend's own digits
  and localized currency words; at most ~600 characters, cut between sentences). The turn is
  read, the transaction is rolled back, then Bulbul v4 Flash is called on its own pool (one persona
  per language, configurable). Audio is generated on demand with `Cache-Control: no-store`
  and never stored. Speech is never triggered by the chat, and it never confirms anything: a
  TTS failure (503 `VOICE_UNAVAILABLE` with a reason) leaves the stored reply, the preview
  and the ledger exactly as they were. Details: `docs/providers.md`.
- **2E-3, microphone and transcript review (frontend, done):** a microphone button in the chat
  composer, shown only when `/api/capabilities` reports speech-to-text as available.
  - Recording: `getUserMedia({audio: true})` and the browser's `MediaRecorder`, in the first
    format `MediaRecorder.isTypeSupported()` accepts from `audio/webm;codecs=opus`,
    `audio/webm`, `audio/ogg;codecs=opus`, `audio/ogg`, `audio/mp4;codecs=mp4a.40.2`,
    `audio/mp4`, `audio/aac` (all on the backend's allowlist). The recording is uploaded under
    the type the recorder reports; a type the backend does not accept is refused, never
    renamed. Elapsed time is shown; Stop and Cancel are explicit; recording stops by itself at
    **28 seconds**; under 0.7 s or empty is "nothing heard". The microphone tracks are stopped
    whenever recording ends (stop, cancel, the limit, an error, unmount, `pagehide`).
  - Requirements: a secure context (HTTPS or `localhost`; otherwise the browser hides the
    microphone and the app says so), microphone permission, and a browser with MediaRecorder.
    Denied permission, no microphone, a busy microphone, no supported format and an insecure
    page each get their own message; typing always keeps working.
  - Transcription: the raw Blob goes to `POST /api/voice/transcriptions` with its real
    `Content-Type`; the manual language is sent as `?language=`, Auto mode sends none. One
    upload at a time; an upload still running when the screen goes away is aborted. Backend
    codes (413, 415, 422, 429, 503, network) map to plain messages, never raw details. The
    audio is not kept after the upload.
  - **Review before send (safety boundary):** the transcript is put in the composer, with a
    "Check before sending" banner, the detected language (shown only; it never changes the
    language setting) and Discard. It is never sent automatically: only the Send button sends
    it, through the normal chat request, so every rule, the preview and the explicit
    confirmation apply unchanged. The edited text stays in the composer until the send
    succeeds. A transcript over 500 characters is not cut; Send stays off until it is shortened.
  - **Known gap:** the chat request has no voice field (`MessageIn` forbids extra fields), so a
    reviewed transcript is sent and stored as an ordinary typed message (`source: "text"`).
    Smallest compatible change, not made: an optional `input_mode: "text" | "voice"` on
    `MessageIn` (default `"text"`) stored as the user turn's `source`, with no effect on
    understanding or confirmation.
- **2E-4, spoken replies (frontend, done):** offered only when `/api/capabilities` reports
  text-to-speech as available.
  - **Preference:** a "Spoken replies" switch in the chat header (`role="switch"`), **OFF by
    default**. Only the switch changes it: never the microphone, never a successful reply.
    Stored as `"on"` / `"off"` in `localStorage` (`dukaansaathi.spokenReplies`), per browser
    profile on this device, like the language choice: not per shop, not synced. Absent,
    invalid or blocked storage means OFF.
  - **Which replies can be spoken:** assistant turns are not marked as previews, so the app
    decides when a reply arrives: its new assistant turns are speakable only if the reply
    leaves **no pending action**. A sale or payment preview and its "say yes to save" prompt
    are never spoken and get no audio controls; the outcome after the shopkeeper's own
    Confirm ("Saved…") is. History loaded with the page is never classified: it is not read
    and has no controls.
  - **Manual:** Play / Replay / Stop on each speakable reply, with loading, playing and error
    states. Play sends only `{"turn_id"}` to `POST /api/voice/speech` (the backend builds the
    spoken text and chooses the voice from the turn's stored language) and plays the MP3
    through one shared `<audio>` element; Replay reuses the audio already fetched.
  - **Automatic (switch ON):** the new speakable turns of each new answer are read once, in
    order (at most 3); a new answer, Stop, the microphone, a new conversation, turning the
    switch off, leaving the page or unmounting stops playback and cancels a request still
    loading. Nothing already on screen is read when the switch is turned on, and nothing is
    read after a reload. If the browser blocks autoplay, the reply shows "Tap Play"; it is not
    retried.
  - **Resources:** audio exists only as object URLs in memory, at most 5 (the oldest is
    revoked), all revoked on unmount; nothing is stored. A speech failure shows a short
    message next to the reply and never changes the text, the preview or the ledger. Speech
    never calls a confirm or cancel endpoint. The browser's Web Speech API is not used.
- **2E-5, evaluation:** static review and automated checks done. On 2026-11-30 the providers
  were switched to Sarvam for a controlled test with synthetic data (ZDR confirmation still
  pending): live spot checks of the LLM, Saaras and Bulbul passed, and the team demonstrated
  the voice flow in Chrome (English sale and repayment end to end; Hindi and Telugu balance
  lookups with spoken replies). The full synthetic fixture, native-speaker pronunciation review,
  noisy conditions and broad accent coverage are not yet evaluated. Plan, script, results and
  device checklist: `docs/voice-evaluation.md`; demo steps: `docs/voice-demo-checklist.md`.

## Implementation phases (Round 2)

| Phase | Scope |
|---|---|
| P0 | Project foundation: git, Docker Compose, FastAPI health, Vite shell, SQLite + Alembic, provider interfaces with mocks |
| P1 | Ledger core without AI: customers, sales (cash/credit split), repayments, balances, history, daily summary, REST + forms, tests |
| P2 | Typed conversation: intent schema, rule parser, dialogue manager, customer resolver, pending actions + confirm, te/hi/en templates |
| P3 | LLM extraction with validation and grounding, with fallback to the rule parser |
| P4 | Voice: recorder, Sarvam STT/TTS, auto + manual language, Web Speech fallback |
| P5 | Hardening, seed data, undo through reversal, demo script |
