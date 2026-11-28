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

1. Match on the **first name** (exact match on the normalized key).
2. If more than one customer matches, ask for the **surname**.
3. If more than one customer still matches, ask for the **registered mobile number**
   (exact match on the last 10 digits).

Rules:
- If the utterance already gives a surname or mobile, the steps it answers are skipped.
- Transliteration and phonetic matching may only produce **suggestions** for the user
  to pick from. They never select or merge a customer automatically.
- Customers are never merged automatically.
- Registration requires a **first name and surname**. The mobile number is optional,
  **unless** another customer already has the same normalized first name and surname.
  The mobile number is then mandatory, so the customers can be told apart later.
- Mobile numbers, when present, are unique per shop.
- Every customer has a unique internal ID (an integer primary key) and a display code
  (for example `C-0007`).
- Purchases and repayments are separate transactions. They are consolidated under the
  customer ID only when the balance is calculated.

## Payments and balances (approved)

- A sale may be split into cash and credit: `cash + credit = total`, and `cash <= total`.
- **A repayment greater than the outstanding balance is never silently accepted.** The
  assistant asks for clarification. An advance payment (a balance below zero) is only
  possible through a separate, explicitly confirmed advance-payment workflow.
- Balance = `SUM(balance_delta_paise)` across the customer's transactions.

## Daily summary (approved)

The summary reports **total cash collected** (cash portion of sales + repayments). It
must not claim to report cash in hand: the app does not track all cash movements, such
as expenses or withdrawals. The summary also includes total sales, credit given,
repayments received, the net change in outstanding credit, and the top outstanding
balances. Day boundaries use `BUSINESS_TIMEZONE` (Asia/Kolkata).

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
- The browser's Web Speech API is an optional fallback where the browser supports it.
- Typed input always remains available.
- Providers sit behind interfaces in `backend/app/providers/base.py`, so they can be
  replaced.

## Extension strategy (Round 3)

Each business domain is a package under `backend/app/modules/<domain>/` with its own
models, schemas, service, router and (later) intent handlers. Round 3 adds new packages:
`expenses`, `inventory`, `suppliers` and `insights`, plus an extended `reports`. Each
comes with its own Alembic migration. Only Round 2 features are built now. No
speculative abstractions are added for Round 3.

## Implementation phases (Round 2)

| Phase | Scope |
|---|---|
| P0 | Project foundation: git, Docker Compose, FastAPI health, Vite shell, SQLite + Alembic, provider interfaces with mocks |
| P1 | Ledger core without AI: customers, sales (cash/credit split), repayments, balances, history, daily summary, REST + forms, tests |
| P2 | Typed conversation: intent schema, rule parser, dialogue manager, customer resolver, pending actions + confirm, te/hi/en templates |
| P3 | LLM extraction with validation and grounding, with fallback to the rule parser |
| P4 | Voice: recorder, Sarvam STT/TTS, auto + manual language, Web Speech fallback |
| P5 | Hardening, seed data, undo through reversal, demo script |
