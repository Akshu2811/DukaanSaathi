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

### Sarvam Zero Data Retention (vendor confirmation, effective 9 December 2026)

`Sarvam written ZDR confirmation: RECEIVED — effective 9 December 2026.` The project owner
keeps the email as the supporting evidence; it is not stored in the repository, and no account
or organisation identifier is recorded here. What follows separates what Sarvam states, what
the code was checked to do, and what DukaanSaathi itself keeps.

**1. What DukaanSaathi actually calls (checked in the code, 10 December 2026).** All three calls
are synchronous HTTPS requests from the backend to `api.sarvam.ai`, with the key only in the
`api-subscription-key` header. The browser never calls Sarvam.

| Use | Endpoint | Model (default and in the current `.env`) | Listed in the email |
|---|---|---|---|
| LLM extraction (2D) | `POST /v1/chat/completions` | `sarvam-105b` (`SARVAM_LLM_MODEL`) | Sarvam 105B, chat completions |
| Speech-to-text (2E-1) | `POST /speech-to-text` (REST, mode `transcribe`) | `saaras:v4` (`SARVAM_STT_MODEL`) | Saaras v4 |
| Text-to-speech (2E-2) | `POST /text-to-speech` | `bulbul:v4-flash` (`SARVAM_TTS_MODEL`) | Bulbul v4 Flash |

- No other Sarvam product or API is called: no batch or asynchronous jobs, no streaming or
  WebSocket speech, no translation, transliteration or language-identification API, and no
  Token Factory endpoint. `scripts/evaluate_llm.py` and `scripts/evaluate_voice.py` use the
  same three provider classes.
- Matching: the three endpoints and models above are the three the email lists by name (vendor-
  confirmed coverage). That the direct `api.sarvam.ai` REST endpoints we call are the "Sarvam Model
  APIs" the email covers is **our interpretation of the email's wording; it has not been separately
  confirmed with Sarvam**, and nothing has been independently audited.
- **Model allowlist (enforced since 10 December 2026):** when a provider is set to `sarvam`, its
  model must be exactly `sarvam-105b` (LLM), `saaras:v4` (STT) or `bulbul:v4-flash` (TTS)
  (`ZDR_MODELS` in `app/core/config.py`). Any other value (another model, a different case, extra
  spaces) stops the backend at startup with a message naming the variable; it never falls back to
  mock silently. A provider set to `mock` sends nothing, so its model is not checked. Settings
  errors never print the given values (`hide_input_in_errors`), so the key cannot appear in them.
  Adding a model is a deliberate code and documentation change.
- A provider set to `mock` (the default without a key) sends nothing to Sarvam.

**2. What Sarvam states (vendor claims, not verified by us).** For requests through the
covered Model APIs and Token Factory on or after 9 December 2026: prompts, responses, audio and
transcripts are not stored after processing and are not used for model training. ZDR does not
cover other Sarvam products or APIs not explicitly listed.

**3. What Sarvam still keeps (the email's own qualifications).**
- Usage metadata (request counts, durations, token / character counts, status codes, cost) for
  billing and usage dashboards.
- Operational logs and traces for up to 15 days, designed to contain metadata only.
- Batch / asynchronous job content, deleted within 24 hours after completion. DukaanSaathi
  makes no batch or asynchronous calls, so this does not apply to its current integration.
- The Sarvam 105B serving cache may temporarily keep processed input, usually for hours and at
  most about two weeks. This applies to our LLM calls: the chat text sent for extraction
  (which can contain customer names and amounts) may sit in that cache.
- Requests made before 9 December 2026 follow the previous settings. That includes the live
  spot checks and evaluations of 29–30 November 2026 (synthetic data only). This project has
  no record of the workspace data policy that applied to them.

**4. What DukaanSaathi itself keeps (not affected by Sarvam's ZDR).** The application does
not have zero data retention, and the confirmation says nothing about it.
- The SQLite database: shops, users (scrypt hashes), sessions (token hashes), customers and
  aliases, the ledger, purchases, expenses, stock movements, audit events (append-only), and
  the chat (`conversation_turns` keeps each message's text, including a transcript the
  shopkeeper chose to send, plus pending previews). There is no automatic deletion.
- Audio is never stored; the transcription endpoint stores neither audio nor transcript (a
  transcript is stored only if it is sent as a chat message). Spoken replies are not stored.
- Application logs: the providers never log the key, message text, audio or transcripts; the
  LLM step logs only fixed short reasons ("not used", "rejected"), error type names and Sarvam's
  HTTP status / error code. Server access logs (uvicorn) record paths and status codes.
- Backups: any copy an owner makes (such as `backend/data/dukaansaathi-backup-before-0006.db`
  or a Docker volume backup) keeps everything in the database.
- The browser's local storage keeps the conversation id, the language choice and the spoken-replies
  switch (no message text); the session cookie is HttpOnly.

**Not done:** no independent audit of the integration's end-to-end retention behaviour, and no
check of the Sarvam dashboard's workspace data policy by this project. The `evaluate_voice.py`
`--confirm-retention` gate is unchanged.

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
- **Superseded in Round 3, Module 4** (kept here as the Phase 1 record): the shop now comes from
  the signed-in session, `X-Shop-Id` must match it, and every business endpoint needs a session.
  See "Round 3, Module 4" below.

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
- API: `SaleInput.upi_paise` (default 0) and `RepaymentInput.method` (`"cash" | "upi"`).
  *(Changed 11 December 2026, QA defect D-01: `method` is now **required**. A repayment
  preview or save without it, or with any other value, is refused with 422; it was previously
  defaulted to `"cash"`, which assumed a method the shopkeeper never stated. Existing rows are
  unchanged: 0005 already gave every pre-UPI repayment `"cash"`.)* `upi_paise` on sales still
  defaults to 0.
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
- Payment form: a Cash / UPI choice. *(Changed 11 December 2026, D-01: nothing is selected at
  first; Review shows "Choose cash or UPI." and sends nothing until the shopkeeper picks one.
  Before, Cash was pre-selected.)* Changing it discards a reviewed preview.
- Chat confirmation of a stored repayment preview (`pending.confirm`): the payload carries the
  stated method. A preview stored before UPI existed has none in its payload; it is confirmed
  with the method that preview showed the shopkeeper, and refused (`INVALID_PAYMENT_METHOD`,
  nothing saved) if it showed none. The ledger service has no default either
  (`plan_repayment` / `record_repayment` require `method`).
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

## Round 3, Module 1: product and inventory foundation (implemented 2026-12-10)

Approved decisions (2026-12-10) that this module follows or prepares for:

- **Quantities are integer thousandths** (`quantity_milli`: 2500 = 2.5 kg). No floats, the same
  rule as money. `app/core/quantity.py` holds the types and `format_quantity`. A product with
  `whole_units_only` (the default for piece, packet, dozen, bag, bottle and box) accepts only
  multiples of 1000 (`QUANTITY_NOT_WHOLE`).
- **Insufficient stock blocks the change** for stock-tracked products (`STOCK_WOULD_GO_NEGATIVE`
  for adjustments in this module; Module 2 uses `STOCK_INSUFFICIENT` for sales). Products with
  `track_stock: false` never have stock movements and are never blocked.
- Purchase payment status (paid / partly paid / unpaid), password hashing (`hashlib.scrypt`) and
  the Bug 13 fix belong to Modules 2–4 and are **not** implemented yet.

### Data

Migration `0006_products_inventory_audit` adds four tables and changes no existing table:

- `products`: per shop; `name` + `name_key` (NFKC, casefolded, punctuation → space) unique per
  shop; optional `sku` (uppercase) unique per shop; `unit` (piece, packet, kg, g, litre, ml,
  dozen, bag, bottle, box); `whole_units_only`; optional selling and cost prices in paise;
  `track_stock`; optional `low_stock_threshold_milli`; `is_active`. Code shown as `P-0001`.
  Products are deactivated, never deleted.
- `product_aliases`: confirmed alternative names (Telugu, Hindi, local names), exact-match only.
- `stock_movements`: **append-only** (triggers). Stock is always the sum of a product's
  movements; there is no stored stock column to drift. Kinds: `opening` (once, positive),
  `adjustment` (signed delta, or a counted quantity that the server turns into the delta; needs a
  reason), `reversal` (undoes one opening or adjustment, once, with a reason). `purchase` and
  `sale` are already allowed by the CHECK constraint for Module 2 (SQLite cannot change a CHECK
  without a table rebuild) but nothing writes them yet.
- `audit_events`: **append-only**. Written in the same transaction as the change it describes,
  with only the changed fields in `before` / `after`. `actor_user_id` stays null until Module 4
  adds users. Round 2 operations (customers, sales, repayments) are not audited yet.
  *(Module 4 since fills `actor_user_id` from the session and audits the Round 2 writes.)*
- Database triggers refuse a product alias or stock movement whose `shop_id` differs from its
  product's shop, a second line of defence behind the shop-scoped services.
- The downgrade refuses to run while any of the four tables has rows.

### Writes

Stock changes follow the ledger pattern: `POST …/preview` computes the result and saves nothing;
the commit needs `confirmed: true` and an `idempotency_key`, runs in one `BEGIN IMMEDIATE`
transaction (so concurrent removals cannot take stock below zero), returns 201, and returns the
original movement with 200 and `replayed: true` on a retry. A key reused for a different request is
409 `IDEMPOTENCY_KEY_REUSED`. The shared helpers live in `app/core/confirmation.py` and
`app/core/idempotency.py` (the ledger's `Confirmation` schema now comes from there; its behaviour
is unchanged). Product create, update and alias changes are audited; changing a product's unit is
refused once it has movements (`UNIT_LOCKED`).

### API

`GET/POST /api/products`, `GET /api/products/low-stock`, `GET/PATCH /api/products/{id}`,
`POST /api/products/{id}/aliases`, `DELETE /api/products/{id}/aliases/{alias_id}`,
`GET /api/products/{id}/movements`, `POST /api/inventory/adjustments[/preview]`,
`POST /api/inventory/movements/{id}/reversal[/preview]`, `GET /api/audit-events`. All are scoped by
`X-Shop-Id` (demo-level shop selection, not authentication).

### Assistant: read-only stock questions

`nlu/requests.py` recognises stock questions in English, Hindi and Telugu (lexicon fields
`stock_words`, `low_words`, `product_words`, `stock_filler`) as `QueryRequest` kinds `stock` and
`low_stock`. "Which" / कौन / ఏవి are now question words, so "Which products are running low?" no
longer reads "Which" as a customer name (L4). A message with an amount, or with balance, history,
summary, customer or payment words, is never a stock question. `assistant/stock_answers.py` finds
the product only by an exact match on its name or a confirmed alias (an English singular/plural
also matches); several matches are all listed; similar names are suggestions and are never
chosen. Answers change no business data (products, stock, audit, ledger); like every chat message,
the question and reply are stored as conversation turns. A stock question during a sale or a
waiting preview answers and then repeats the open question without changing it. Hindi and Telugu reply templates need a
native speaker's review.

Not in this module: a products screen in the UI, learning product aliases in the chat, recording
stock by voice, purchases, sales that move stock, expenses, users and authentication.

## Round 3, Module 2: Bug 13, L2, L3, purchases and product lines on sales (implemented 2026-12-10)

Progress, root causes and test evidence: `docs/round-3/DukaanSaathi_Round_3_Progress.md`.

### Chat fixes

- **Bug 13.** When the assistant asks "Was ₹X paid by cash or UPI?", an amount in the answer
  must equal X. "UPI 300" to a ₹500 question is asked again (normal retry limit) and changes
  nothing.
- **L2: intents.** `rules.parse` checks explicit purchase and expense language before the Round 2
  rules (`_intent_l2`). Purchase: a first-person word with a buying verb (English: the pronoun
  within three words before the verb), a restock word, or a supplier word with a buying verb.
  Expense: rent, electricity, salary and similar words. A purchase or expense signal together
  with sale, repayment or walk-in words, or a purchase and an expense signal together, or a
  supplier word alone, is `ambiguous`. Without any of these words the Round 2 logic runs
  unchanged, including the fallback to a sale ("Ramesh 500"). Words live in `nlu/lexicon.py`
  (`first_person`, `buy_verbs`, `purchase_words`, `supplier_words`, `supplier_before`,
  `supplier_after`, `expense_words`, `strong_sale_words`). In the dialogue, `expense` and
  `ambiguous` each get their own reply (`EXPENSE_NOT_SUPPORTED`, `AMBIGUOUS_ENTRY` in
  `locales/{en,hi,te}.py`) and save nothing (Module 3 removed `EXPENSE_NOT_SUPPORTED`: `expense`
  now starts the chat expense flow, see "Round 3, Module 3"); an entry in progress keeps its question. `purchase`
  starts a chat purchase (see "Chat purchases" below). A product name and an amount never make a
  purchase.
- **L3: quantities.** A unit word may follow up to two product words ("3 Maggi packets"), bulk
  units are recognised in three languages, and an amount followed by a unit-price word
  (`UNIT_PRICE_WORDS`: each, per, प्रति, చొప్పున…) is never a quantity and never the total: the
  chat asks for the total. The chat never multiplies.
- Round 2 baseline: `tests/fixtures/round2_intent_baseline.json` (914 phrases from the Round 2
  parser at `9054c18`) must still parse the same, except the L4 "Which" change.

### Data (migration `0007_purchases_sale_lines`)

- `purchases`: `kind` purchase or reversal, `supplier_name` (free text), `purchased_on` (a date;
  default today in the business timezone, never in the future), `total_paise`, `paid_paise`,
  `paid_method` (cash/UPI, required exactly when something was paid), `payment_status`
  (paid/partial/unpaid, CHECKed against the amounts), `reverses_id`, `reason`,
  `idempotency_key` (unique per shop). Outstanding = total − paid; supplier accounts and later
  supplier payments are not modelled.
- `purchase_lines` and `sale_lines`: product, `quantity_milli`, `line_total_paise`, and the stock
  movement they made (`movement_id`, NULL for products that do not track stock).
- All three are append-only (triggers); lines must belong to the same shop as their purchase or
  ledger transaction and their product (triggers). `transactions` and `stock_movements` are
  unchanged; stock movements of kind `purchase` (+) and `sale` (−) are now written.
- The downgrade refuses while any of the three tables has rows.

### Writes

`inventory/lines.py` plans lines (active product of this shop, whole units where required, one
line per product, at most 50) and writes their movements in the caller's transaction.

- Purchases (`purchases/service.py`): preview, then a confirmed idempotent commit that writes
  the purchase, its lines, the movements and an audit event together. A reversal negates the
  amounts and takes the goods back out of stock, refused with `STOCK_WOULD_GO_NEGATIVE` if they
  were already sold or adjusted.
- Sales (`sales/service.py`, called only by the ledger): optional `lines` on the ledger sale.
  Lines must add up to the total; a stock-tracked product cannot be sold beyond its stock
  (`STOCK_INSUFFICIENT`); untracked products sell freely. The sale, its lines, its movements and
  an audit event are one transaction. An idempotent replay compares the lines. Reversing the
  sale adds reversal movements that restore stock. A sale without lines runs exactly the Round 2
  code, never reads `sale_lines`, and its responses omit the `lines` / `sale_lines` keys.
- The chat (`assistant/sale_lines.py`) adds one product line to a sale only when the message has
  exactly one quantity and its other words exactly match one active product; the line's total is
  the sale total. The pending action's payload gets `lines` only then, so Round 2 payloads are
  unchanged. `pending.confirm` remains the only chat path to `ledger.record_sale`.

### API

`POST /api/purchases[/preview]`, `GET /api/purchases`, `GET /api/purchases/{id}`,
`POST /api/purchases/{id}/reversal[/preview]`; optional `lines` on
`POST /api/ledger/sales[/preview]`. Scoped by `X-Shop-Id` (demo-level, not authentication).

### Frontend

`src/features/purchases/PurchasesScreen.tsx` (`#/purchases`): product lines, supplier, amount paid
now, payment method (no default; required when something was paid), optional date; the server's
preview (status, outstanding, stock after) is confirmed with an idempotency key. The chat's sale
card lists product lines. Quantities are typed as text and parsed to thousandths without floats
(`parseQuantityToMilli`).

Not in this module: supplier accounts and payments, several products in one chat sale or
purchase, a product management screen, expenses, users and authentication.

### Chat purchases (migration `0008_pending_purchases`, approved as "Option B")

The Round 2 `pending_actions` table could not hold a purchase: its CHECKs allow only `kind` sale
or repayment, and a confirmed action must point to a ledger transaction. SQLite cannot change a
CHECK without rebuilding the table, so instead of rebuilding a working Round 2 table, chat
purchases use a separate, additive table. `pending_actions`, `pending.py`, the Round 2 confirm
and cancel endpoints and the Round 2 response fields are unchanged.

- **Data.** `pending_purchases`: shop, conversation, `status` (pending / confirmed / cancelled /
  expired / superseded / failed), `payload` (the arguments for `purchases.record_purchase`,
  including the date shown), `preview`, `idempotency_key` (unique per shop), `purchase_id`
  (unique, FK to `purchases`), `error_code`, `expires_at`, `created_at`, `resolved_at`. CHECK:
  confirmed <=> `purchase_id` IS NOT NULL. Partial unique index: one pending row per
  conversation. Triggers (on the new table only): a pending purchase cannot be inserted while
  the conversation has a pending sale or repayment, and its conversation must be in the same
  shop. The downgrade refuses while the table has rows.
- **One open preview per conversation, across both tables.** `pending_purchases.create`
  supersedes a live sale / repayment preview and a live purchase preview first; the dialogue's
  sale / repayment hold supersedes a live purchase preview first; `_supersede_pending` and
  "cancel" act on both. All of this runs inside the turn transaction (`BEGIN IMMEDIATE`). The
  conversation state keeps `pending_purchase_id` next to `pending_action_id`; at most one is set.
- **Why simultaneous requests cannot leave two open previews** (approved as "Option C": a test,
  no trigger on `pending_actions`). Only `pending.create` and `pending_purchases.create` insert
  previews, and both run only inside `service._run_turn`. (1) Every transaction starts with
  `BEGIN IMMEDIATE`, so turns are serialized: a second turn waits for the first to commit and then
  reads the committed state and rows. (2) Each creator supersedes every open preview of the
  conversation in both tables by conversation id, not by the state's stored id. (3) The state is
  written with `WHERE state_version = :read_version` in the same transaction, so a turn that read a
  stale version rolls back completely, its preview included (`CONVERSATION_CHANGED`; the message
  can be sent again). `tests/test_chat_purchase_races.py` proves this with real threads.
- **Known limitation.** The database refuses a pending purchase beside a pending sale or
  repayment (0008's trigger), but not the reverse: `pending_actions` has no trigger, by decision.
  A write that bypasses the app (a script, a manual SQL insert) could add a sale preview beside an
  open purchase preview. Every app path goes through a turn, so the app never does this; the
  race test documents the gap (`test_direct_database_writes_are_guarded_in_one_direction_only`).
- **Dialogue** (`assistant/purchase_flow.py`). Explicit purchase language (L2 `purchase`
  intent) starts a purchase, replacing any entry in progress or open preview. It asks, one
  question at a time: the product (exact name or confirmed alias only), the quantity, the total
  (taken from the message only when there is exactly one amount and no unit price), the amount
  paid now ("nothing" = unpaid; more than the total is asked again), and cash or UPI when
  something was paid and the method was not said (an amount in that answer must be the one
  asked about). The preview is planned by `purchases.plan_purchase`. The LLM is not used.
- **Confirmation** (`assistant/pending_purchases.py`), the same protocol as `pending.confirm`:
  read the action (confirmed → replay the purchase; other non-pending → report; expired →
  expire), call `purchases.record_purchase(..., idempotency_key=action key, commit=False)`, then
  one conditional UPDATE sets `confirmed` and `purchase_id` together only if the action is still
  pending and unexpired. A conflict retries the turn (`RetryTurn`); a validation error marks the
  action `failed` (`PurchaseConfirmFailed`). The turn commits once.
- **API.** `POST /api/assistant/purchase-actions/{id}/confirm` and `/cancel` (ids are
  `pending_purchases` ids; the Round 2 `/api/assistant/actions/{id}/...` endpoints accept only
  `pending_actions` ids). A typed yes / no works through the messages endpoint.
  `ConversationOut.pending_purchase` and `AssistantReply.purchase_result` are left out of the
  response when empty, so Round 2 responses keep their exact shape.
- **Frontend.** `PendingPurchaseCard.tsx` in the chat shows the server's preview (supplier,
  item, stock after, total, paid now with method, still to pay; UPI shown as declared, never
  verified) and uses the purchase endpoints. A reply that leaves a purchase preview is never
  spoken.

## Round 3, Module 3: shop finances: expenses and the finances report (implemented 2026-12-10)

Module 3 extends the existing application: the expense intent (L2) already existed and answered
"not available yet"; the audit service, idempotency helpers, business-day helpers, purchases (paid
and outstanding amounts) and the chat preview protocol are reused unchanged. No Round 2 table is
changed and no table is rebuilt.

Decisions taken in this module (explained before it was built, awaiting review):

- **An expense is money already paid out**, in cash or UPI. The method is required and never
  assumed; UPI is declared, never verified. Unpaid bills are out of scope, like supplier accounts.
  Stock bought for resale is a purchase (Module 2), not an expense.
- **Fixed categories** so reports can group them: rent, electricity, salary, transport,
  maintenance (shown as "Repairs"), supplies (shown as "Shop supplies"), other. An optional note keeps the detail.
- **The Round 2 daily summary is not changed.** Its whole response is pinned by `test_reports.py`
  and read by the dashboard. Money going out is reported by a new endpoint instead of new fields
  (this replaces the Day 1 idea of adding `expenses_*` fields to the daily summary).
- **No profit figure.** Purchases are stock bought, not the cost of goods sold, so "sales −
  purchases − expenses" would mislead. The report gives recorded movements, never "cash in hand".
- **Customer deactivation** (listed as "if approved" in the Day 1 plan) was never approved and is
  not built. It stays an open decision.

### Data (migration `0009_expenses`)

- **`expenses`**: id, shop_id, kind (`expense` / `reversal`), category, amount_paise (BIGINT),
  paid_method (`cash` / `upi`, NOT NULL), spent_on (date), note, reverses_id, reason,
  idempotency_key, created_at. CHECKs: category in the list; method cash or UPI; an expense has
  amount > 0 and no reverses_id / reason; a reversal has amount < 0, a reverses_id and a reason.
  UNIQUE (shop_id, idempotency_key); UNIQUE reverses_id (one reversal per expense); index
  (shop_id, spent_on, id).
- Triggers: append-only (UPDATE and DELETE refused); a reversal must be in the same shop as the
  expense it reverses. The downgrade refuses while rows exist.

### Writes and API

- `POST /api/expenses/preview` (saves nothing), `POST /api/expenses` (`confirmed: true` and an
  idempotency key; same key + same request = replay, 200; same key + different request = 409
  `IDEMPOTENCY_KEY_REUSED`), `GET /api/expenses` (newest first, `before_id` paging),
  `GET /api/expenses/{id}`, `POST /api/expenses/{id}/reversal/preview` and
  `POST /api/expenses/{id}/reversal` (reason required; `ALREADY_REVERSED`,
  `CANNOT_REVERSE_REVERSAL`). Another shop's expense is 404 `EXPENSE_NOT_FOUND`.
- Errors: `EXPENSE_DATE_IN_FUTURE`; schema errors (422) for an unknown category, a missing or
  unknown method, zero, a float, a numeric string or more than ₹1 crore.
- Every expense and reversal writes an audit event (`expense.recorded`, `expense.reversed`) in
  the same transaction.

### The finances report (`GET /api/reports/finances?from=&to=`)

Read-only, `reports/finances.py`. Defaults to today (business timezone); `from` > `to` is
`REPORT_RANGE_INVALID`; more than 366 days is `REPORT_RANGE_TOO_LONG`. Every source table is
append-only with negated reversal rows, so a plain SUM over a period is already net.

| Field | Calculation |
|---|---|
| `cash_collected_paise` / `upi_collected_paise` | Σ cash (or UPI) part of sales and reversals + Σ cash (or UPI) repayments and their reversals, by `occurred_at` in the business days. The same figures as the daily summary for one day (tested). |
| `credit_given_paise` | Net udhaar given. Not money collected. |
| `cash_expenses_paise` / `upi_expenses_paise`, `expenses_by_category` | Σ `amount_paise` of expenses and their reversals with `spent_on` in the range, by method / category (every category listed). |
| `cash_paid_to_suppliers_paise` / `upi_…` | Σ `paid_paise` of purchases and their reversals with `purchased_on` in the range, by method. |
| `purchases_total_paise`, `purchases_unpaid_paise` | Value of goods bought; the part left unpaid. |
| `net_cash_movement_paise` | cash collected − cash expenses − cash paid to suppliers (same for UPI). Recorded movement only: opening cash, withdrawals and anything unrecorded are unknown, so this is **not cash in hand**. It can be negative. |
| `customers_owe_paise` | Customer credit owed now (the Round 2 outstanding calculation). |
| `owed_to_suppliers_paise` | Σ (total − paid) over all purchases now: unpaid amounts as recorded at purchase time (later supplier payments are not tracked). |

Which day a row counts on: ledger rows by the day they were recorded (a ledger reversal counts
on its own day, as in Round 2); expenses and purchases by their own date (`spent_on`,
`purchased_on`), and their reversals copy that date, so a correction changes the day the expense
or purchase happened.

### Chat expenses (migration `0010_pending_expenses`)

- **Starting.** Only the existing explicit expense words (`expense`, `rent`, `kharcha`, `किराया`,
  `అద్దె`, …) start an expense; this replaces the Module 2 "not available yet" reply. Category
  words (`lexicon.EXPENSE_CATEGORY_WORDS`: transport, repair, auto, …) only choose the category,
  so the Round 2 intent of messages without expense words is unchanged (the pinned baseline
  still passes). Mixed sale / purchase / expense signals are still `AMBIGUOUS_ENTRY`.
- **Questions** (`assistant/expense_flow.py`), one at a time: the category (exactly one category
  word; none or two = ask), the amount (exactly one amount), cash or UPI (never assumed; an
  amount in the answer must be the amount asked about). While an expense is being collected,
  "rent" is the answer to "what was it for?", not a new expense; a message with a category and an
  amount starts a new one. Three unusable answers start over. Chat expenses are dated today.
- **Preview and confirm.** `pending_expenses` (status, payload, preview, idempotency key
  `asst-e-…`, expense_id, expiry) with the same protocol as `pending_purchases`: replay,
  not-pending, expiry, `expenses.record_expense(commit=False)`, then one conditional UPDATE sets
  `confirmed` and `expense_id` together; `ExpenseConfirmFailed` marks it failed; conflicts retry
  the turn. Endpoints `POST /api/assistant/expense-actions/{id}/confirm|cancel`; response fields
  `pending_expense` and `expense_result` are left out when empty.
- **One open preview across three tables.** Every preview creator supersedes open previews in
  `pending_actions`, `pending_purchases` and `pending_expenses` by conversation id, inside the
  serialized turn transaction. Database rules added by 0010: a pending expense is refused beside
  an open sale / repayment or purchase preview; a pending purchase is refused beside an open
  expense preview (a new trigger on the Round 3 `pending_purchases` table; the table is not
  rebuilt). As decided in Option C, the Round 2 `pending_actions` table has no trigger: a direct
  database write could add a sale preview beside a purchase or expense preview; the app cannot.
- **Frontend.** `#/expenses` (`ExpensesScreen.tsx`, linked from the dashboard): category buttons
  and cash / UPI with no default, optional date and note, server preview, Confirm with an
  idempotency key, recent expenses, and a "Money in and out" card (today or this month, the month
  taken from the server's business date) that shows the backend figures with the notes "not cash
  in hand" and "not profit". `PendingExpenseCard.tsx` in the chat. A reply that leaves an expense
  preview is never spoken.

## Round 3, Module 4: authentication, shop isolation and audit of Round 2 writes (implemented 2026-12-10)

Scope: the Day 1 plan's Module 4, reconciled before any code changed (progress log, "Module 4:
scope reconciliation"). Decisions approved by the user on 2026-12-10: login is always required;
two additive same-shop triggers on Round 2 tables (L6); shops and owners are created only by a
command-line script (L5). Every manual check is still pending.

### Components

| Piece | Responsibility |
|---|---|
| `app/modules/auth/passwords.py` | `hashlib.scrypt` hashing: 16-byte random salt per password, stored as `scrypt$n$r$p$salt$hash`, verified with `hmac.compare_digest`. Each hash carries its own cost. Passwords 8–128 characters |
| `app/modules/auth/service.py` | Create users (and shops with owners), reset passwords, activate / deactivate, login, look up a session, logout. Every write audited in the same transaction |
| `app/modules/auth/throttle.py` | In-memory, per-process failed-login lockout per username (default 5 failures in 15 minutes); only failures count; checks in progress per username are coordinated so failures never exceed the limit; bounded memory |
| `app/modules/auth/dependencies.py` | `get_current_user`: reads the `ds_session` cookie, finds a live session (not revoked, not expired, user active), else 401 `NOT_AUTHENTICATED`; puts the user id on `db.info` for audit actors |
| `app/modules/auth/router.py` | `POST /api/auth/login`, `POST /api/auth/logout`, `GET /api/auth/me` |
| `app/modules/shops/deps.py` | `get_shop_id` now returns the session's shop; an `X-Shop-Id` naming any other shop is 403 `SHOP_ACCESS_DENIED` |
| `app/core/origin.py` | Refuses POST / PUT / PATCH / DELETE whose `Origin` is neither in `CORS_ORIGINS` nor the request's own host, or, with no `Origin`, whose `Sec-Fetch-Site` is `cross-site` / `same-site` (403 `ORIGIN_NOT_ALLOWED`) |
| `scripts/manage_users.py` | `create-owner`, `create-shop`, `reset-password`, `deactivate`, `activate`, `list`. Password typed at a hidden prompt (twice, the default) or piped with `--password-stdin` (not hidden if typed at a terminal; the script warns); never an argument; never printed. `create-shop` refuses an existing shop name unless `--allow-duplicate-name` |

### Request flow

1. The Origin check runs first (outermost middleware), then CORS.
2. `/api/health`, `/api/capabilities` and `/api/auth/*` are open. Every other router is included
   with `dependencies=[Depends(get_current_user)]`, and every business route also uses `ShopId`,
   which depends on the same user (FastAPI caches it per request: one session lookup).
3. `get_current_user` hashes the cookie token (SHA-256) and looks it up with its user.
4. `get_shop_id` returns `user.shop_id`. Every query is filtered by it, as before.
5. Writes call `audit.record`, which takes the actor from `db.info["actor_user_id"]`.

### Data (migrations 0011, 0012 and 0013)

| Table | Columns and rules |
|---|---|
| `users` (0011) | `id`, `shop_id` → shops, `username` (UNIQUE, lowercase, 3–32 of `a-z 0-9 . _ -`), `password_hash`, `is_active`, `created_at`. One shop per user; a username names exactly one shop |
| `sessions` (0011) | `id`, `token_hash` (UNIQUE, SHA-256 hex of the cookie token), `user_id` → users, `created_at`, `expires_at`, `revoked_at`. Revoked, never deleted |
| 0012 triggers | `trg_transactions_same_shop_customer`, `trg_transactions_same_shop_reversal`, `trg_customer_aliases_same_shop`: BEFORE INSERT, refuse a row whose customer (or reversed row) is in another shop. No rebuild; existing rows untouched; `pending_actions` excluded (Option C) |
| `shop_name_keys` (0013) | `name_key` (PRIMARY KEY: the shop name with spacing collapsed and case folded), `shop_id` → shops (UNIQUE), `created_at`. Inserted with the shop in one transaction; the override never takes over an existing claim. Backfill claims existing names, oldest shop first; existing duplicates are kept, not renamed. The Round 2 `shops` table is unchanged |

0011's downgrade refuses while `users` has rows (dropping them would lock every owner out);
0012's downgrade drops the three triggers only; 0013's drops `shop_name_keys` (derived from `shops.name`). No Round 2 table is rebuilt or altered.

### Sessions

- Token: `secrets.token_urlsafe(32)` (256 bits), only its SHA-256 stored. Cookie `ds_session`:
  HttpOnly, SameSite=Lax, Path=/api, Max-Age = `AUTH_SESSION_HOURS` (default 12, absolute,
  not sliding), `Secure` when `AUTH_COOKIE_SECURE=true` (off by default because the local demo
  runs on plain http; turn it on behind HTTPS).
- Logout sets `revoked_at` (a copied cookie stops working) and clears the cookie. Resetting a
  password or deactivating a user revokes all their sessions; a deactivated user's session is
  also refused at lookup.
- Login answers an unknown username, a wrong password and an inactive user with the same
  401 `LOGIN_FAILED`, and verifies a hash in every case (a dummy hash for unknown users), so
  neither the body nor the timing says which. While locked, 429 `LOGIN_LOCKED`, even with the
  right password. The login body has no length limits in the schema (a validation error would
  echo the password); the service bounds the work instead.
- A username that cannot exist (not 3–32 of `a-z 0-9 . _ -`, or more than 64 characters typed) is
  answered `LOGIN_FAILED` at once: no lockout entry, no audit row, no hash (the format is public,
  so this reveals nothing).

### Login lockout (corrected after the Module 4 verification pass)

- Policy: 5 failed attempts per username in 15 minutes (`AUTH_MAX_FAILED_LOGINS`,
  `AUTH_LOCKOUT_MINUTES`); then 429 until the oldest attempt leaves the window; a success clears it.
- Concurrency (final design, second correction pass): only FAILED attempts count, and a success
  never counts. Per username, a check is admitted only while `failures + checks in progress < 5`
  (any check in progress might fail). An attempt that cannot be admitted yet WAITS until one in
  progress finishes, then re-checks; it is refused (429) only if 5 failures are really recorded.
  `finish` records the outcome: failure +1, success clears. So 20 simultaneous wrong passwords give
  exactly 5 `LOGIN_FAILED` and 15 `LOGIN_LOCKED`, and 10 simultaneous correct logins all succeed
  (`test_simultaneous_correct_logins_all_succeed`). An unexpected error during a check counts as a
  failure (fail closed). The login reads the user, ends that database transaction, and only then
  hashes, so no attempt holds the SQLite write lock during the 0.37 s hash.
- History: the first version checked, hashed, then recorded (20 simultaneous wrong passwords were
  all evaluated). The first correction counted every attempt before its check, which refused more
  than 5 simultaneous *correct* sign-ins; that contradicted the approved "five FAILED attempts"
  policy and was replaced by the design above.
- Superseded on 10 December 2026: "no separate admission limit" was true until the login
  admission gate below (4 running, 64 waiting, 503 `LOGIN_BUSY` beyond) was approved and added.
- Audit: each evaluated failure is one event; a lockout adds ONE `locked` event, not one per
  refused attempt. Unknown but well-formed usernames are still audited (no shop).
- Memory: at most 5 failure times per username; expired usernames are swept (at most once a minute);
  at most 10,000 usernames with failures are tracked, the least recently failed dropped first.
- **Limitation:** the counts live in one backend process. With several processes (uvicorn
  `--workers N`) each counts separately (5 × N attempts per window; a probe with two app instances
  accepted 10), and a restart clears them. Docker Compose runs one process. A shared store or a
  reverse-proxy rate limit is needed before running several workers.

### Login admission (concurrency and queue limits; final pass, approved 10 December 2026)

Why: each scrypt check needs 128 MiB and about 0.37 s. `login` used to be a synchronous route in
AnyIO's shared pool of 40 worker threads, so a burst could run 40 hashes at once (about 5 GB on a
15.4 GB laptop) and hold threads every synchronous business route needs.

- `login` is now an async route. `auth/gate.py` (`LoginGate`) decides admission first, holding no
  thread: at most **4** admitted logins run at once (`AUTH_LOGIN_CONCURRENCY`, 1–16), at most **64**
  more wait in arrival order (`AUTH_LOGIN_QUEUE`, 0–1024), so at most **68** are admitted.
- Overflow: any further login gets **503 `LOGIN_BUSY`** with **`Retry-After: 2`** at once, before
  anything else: no database session, no password check, no lockout change, no audit event, no
  cookie. The sign-in screen says "Too many sign-ins at once" (en / hi / te; Hindi and Telugu
  wording PENDING native review). Simultaneous correct logins are never refused while there is room.
- Admission is one check-and-increment under a `threading.Lock` (never held across an `await`), so no
  race admits a 69th. A waiting login is an asyncio future, not a thread. A running login runs
  `service.login` (database read, lockout, hash, session) in a worker thread under a private
  one-token limiter, so it never borrows the shared pool's 40 tokens.
- Every admitted login gives its place back on success, refusal (401 / 429), an unexpected error,
  and cancellation or a timeout while waiting or running. A cancelled running check keeps its
  place until its thread finishes, so no more than 4 hashes ever run. A place freed while its
  next waiter is being cancelled is passed on, not lost.
- Memory: hashing is bounded to about 4 × 128 MiB. Measured (manual script, real cost N=2^17):
  40 simultaneous logins all succeeded in 6.64 s with a process peak of 598 MiB (before: about
  2.5 GB for 20 hash checks at once, about 5 GB for 40).
- The lockout (5 failures in 15 minutes per username) is unchanged and runs inside each admitted login.
- **No global login rate limit.** With the gate, CPU and memory stay bounded at any request rate.
  A per-client limit cannot work here: every browser request reaches the backend through the Vite
  proxy (or, in Docker, the frontend container), with no trusted `X-Forwarded-For`. A single global
  limit would let one attacker keep every owner from signing in, which is worse than the queue.
- **Limitation: password spraying** (one or two guesses against each of many usernames) is not
  limited beyond the per-username lockout and the scrypt cost. A per-client limit behind a reverse
  proxy that supplies trusted client addresses is the production fix. The gate is per process and in
  memory, like the lockout.

### Write requests and `Origin` (complete handling)

| Request | Result |
|---|---|
| No `Origin`, no `Sec-Fetch-Site` (curl, scripts, API clients) | allowed; still needs a session |
| No `Origin`, `Sec-Fetch-Site: cross-site` | 403 `ORIGIN_NOT_ALLOWED` |
| No `Origin`, `Sec-Fetch-Site: same-site` | 403 `ORIGIN_NOT_ALLOWED` |
| No `Origin`, `Sec-Fetch-Site: same-origin` or `none` | allowed |
| `Origin` = a `CORS_ORIGINS` entry, or the request's own scheme + host | allowed |
| Any other `Origin` (another site, a lookalike, `null`, a non-http scheme) | 403 `ORIGIN_NOT_ALLOWED` |
| GET / HEAD / OPTIONS | not checked (they change nothing; CORS hides cross-site answers) |

### Missing `Origin` header (policy review)

Browsers send `Origin` on every cross-site POST / PUT / PATCH / DELETE and on same-origin fetch
writes, so a write without it is normally a non-browser client (curl, scripts, tests). Those stay
allowed: they cannot carry a victim's cookie and still need a session. In addition, a write without
`Origin` whose browser-set `Sec-Fetch-Site` is `cross-site` or `same-site` is refused;
`same-origin` and `none` pass. SameSite=Lax remains the first layer.

### Production security requirements

| | Local development (default) | Production (required) |
|---|---|---|
| Transport | plain `http://localhost:5173` or a LAN address | HTTPS only, in front of the backend |
| `APP_ENV` | `development` | `production` |
| `AUTH_COOKIE_SECURE` | `false` (else the browser drops the cookie on HTTP) | `true`, **enforced**: startup fails otherwise |
| `CORS_ORIGINS` | `http://localhost:5173` | the real `https://` origin(s), **enforced**: startup fails on any `http://` |
| Processes | one (Docker Compose) | one, or a shared lockout store / proxy rate limit before adding workers |
| Owners | `scripts/manage_users.py` (hidden prompt) | the same; `--password-stdin` only from a pipe |
| Backups | before every migration | the same |

`Settings` refuses to build with `APP_ENV=production` and an insecure cookie or an `http://`
origin, so the backend cannot silently start that way. In development, an `https://` origin with
`AUTH_COOKIE_SECURE=false` logs a warning at startup. Not provided by this prototype even in
production mode: HTTPS termination itself, MFA, a shared lockout store, monitoring.

### Audit

| Action | Written by | Notes |
|---|---|---|
| `auth.login`, `auth.logout` | auth service | `after: {session_id}` |
| `auth.login_failed` | auth service | `after: {reason}`: `unknown_user` (shop empty, so no shop can read it), `wrong_password`, `inactive_user`, `locked`. Never the attempted password or an unknown username |
| `user.created`, `user.password_reset`, `user.deactivated`, `user.activated`, `shop.created` | auth service / script | Never a hash |
| `customer.created`, `customer.updated` (changed fields only, plus `aliases_added`), `customer.alias_added`, `customer.alias_removed` (the deleted alias in `before`) | customers service | Same transaction as the change |
| `ledger.sale_recorded`, `ledger.repayment_recorded`, `ledger.reversal_recorded` | ledger service | The row's non-zero money fields, method, reversed id and reason |

A replayed idempotent request writes nothing, so it adds no event. A refused request raises
before writing. If the audit insert itself fails, the whole transaction (the ledger row too)
rolls back (tested). Chat confirmations call the same services with `commit=False`, so their
audit rows commit atomically with the confirmation. Round 3 writes (products, stock, purchases,
expenses) were already audited; they now get `actor_user_id` too.

### Isolation

- Every business route is reached only with a session, and the shop is the session's.
  `tests/test_authorization.py` enumerates all 62 routes from the OpenAPI schema: 58 need a
  session (401 without one, with a forged token, after expiry or after logout, each checked on all 58
  routes); every non-auth route
  refuses a foreign `X-Shop-Id` (403); every one of the 29 routes with an id returns 404 for
  another shop's id and changes nothing; every list or report of another shop shows none of the
  first shop's data.
- The database checks shop consistency on every Round 3 table and, since 0012, on new
  `transactions` and `customer_aliases` rows.

### Contract changes (approved as part of the decision to always require login)

- Every business endpoint returns 401 `NOT_AUTHENTICATED` without a session. Once signed in,
  request and response bodies are unchanged.
- An `X-Shop-Id` that is not the session's shop: 403 `SHOP_ACCESS_DENIED` (previously a
  different existing shop was served, and a missing one was 404 `SHOP_NOT_FOUND`).
- `GET /api/shops` returns only the signed-in shop (same list shape); `POST /api/shops` is gone
  (405).
- A cross-site write: 403 `ORIGIN_NOT_ALLOWED`.
- The daily summary, every Round 2 body, confirmation, cancellation and idempotency are unchanged.

### Frontend

`src/features/auth/` (`useAuth`, `SignInScreen`). The app asks `GET /auth/me`; until it succeeds
only the sign-in screen (and the language choice) is shown, and no business request is sent. Any
401 from a business request returns to sign-in with "You were signed out". The header shows the
shop and user, with Sign out (server revocation, then the stored conversation id is forgotten on
this device). The password is never stored; a rejected one is cleared from the form. Hiding
screens is not the security: the server checks every request. The Vite proxy keeps the browser's
`Host` (`changeOrigin: false`) so the Origin check accepts the app reached on a LAN address.

### Limitations

- Local HTTP: the cookie is not `Secure` unless `AUTH_COOKIE_SECURE=true` (required, and enforced,
  with `APP_ENV=production`). No password change in the app (the script resets it), no MFA, one
  owner role; several owners per shop are allowed.
- The lockout, the login admission gate and the voice limits are in memory per process (several
  workers each count separately; a restart clears them).
- No global login rate limit (see "Login admission"); password spraying across many usernames is
  limited only by the per-username lockout, the 4-at-once gate and the scrypt cost.
- `create-shop` refuses a duplicate shop name (case and spacing ignored; 409 `SHOP_NAME_TAKEN`) unless
  `--allow-duplicate-name`; the shop and its owner are saved together or not at all. The database
  guarantees it (0013, `shop_name_keys`): of two commands run at once, only one can commit.
- `unknown_user` failed-login events have no shop, so no owner sees them through the API.
- An existing database needs `scripts/manage_users.py create-owner --shop-id 1 --username …`
  before anyone can sign in (Docker: `docker compose exec backend python scripts/manage_users.py …`).

## Day 2, Phase 1: Guided Voice (implemented 2026-12-11, approved by the user 2026-12-11)

Fixes QA defects D-03 and D-09 and adds expense corrections, inside the existing parser and
dialogue (no new dialogue framework, no migration, no new endpoint, no frontend change).

**Parser (`nlu/rules.py`, `nlu/lexicon.py`).**
- `category_forms(raw, tokens)`: the words used for expense and category matching: every token,
  each pair of neighbouring words joined (normalisation splits a Telugu word at its zero-width
  non-joiner, so "ట్రాన్స్‌పోర్ట్" never matched before), and each word without a Telugu case
  suffix ("ఎలక్ట్రిసిటీకి"). Customer names keep the Round 2 rules.
- Customer names and category words (narrowed after review, 2026-12-11). A name is dropped only in
  two patterns: (1) the message is an expense and the name contains a category or expense word
  ("ఎలక్ట్రిసిటీ బిల్ 500", "transport kharcha 200"); (2) the D-03 pattern (unspecified payment word,
  no sale or repayment word) and the name is made only of category words ("Paid 200 for transport",
  "Auto paid 200"). In (2), only when the name opens the message as the one who paid ("Auto paid
  200", "Transport paid 200"), it is kept in `Parsed.clarify_name` and the dialogue checks it
  against active customers by exact normalized first name or verified alias (`customers_named`);
  a match runs the Round 2 repayment flow (identity rules, D-01 method, preview, yes), otherwise
  the chat asks. After "for / to / on" or a postposition ("Paid 200 for transport", "ఆటో కి …",
  "… के लिए …") the chat always asks, even when a customer has that name (final correction). Everywhere else the Round 2 name is kept: "auto 200" is a
  sale to "Auto", "Auto Ramesh 500" names that customer. A category word inside a name with other
  words ("Auto Ramesh paid 200") does not count as the speaker naming a category.
- `shop_paid`: the speaker says the shop paid or spent: English first-person word within three
  words before a pay or spend verb, Hindi `मैंने` with a pay word, Telugu first-person verbs
  (`shop_pay_words`: ఇచ్చాను, కట్టాను, చెల్లించాను).
- Exact intent rules (as implemented and tested). *Expense words* (`EXPENSE_WORDS`: rent, kiraya,
  electricity, bijli, salary, wages, expense, kharcha, ఖర్చు, …) start an expense by themselves since
  Module 3, so "paid 200 for rent" and "rent 8000" are expenses with or without "I". *Category-only
  words* (transport, auto, petrol, diesel, delivery, packing, repair, current, power, bags, other, …)
  do not; they decide as follows. Customer repayment: a repayment word, or a payment word with a
  customer name and no category word outside that name. Explicit shop spending: first person with
  a pay or spend verb ("I paid / I spent / मैंने … दिया / ఇచ్చాను") plus a category word → expense.
  Unqualified "paid / gave / दिया / ఇచ్చారు" with a category-only word → ambiguous, asked.
  "spent" / "spend" are never part of a customer name; without "I / we" and without a customer
  named before them ("spent 200 on transport", "spend 200 on petrol") → ambiguous, asked;
  "Ramesh spent 500" keeps the Round 2 sale reading. Hindi and Telugu spending is said with
  expense words (खर्च, ఖర్చు), which make an expense as before.
- Intent, only when the Module 2 rules found no purchase / expense / ambiguous signal:
  first-person spending → `expense`; a category word with no sale or repayment word → `expense`
  if the shop paid, else (`paid / gave / दिए / ఇచ్చారు`) `ambiguous` with
  `Parsed.clarify = "expense_or_payment"`. Cash or UPI words do not change this.
- D-09 words: ఎలక్ట్రిసిటీ (and two spellings) as Telugu expense and electricity words; इलेक्ट्रिसिटी in Hindi.
- The LLM step already skips `ambiguous` and `expense` messages (`nlu/llm.py`).

**Dialogue (`dialogue.py`, `expense_flow.py`).**
- `ambiguous` with `clarify` and no entry or preview open: the chat asks one three-way question
  (`expense_or_payment` in each locale): "Was this ₹200 for transport a sale (a customer bought
  from you), a repayment (a customer paid off udhaar), or an expense (you spent it for the shop)?
  Say "sale", "repayment" or "expense"." State key `clarify` keeps the category, amount, any stated
  method and the message text. With an entry or preview open, the Module 2 reply is kept.
- The next turn (answer words per language in `lexicon.py`: `sale_answer_words`,
  `repayment_answer_words`, `expense_answer_words`):
  - exactly one of the three → that flow continues with the amounts said: expense via
    `expense_flow.start_with` (only what is missing is asked, normally cash or UPI); sale or
    repayment via the Round 2 `_start`, re-reading the stored message with that intent and no
    customer, so the customer is always asked (`ASK_CUSTOMER` / `ASK_PAYER`), then the usual
    identity checks, amounts (a lone amount in a sale is asked as total-or-paid, never assumed),
    cash or UPI (D-01), preview and explicit yes;
  - none or several ("customer", "hmm", "yes", "sale or expense") → "Sorry, I didn't understand
    that." and the same question, keeping the details; at most three questions in a row, then
    `START_OVER` and the question is dropped;
  - a new request, a question, an amount or cancel → handled as usual; the question is dropped.
  *(Clarification wording correction, 2026-12-11: the first version asked "an expense, or a
  customer's payment?", and "customer" asked who paid, which assumed a repayment.)*
- Expense corrections at the confirmation step (`expense_flow.correct`): one amount, one category
  or a method changes the preview; the old preview is superseded (`CORRECTED`), never saved, and
  the new one needs its own yes. Two amounts or two categories show `CORRECTION_HINT_EXPENSE`. An
  expense message with its own amount still starts a new expense. *(Intended change: Module 3
  re-asked yes / no instead.)*
- Replies `expense_or_payment`, `which_customer_paid`, `CORRECTION_HINT_EXPENSE` in en / hi / te
  (Hindi and Telugu unreviewed by native speakers).

**Unchanged.** Round 2 sale and repayment flows, the 914-phrase intent baseline (no entry in its
intended-changes list), D-01 (method never assumed), confirmation and idempotency, purchases,
`pending_actions`.

## Day 2, Phase 2: SmartStock (implemented 2026-12-11, backend approved by the user 2026-12-12)

Approval scope: Calculation logic verified by independent recalculation and browser testing on a temporary shop; sale confirmation and reversal verified; the copy of Test Kirana correctly reports insufficient history. Still pending: real-shop sales (SS-02) and a SmartStock screen, which does not exist yet (SS-03).

Read-only, deterministic stock intelligence for the Sunday dashboard. Package
`backend/app/modules/smartstock/` (`service.py`, `schemas.py`, `router.py`). No table, migration,
write, AI model or frontend change.

**Sources (no second source of truth).**
- Stock on hand: `inventory.stock.stock_levels` (Σ stock movements), the figure `/api/products` shows.
- Units sold: `stock_movements` of kind `sale` (written only when a ledger sale with product lines
  is confirmed, `sales/service.py`) with no `reversal` movement pointing at them (`reverses_id`; a
  ledger sale reversal writes one; sale movements cannot be reversed from the inventory API).
  Pending previews (`pending_actions`, the ledger preview endpoint) write no movement; purchases,
  opening stock and adjustments are other kinds. Sales without product lines have no movement and
  are not counted (they say nothing about products).
- Business dates: `reports.service.business_date` / `business_day_bounds` (`BUSINESS_TIMEZONE`).

**Eligibility.** Active products with `track_stock = true`. The detail endpoint returns
404 `PRODUCT_NOT_FOUND` for another shop's or an unknown product, and 409
`SMARTSTOCK_NOT_ELIGIBLE` (`details.reason` `inactive` / `not_tracked`) otherwise.

**Formulas** (integer thousandths; `LOOKBACK_DAYS = 30`, `MIN_HISTORY_DAYS = 7`):

| Figure | Rule |
|---|---|
| `stock_status` | stock ≤ 0 → `out_of_stock`; no threshold → `no_threshold`; stock ≤ threshold → `low_stock` (same "at or below" rule as `/api/products/low-stock`); else `above_threshold` |
| window | [today − 29, today] in business dates, today included |
| `days_observed` | today − max(window start, business date of the first stock movement) + 1; 0 with no movement (`no_stock_history`) |
| `units_sold_milli` | Σ −delta of un-reversed sale movements from that start (00:00) up to now |
| `average_daily_sales_milli` | units_sold / days_observed, rounded half up; `null` when days_observed < 7 (`insufficient_history`) |
| `stockout` | stock ≤ 0 → `out_of_stock` (0 days); < 7 days → `insufficient_history`; 0 sold → `no_recent_sales`; else `estimated`: days_remaining = ⌊stock × days_observed / units_sold⌋ (rounded down), estimated_date = today + days_remaining; always `is_estimate: true` |
| `reorder` | no threshold → `no_threshold` (no quantity); stock < threshold → `recommended`, quantity = threshold − stock (rounded up to a whole unit for whole-unit products); = threshold → `at_threshold` (0); above → `not_needed` (0) |

No supplier lead time, delivery date, seasonality or future demand is assumed. Every stockout and
reorder entry has an `explanation` sentence with the figures used.

**API** (GET only, session required, shop from the session; `X-Shop-Id` naming another shop → 403):
- `GET /api/smartstock/overview`: `as_of`, `timezone`, `lookback_days`, `min_history_days`,
  `summary` (`tracked_products`, `low_stock` (excludes out of stock), `out_of_stock`, `no_threshold`,
  `with_stockout_estimate`, `reorder_recommended`), `empty_state` (`no_products` /
  `no_sales_history` / null), `products` (out of stock, low, no threshold, above; then by name),
  `notes`.
- `GET /api/smartstock/products/{product_id}`: the same product entry as in the overview.

Example overview header (test data: Maggi 13 packets from 19 Nov, 3 sold on 20 Nov, threshold 15;
Toor Dal 4.5 kg, no threshold):

```json
{
  "as_of": "2026-11-28",
  "timezone": "Asia/Kolkata",
  "lookback_days": 30,
  "min_history_days": 7,
  "summary": {
    "tracked_products": 2,
    "low_stock": 1,
    "out_of_stock": 0,
    "no_threshold": 1,
    "with_stockout_estimate": 1,
    "reorder_recommended": 1
  },
  "empty_state": null
}
```

Example product entry (checked by hand against `business_date`: Maggi: 13 packets stocked 19 Nov, 3 sold 20 Nov, so 10 in stock on 28 Nov; days observed 19–28 Nov = 10; average 3 ÷ 10 = 0.3 a day; days remaining ⌊10 × 10 ÷ 3⌋ = ⌊33.33⌋ = 33; 28 Nov + 33 days = 31 Dec 2026 (2 days to 30 Nov, then 31 in December)):

```json
{
  "product_id": 1,
  "code": "P-0001",
  "name": "Maggi",
  "unit": "packet",
  "stock_milli": 10000,
  "low_stock_threshold_milli": 15000,
  "stock_status": "low_stock",
  "sales": {
    "window_start": "2026-10-30",
    "window_end": "2026-11-28",
    "first_stock_date": "2026-11-19",
    "days_observed": 10,
    "units_sold_milli": 3000,
    "average_daily_sales_milli": 300,
    "history": "sufficient"
  },
  "stockout": {
    "state": "estimated",
    "days_remaining": 33,
    "estimated_date": "2026-12-31",
    "is_estimate": true,
    "explanation": "Estimate: 10 packet in stock and 3 packet sold in 10 day(s) (about 0.3 packet a day) last about 33 more day(s). Based on past sales only; not a guarantee."
  },
  "reorder": {
    "state": "recommended",
    "quantity_milli": 5000,
    "explanation": "Stock is 10 packet, below the low-stock threshold of 15 packet. Buying 5 packet brings it back to the threshold. No purchase has been created."
  }
}
```

## Day 2, Phase 3: Business Brain (implemented 2026-12-11, approved by the user 2026-12-11)

Read-only business insights for the shopkeeper and the Sunday dashboard. Package
`backend/app/modules/business_brain/` (`service.py`, `schemas.py`, `router.py`); chat answers in
`assistant/brain_answers.py`; question detection in `assistant/nlu/brain.py` (pure). No table,
migration, write, new provider or frontend change.

**Sources (no second calculation).**

| Section | Source | Rule |
|---|---|---|
| Sales | `reports.service.daily_summary` per business day | net = gross − reversals recorded that day (the daily report); a week is the sum of its days |
| Money in / out | `reports.finances.finances` | collected (cash / UPI), expenses, paid to suppliers at purchase time, recorded net movement; never "cash in hand" |
| Outstanding | `reports.service._outstanding`, `customers.service.customers_with_outstanding` | customer ledger balances right now |
| Best sellers | `sale_lines` of confirmed ledger sales recorded in the period, excluding any sale a ledger reversal points at | ranked by line value (units differ between products); equal values share a rank (1, 1, 1, 4) |
| Profit | — | not calculated: `available: false` with reasons |

**Periods** (business timezone): `day` = one business date; `week` = Monday to Sunday of the
date, ending today at the latest (this week = Monday to today). A date after today is 422
`BRAIN_DATE_IN_FUTURE`. Best-seller ranges use the finance report's checks (`REPORT_RANGE_INVALID`,
`REPORT_RANGE_TOO_LONG`, 366 days).

**Reversals.** Sales and money follow the daily and finance reports: a reversal counts on the day it
is recorded, so a sale reversed in a later period lowers that later period. Best sellers leave a
reversed sale out entirely, whenever it was reversed. Previews and pending chat actions never create
ledger rows, so they never count.

**Profit availability.** Profit = sales − cost of goods sold − expenses, and the cost of goods sold
is not recorded: there is no approved costing method (FIFO, average cost), opening stock and
adjustments carry no cost, and sales without product lines say nothing about what was sold. So
`profit.available` is always `false` and `profit_paise` is `null`, with reasons `no_costing_method`
(always), `no_sales`, `sales_without_product_lines` (count) and `stock_without_recorded_cost` (count of
products sold that have opening / adjustment stock or no purchase line). Purchases are never used as
the cost of goods sold. Turning profit on needs an approved costing method (a decision, not code).

**API** (GET only, session required, shop from the session, `X-Shop-Id` naming another shop → 403):
- `GET /api/business-brain/summary?period=day|week&date=YYYY-MM-DD` (defaults: day, today):
  `period`, `sales` (with `per_day`), `money`, `best_sellers` (top 5, coverage counts), `outstanding`
  (total, debtors, top 5), `profit`, `notes`. Every section has `source` and `basis`.
- `GET /api/business-brain/best-sellers?from=&to=&limit=` (defaults: today, 10; limit 1–50).

Example (test data: Ravi Teja ₹300 udhaar, 2 Maggi for ₹40 with lines, rent ₹800; `GET
/api/business-brain/summary?period=week` on Saturday 28 Nov; sales and money shortened):

```json
{
  "period": {
    "kind": "week",
    "from": "2026-11-23",
    "to": "2026-11-28",
    "days": 6,
    "timezone": "Asia/Kolkata"
  },
  "best_sellers": {
    "ranked_by": "sales_value",
    "items": [
      {
        "rank": 1,
        "tied": false,
        "product_id": 1,
        "code": "P-0001",
        "name": "Maggi",
        "unit": "packet",
        "quantity_milli": 2000,
        "sales_paise": 4000,
        "sale_count": 1
      }
    ],
    "total_products": 1,
    "sales_with_product_lines": 1,
    "sales_without_product_lines": 1,
    "source": "sale_lines of confirmed, un-reversed ledger sales recorded in the period",
    "basis": "Ranked by the value of each product's sale lines (quantities in different units are not comparable); equal values share a rank. Sales recorded without product lines cannot be attributed to a product and are only counted."
  },
  "outstanding": {
    "total_paise": 30000,
    "customers_with_outstanding": 1,
    "top": [
      {
        "customer": {
          "id": 1,
          "code": "C-0001",
          "full_name": "Ravi Teja",
          "mobile": null
        },
        "balance_paise": 30000
      }
    ],
    "source": "customer ledger balances (GET /api/reports/outstanding)",
    "basis": "Each customer's balance is the sum of their ledger rows right now (sales on udhaar − repayments, reversals included); advances are not counted as money owed."
  },
  "profit": {
    "available": false,
    "profit_paise": null,
    "reasons": [
      {
        "code": "no_costing_method",
        "count": null,
        "message": "No cost-of-goods method (for example FIFO or average cost) has been approved, so the cost of the goods sold is not known."
      },
      {
        "code": "sales_without_product_lines",
        "count": 1,
        "message": "Some sales were recorded without products, so what was sold (and its cost) is unknown."
      },
      {
        "code": "stock_without_recorded_cost",
        "count": 1,
        "message": "Some products sold have stock without a recorded cost (opening stock, adjustments, or never bought through a purchase)."
      }
    ],
    "basis": "Profit = sales − cost of the goods sold − expenses. The cost of the goods sold is not recorded reliably, so profit is not calculated. Purchases are stock bought, not the cost of goods sold, and are never used in its place."
  },
  "sales": {
    "gross_sales_paise": 34000,
    "reversed_sales_paise": 0,
    "net_sales_paise": 34000,
    "sale_count": 2,
    "reversal_count": 0
  },
  "money": {
    "total_collected_paise": 4000,
    "total_expenses_paise": 80000,
    "total_paid_to_suppliers_paise": 0,
    "net_total_movement_paise": -76000
  }
}
```

**Chat.** `nlu/brain.py` turns a message WITHOUT an amount into `QueryRequest(kind="brain", topic,
period)` before any other reading (so "What were my expenses this week?" is a question, not a new
expense). Topics: `profit` (profit / loss words), `best_sellers` ("most / best / top" + a sold or
product word), `outstanding` (owe / udhaar + an all-customers word and no customer name left),
`expenses` (expense / spend word in a question), `money` (income / money in-out), `sales` (sales word
with "this week"). Sales with "today" or no period become `kind="summary"`: the Round 2 daily summary
answers, unchanged. Periods: today / this week; other periods ("last month", "yesterday") get "today
or this week only" (`period: null`), except sales, which keep their Round 2 reading (known issue).
Defaults without a period word: profit and best sellers → this week; expenses and money → today.
Replies in en / hi / te (`locales/*.py`, `brain_*`). The turn sends **no `result`** (changed
2026-12-11, at the user's request): it used to send `{"type": "business_brain", ...}`, which the frozen
frontend's `AssistantResultCard` drew as the daily-summary card and threw on (confirmed with a
throwaway render test). The answer is the reply text; the figures are `GET /api/business-brain/summary`
(the same service functions; `test_chat_and_api_report_the_same_figures`). `tests/test_chat_result_types.py`
checks every read-only chat question's result type against the types the card file handles. A question in
the middle of an entry is answered and the entry's question asked again. The LLM is never asked
(no amount, `needs_model`), and voice uses the existing Saaras / Bulbul path unchanged.

## Day 2: Shop-specific Memory MVP (phase 3 of the Day 2 plan; implemented and approved by the user 2026-12-11)

Plan: `docs/round-3/PHASE_3_MEMORY_PLAN.md` (approved 2026-12-11). The shop teaches DukaanSaathi
other names for its products in the chat, sees everything it has been taught, and can make it
forget a name. **No new table and no migration**: memories are the existing confirmed
`product_aliases` (0006) and verified `customer_aliases` (0003) of one shop.

**Learning a product alias (chat, en / hi / te).** `nlu/requests.py` `ProductAliasRequest(alias,
product_words)` for "<alias> means <product>": "noodles means Maggi", "noodles matlab / मतलब / yaani
Maggi", "నూడుల్స్ అంటే Maggi" / "noodles ante Maggi" (words in `nlu/lexicon.py`, `MEANS_WORDS`). Only
in messages without an amount, never in a question, at most four words each side. The Round 2
phrasings "remember noodles as Maggi", "Maggi is also called noodles", "Maggi ko noodles bhi kehte
hain" stay `AliasRequest` (the Round 2 intent baseline is unchanged); the dialogue uses them for a
product only when the named words do not identify a customer exactly AND a product is named.
The product must resolve (`products.service.resolve`, exact name or confirmed alias) to exactly one
active product; if only the "alias" side names a product as a whole phrase, the sides are read the
other way round ("Maggi means noodles"). Several products → all listed, nothing proposed; none →
"not found", suggestions only.

**Confirmation.** The proposal lives in `state["proposal"] = {"kind": "product_alias", "product_id",
"alias", "shared_with_ids"}`, step `confirming_memory` (a new side step beside `confirming_alias`).
Only an explicit yes saves it, through `products.service.add_alias(..., commit=False)` inside the
turn's single transaction (audited `product.alias_added` with the signed-in user as actor). "No" or
"cancel" saves nothing; anything unclear asks again; a new request (sale, question, alias) drops it
unsaved. A sale / payment / purchase / expense in progress is paused and asked again afterwards; the
yes that answers a memory proposal never confirms that entry (tested). The response shows **no card**
for memory proposals (`proposal` and `offer` stay `null`; the reply text asks for a typed "yes"), so
the Round 2 cards and the frontend are unchanged. `add_alias(commit=True)`, the default, is exactly
the old API behaviour.

**Conflicting aliases are rejected, in the chat and in the API.** Decided by the user on 2026-12-11,
replacing the plan's "warn on a shared alias" and its "the API is unchanged": one rule,
`products.service.alias_conflict`, used by `add_alias` (so by `POST /api/products/{id}/aliases` and by
the chat). A conflicting alias is rejected with a clear reply or error; in the chat no proposal is
made; nothing is saved and nothing is audited. No path creates an ambiguous product alias any more.
- An alias that is another product's name (active or not; also "egg" / "eggs") is rejected.
- A command word is refused: yes / no / cancel words, sale / repayment / pay words, cash / UPI /
  udhaar, numbers and number words, and any text the parser reads as an amount or a method
  (`requests.is_command_alias`). API: 422 `ALIAS_RESERVED_WORD`.
- An alias another product already has (active or not, since it can be reactivated; also singular /
  plural) is rejected, naming that product. API: 409 `ALIAS_TAKEN` (`details.other_product_id`); another
  product's name: 409 `ALIAS_IS_PRODUCT_NAME`. In the chat the check runs again when the yes arrives,
  so a conflict created in between saves nothing.
- Another shop's names and aliases never conflict (every check is filtered by the session's shop).
- A database from before this change may still hold two products with one alias; `resolve` then
  lists every match and never picks one (unchanged), and "forget" removes them on a yes.
- The same alias on the same product (or the product's own name): "already remembered", no row.
- A product deactivated between the proposal and the yes: nothing saved.

**Product names may not be another product's alias** (user request, 2026-12-11). `POST /api/products`
and `PATCH /api/products/{id}` refuse a name that is another product's confirmed alias in the same shop
(also singular / plural, as `resolve` would match it) with 409 `PRODUCT_NAME_IS_ALIAS`
(`details.product_id` = the alias's product), saving and auditing nothing; a PATCH that carries other
fields applies none of them. Decision: an **inactive** product's alias also reserves the name (the same
policy as alias conflicts: a deactivated product can be reactivated, and then one name would find two
products). A product may take its own alias as its name. The check runs only when the name changes,
so an older database that already holds such a pair keeps working: nothing is altered or deleted, its
other fields can still be edited, and `resolve` lists both and never picks one. The existing rule
(`PRODUCT_NAME_EXISTS`: no two products of a shop share a name) is unchanged. Another shop's names and
aliases never conflict.

**Reuse.** No new code: `resolve` already reads confirmed aliases, so stock questions, chat sale
lines and chat purchases find the product by the alias in every later conversation. Each sale or
purchase still has its preview and explicit confirmation.

**Inspect.** `GET /api/memory` (session required, shop from the session, a different `X-Shop-Id` is
403; package `backend/app/modules/memory/`, read-only):

```json
{
  "products": [
    {"alias_id": 1, "alias": "noodles", "language": "en",
     "product": {"id": 1, "code": "P-0001", "name": "Maggi", "is_active": true}}
  ],
  "customers": [
    {"alias_id": 1, "alias": "రవి", "name_part": "first", "language": "te",
     "customer": {"id": 1, "code": "C-0001", "full_name": "Ravi Teja", "is_active": true}}
  ]
}
```

Chat: "What do you remember?", "show memory", "याद किए नाम दिखाओ", "kya yaad hai?", "గుర్తుంచుకున్న
పేర్లు చూపించు" (`MemoryRequest(kind="list")`) → a read-only list in the reply text (10 of each kind,
then "and N more"); `GET /api/memory` has the full data. The turn sends **no `result`**: the frozen
frontend's `AssistantResultCard` draws any result type it does not know as the daily-summary card,
which would fail on a memory result, so the list is text only until the Sunday UI. An entry in
progress is kept and asked again.

**Forget.** "forget noodles", "noodles भूल जाओ" / "bhool jao", "నూడుల్స్ మర్చిపో" / "marchipo"
(`MemoryRequest(kind="forget")`; "forget" alone or "forget it" is still cancel) → a proposal listing
every product and customer alias with exactly that name → explicit yes → the existing audited
`products.service.delete_alias` / `customers.service.delete_alias` with a new `commit=False` keyword
(default unchanged). "No" keeps it. The audit log keeps both the added and the removed events.

**Customer aliases.** Learning and identification are unchanged (Round 2 rules). They appear in
`GET /api/memory` and the chat list, and can be forgotten from the chat with an explicit yes (the
same audited delete as `DELETE /api/customers/{id}/aliases/{alias_id}`).

**Isolation.** Every query is filtered by the session's shop (and joined on the owner's shop); the
0006 / 0012 same-shop triggers still apply. Another shop cannot see, use or forget shop 1's aliases
and may teach its own product the same word (tested).

**Limitations.** No automatic learning, no phonetic matching, no editing (forget, then teach again),
no aliases for suppliers or expense categories, no memory card or screen in the frontend (typed yes
only, Sunday UI). The phrasings are a fixed word list. Hindi and Telugu replies and words need a
native speaker's review.

## Monthly Profit & Loss: "My Business Performance" (implemented 2026-12-13, awaiting review)

The user asked for monthly profit and loss on the dashboard. This changes an earlier decision:
Module 3 and Business Brain left profit out because no costing method was approved. The request
itself chose the formula and asked for purchase costs or inventory valuation to be used, so the
method below is now the costing method of this feature. **Business Brain is unchanged** (its
`profit.available` is still always `false`, and the chat still answers profit questions with "not
calculated"); bringing it in line is a separate decision.

Package `backend/app/modules/performance/` (`service.py`, `router.py`). Read-only: no table,
migration, write or audit event. Frontend: `src/features/dashboard/BusinessPerformance.tsx`.

**Formula.** Gross profit = net sales − cost of the products sold. Net profit = gross profit − other
shop expenses. All integer paise.

| Figure | Source and rule |
|---|---|
| Net sales | Ledger `sale` rows recorded in the month + reversal rows of sales recorded in the month (a reversal counts in the month it is recorded, as in the daily report; a month equals the sum of its daily `net_sales_paise`, tested). Udhaar is a sale (`credit_paise` shown separately, never as collected money). Repayments are never sales. There is no discount record: a sale's lines must add up to its total, so a discount is already inside it. |
| Cost of products sold | Per sale line (see "Costing method"). A reversed sale takes back exactly the cost its sale had, in the month of the reversal. |
| Other shop expenses | `expenses` rows and their reversals with `spent_on` in the month, each once, by category. |
| Purchases | Shown for information only (`purchases_paise`): stock bought is never an expense and never the cost of products sold. |

**Costing method: weighted average cost of stock on hand** (`CostBook`). For stock-tracked products
the append-only `stock_movements` are replayed in the order they were recorded: a purchase adds its
line total; opening stock adds the product's cost price; an adjustment adds or removes at the running
average (so damaged stock is not a sale's cost); a sale removes at the running average, and that is
its cost; a reversed sale puts its cost back; a reversed purchase takes back its line total. An empty
shelf starts again with a clean average. Products that do not track stock have no movements: a sale
line costs the average price of the product's un-reversed purchases dated up to the day of the sale,
else its cost price. Rounding: half away from zero, integers only.

**When profit is not shown.** If any sale in the month has no product lines, or a line's product has
no known cost (opening stock with no cost price, never bought), `profit_known` is false and
`cost_of_goods_paise`, `gross_profit_paise`, `total_costs_paise` and `net_profit_paise` are `null`
(`result: "unknown"`); `cost_coverage` says how much of the month's sales has no known cost and which
products need a cost price. Nothing is estimated. A sale and its reversal in the same month cancel
out and never hide profit.

**Known limitations (documented, not hidden).**
- Opening stock is valued at the product's *current* cost price (the field is edited in place; the
  audit log keeps older values but is not used).
- A backdated purchase (dated earlier than it was recorded) only affects sales recorded after it.
- Supplier credit, stock losses as a cost, opening cash and anything unrecorded are out of scope.

**Months.** Business timezone; `month=YYYY-MM` (default this month), `history=1–11` earlier months
(default 5). A month after the current one is 422 `MONTH_IN_FUTURE`. The current month is
`is_current: true` (`days` so far of `days_in_month`) and is compared with **the same days of the
previous month** (`comparison.basis: "same_days"`); a finished month is compared with the whole
previous month (`"full_month"`). Empty months are all zero (`result: "no_activity"`).

**Reasons** (`reasons`, deterministic; the LLM is not used). Each reason comes from the figures and
is listed only when they support it: `sales_up` / `sales_down` (amount, percent when the earlier
month had sales); `product_costs_up` / `_down` (cost of products per ₹100 of sales, only when both
months' costs are known and the change is at least ₹1 per ₹100); `expenses_up` / `_down` (with the
category that changed most in that direction); `top_product` (most gross profit); `sold_below_cost`;
`low_margin_product` (the lowest earner per ₹100, at least ₹1 below the shop's average);
`no_sales_with_expenses`; `costs_unknown`. `effect` is `helped`, `hurt` or `info`; for a profit what
helped comes first, for a loss what hurt. The frontend turns codes into sentences in its four
interface languages (Hindi, Telugu and Kannada need a native speaker's review).

**API.** `GET /api/business-performance/monthly?month=&history=` (session required, shop from the
session, another shop's `X-Shop-Id` → 403): `selected` (with per-product `products`), `comparison`,
`reasons`, `months` (oldest first, without `products`), `basis` (plain-language rules).

**Dashboard.** A new "My Business Performance" section below "This week": month switcher (never past
the current month), Total sales (with the change), Money spent (cost of products sold, other shop
expenses, total), Profit or loss ("Money earned / lost after expenses", badge), Month by month (bars
from existing colour tokens, no chart library) and "Why did I make a profit / loss?". No existing card
or CSS changed. A failed request leaves the section out. `scripts/seed_demo.py` now seeds five full
months and the current one (cost prices, weekly purchases at month-specific prices, a slow month with
a repair bill that makes a loss, an oil price rise, a festival month and one reversed sale).

## Error replies and input limits (2026-12-12)

**One shape.** Every error reply of the API is `{"error": {"code", "message", "details"}}`
(`app/core/errors.py`). Clients use `code`; `message` is English text for developers.

| Status | Code | When | `details` |
|---|---|---|---|
| 422 | `VALIDATION_ERROR` | A field is missing, malformed, unknown or out of range; broken JSON | `errors`: list of `{loc, type, msg}` |
| 400 | `BAD_REQUEST` | A body that cannot be parsed at all | `{}` |
| 401 / 403 / 404 / 409 / 413 / 415 / 422 / 429 / 503 … | The business code (`NOT_AUTHENTICATED`, `CUSTOMER_NOT_FOUND`, …) | Unchanged | Depends on the code |
| 404 / 405 | `ROUTE_NOT_FOUND` / `METHOD_NOT_ALLOWED` | No such route or method (the `Allow` header is kept) | `{}` |
| 500 | `INTERNAL_ERROR` | An unexpected exception: a real defect | `{}` |

Example (a login without a username):

```json
{"error": {"code": "VALIDATION_ERROR", "message": "Some details are not valid.",
  "details": {"errors": [{"loc": ["body", "username"], "type": "missing", "msg": "Field required"}]}}}
```

Rules:
- **Nothing sent is repeated in a validation error.** Only `loc`, `type` and `msg` are copied; FastAPI's
  `input` and `ctx` are not. An unknown field's name is shown only if it looks like a field name, and
  never under `/api/auth/` (`"(unknown field)"`).
- **A 500 stays a 500.** The reply has no internals; the exception is raised again after the reply, so
  the server log keeps the traceback and tests fail on it. `OverflowError` and the like are not caught.
- Business errors (`DomainError`) are unchanged and may name what they concern (for example an id).

**Limits** (`app/core/limits.py`), for ids and dates in paths, queries and bodies:
- Ids (`DbId`, `StrictDbId`): the 64-bit range SQLite can store; beyond it 422. 0, negative and unknown
  ids that fit still answer 404.
- Dates (`CalendarDate`): 2000-01-01 to 2100-12-31, for report and Business Brain filters and for
  `purchased_on` / `spent_on`; outside it 422 `VALIDATION_ERROR`. Inside it the older rules and codes apply
  (`BRAIN_DATE_IN_FUTURE`, `REPORT_RANGE_INVALID`, `REPORT_RANGE_TOO_LONG`, no future purchase or expense).
- New request fields must use these types: `tests/test_error_responses.py` walks the API schema and
  fails on an id without a maximum or an unlisted date filter.

**Chat.** Names and numbers taken from a message are looked up through `_identify_request`
(`assistant/dialogue.py`), which skips the API body's length limits: more than 20 digits get the normal
"not a valid mobile" reply, an over-long name the normal "not found".

**Quantities.** The limit (above zero, at most 1,000,000 units, `MAX_QUANTITY_MILLI`) has one definition in
`core/quantity.py`: `QuantityMilli` for request bodies, `require_quantity_in_range` for code. A quantity read
from a chat message never passes a request body, so `inventory/lines.py` `plan_lines` checks every sale and
purchase line, whether or not the product tracks stock: `QUANTITY_TOO_LARGE` or `QUANTITY_NOT_POSITIVE` (422 as
codes; the chat answers in its own words). The preview and the confirmation both plan through it, so no
pending action is created, and an invalid one already stored is marked failed at the yes. Forms are
unchanged: their request body still answers `VALIDATION_ERROR` first.
