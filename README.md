# DukaanSaathi

**"Your Shop. Your Voice. Your Business, Simplified."**

DukaanSaathi is a multilingual, voice-first AI business assistant for Indian kirana and
small-shop owners. The shopkeeper speaks (or types) in **English, Hindi or Telugu**; the
assistant records sales, udhaar (credit), repayments, purchases and expenses, answers questions
about customers, stock and the day's business, and saves nothing until the shopkeeper confirms.

Built for the **Scaler × Wispr Flow AI First Voice Hackathon** (started in Round 2, extended in
Round 3). This is a working prototype demonstrated with synthetic data, not a production system.

## Contents

1. [Problem](#problem)
2. [Solution](#solution)
3. [Key features](#key-features)
4. [Monthly Profit & Loss](#monthly-profit--loss)
5. [Verified prototype capabilities](#verified-prototype-capabilities)
6. [Architecture](#architecture)
7. [Technology stack](#technology-stack)
8. [Repository structure](#repository-structure)
9. [Prerequisites](#prerequisites)
10. [Environment setup](#environment-setup)
11. [Run with Docker Compose](#run-with-docker-compose)
12. [Database and migrations](#database-and-migrations)
13. [Running tests](#running-tests)
14. [API documentation](#api-documentation)
15. [Voice interaction](#voice-interaction)
16. [Privacy and security](#privacy-and-security)
17. [Status, limitations and roadmap](#status-limitations-and-roadmap)
18. [Hackathon demonstration](#hackathon-demonstration)
19. [License and contributing](#license-and-contributing)

## Problem

- **Notebook udhaar.** Credit to regular customers is tracked in a notebook or from memory;
  partial payments and old dues get mixed up.
- **No time for software.** A shopkeeper serving customers cannot fill long forms or navigate
  complex accounting apps.
- **Slow retrieval.** "How much does Ramesh owe?" or "How much did I sell today?" means
  flipping pages and adding up by hand.
- **Language and digital-literacy barriers.** Most business apps are English-first and
  text-heavy.

## Solution

Speak naturally, check, and confirm:

**Speak → Transcribe → Interpret → Validate → Preview → Confirm → Save → Retrieve**

1. **Speak** into the browser microphone (or type: text entry always works).
2. **Transcribe**: Sarvam Saaras turns the recording into text, which appears in the message
   box for the shopkeeper to review and correct. It is never sent automatically.
3. **Interpret**: deterministic rules read the message in three languages; Sarvam 105B is
   asked only for the parts the rules cannot read.
4. **Validate**: the backend checks the customer, every amount and the payment method, and
   asks a question when something is missing ("Was ₹150 paid in cash or by UPI?").
5. **Preview**: a review card shows the sale or payment, the cash / UPI / udhaar split and
   the new balance, with where each amount came from. Nothing is saved yet.
6. **Confirm**: only an explicit Confirm (or "yes" / "हाँ" / "అవును") writes to the ledger.
7. **Save and retrieve**: balances, history and the daily summary come from the ledger, and
   replies can be spoken back with Sarvam Bulbul.

## Key features

| Feature | Where |
|---|---|
| Voice-based sales recording (record, review the transcript, send) | Chat |
| Partial payment: cash, UPI and udhaar in one sale; the method is asked if not said | Chat, Record sale screen |
| Repayment recording in cash or UPI; never above the outstanding balance | Chat, Record payment screen |
| Customer registration, with Telugu / Hindi names proposed in English letters and kept as aliases | Chat, Register screen |
| Customer balance lookup | Chat, Customers screen |
| Customer disambiguation: same names are never guessed (surname, mobile or an explicit pick) | Chat |
| Transaction history, including reversals | Chat, customer ledger, History screen |
| Daily sales and collections dashboard ("cash collected", UPI and credit shown separately) | Home dashboard, Chat |
| English, Hindi and Telugu, including romanized and code-mixed messages | Everywhere |
| Spoken assistant replies (off by default) with Play / Replay / Stop | Chat |
| Transcript review and editing before sending | Chat |
| Explicit confirmation before every financial write | Chat and forms |
| UPI recorded as the payment method the shopkeeper declares | Chat, forms, reports |
| Purchases, with the amount paid to the supplier and the amount still to pay | Chat, Purchases screen |
| Operating expenses, and a money in / out report | Chat, Expenses screen |
| Stock and low-stock questions; product names the shop teaches it ("noodles means Maggi") | Chat |
| Today's and this week's business summary, and best sellers (Business Brain) | Chat |
| Monthly profit and loss, a month-by-month comparison and the reasons behind the result | Home dashboard ("My Business Performance") |
| Shop sign-in, and sign-up for a new shop | Sign-in screen |
| Screens in English, Hindi, Telugu or Kannada (Kannada is for the screens only) | Everywhere |

UPI is **recorded, not processed or verified**: there is no payment gateway, bank or UPI-app
integration and no reconciliation.

## Monthly Profit & Loss

The home dashboard has a **My Business Performance** section that answers, in plain words: how
much did the shop sell this month, what did it cost, and did it make a profit or a loss?

| Widget | What it shows |
|---|---|
| Total sales | The month's sales, and the change from last month (the current month is compared with the same days of last month) |
| Money spent | Cost of products sold, other shop expenses, and total business costs |
| Profit or loss | "Money earned after expenses" or "Money lost after expenses", shown large and marked Profit or Loss |
| Month by month | Sales, costs and profit or loss for this month and the five before it |
| Why did I make a profit / loss? | Reasons taken from the figures: sales up or down, products costing more or less per ₹100 sold, expenses up or down (and in which category), the product that earned most, products sold below cost or with a low margin |

**How profit is calculated:**

- **Gross profit** = total sales − cost of products sold. **Net profit** = gross profit − other
  shop expenses. All amounts are integer paise.
- **Total sales** are confirmed sales less sales reversed in the month, the same rule as the daily
  report. **Udhaar sales count as sales** but are shown separately as not yet collected; customer
  repayments are never counted as sales.
- **Cost of products sold** is the weighted-average cost of the stock on the shelf when each item
  was sold: purchases at what was paid, opening stock at the product's cost price. **A purchase
  counts as a cost only when its products are sold**; buying stock is never an expense by itself.
- **Other shop expenses** (rent, electricity, salary and the rest) are counted once, in the month
  they are dated, less any reversals.
- If the cost of some sales is unknown (a sale recorded without products, or a product with no
  cost price and no purchase), **profit is not shown**: the screen says how much of the month's
  sales has no known cost and which products need a cost price. Nothing is estimated.

All figures and reasons come from **deterministic backend calculations**
(`GET /api/business-performance/monthly`); no LLM produces or changes a financial figure. The
section is read-only. Details and known limitations: `docs/architecture.md`, "Monthly Profit &
Loss". The demonstration data (`backend/scripts/seed_demo.py`) fills five full months plus the
current one, including a loss month, so every part of the section has something to show.

## Verified prototype capabilities

All demonstrations used **synthetic data** (invented customers and amounts). Each line says
how it was verified.

| Capability | How it was verified |
|---|---|
| English: browser microphone → transcript → sale with a missing payment method asked (₹350 sale, ₹150 cash, ₹200 udhaar) → preview → explicit confirm → saved → reply spoken | Manual browser test by the team (Chrome, real microphone and speaker) |
| English: ₹100 cash repayment, confirmed; balance ₹100, then retrieved by a balance question; Replay worked | Manual browser test |
| Hindi: "रमेश का कितना बकाया है?" by microphone → two customers named Ramesh Kumar → explicit pick → ₹600 balance → Hindi reply with spoken response and Replay | Manual browser test |
| Telugu: "డెమో కస్టమర్ బాకీ ఎంత?" by microphone → Telugu reply naming the customer → spoken through the speaker, Replay shown | Manual browser test |
| Sarvam 105B structured extraction; Saaras v4 transcription (en / hi / te); Bulbul v4 Flash MP3 (en / hi / te) | Live API calls with synthetic text and speech, 30 November 2026 |
| Backend automated tests: 3,138 passed, 0 failed (12 December 2026) | pytest, temporary databases, no network |
| Frontend automated tests: 238 passed, 0 failed (12 December 2026) | Vitest |

The full sale and repayment workflow was demonstrated in **English**; Hindi and Telugu were
demonstrated for **voice interaction and customer / balance lookup**. The manual voice rows above
are from Round 2 and have not been repeated on the redesigned Round 3 screens.

> Real-world shop-noise performance, broad accent robustness, representative multilingual
> accuracy, and production deployment have not yet been validated.

## Architecture

- **Frontend:** React 19 + TypeScript + Vite + Tailwind CSS. Screens for sign-in and sign-up,
  the dashboard, the assistant (its own page, with the microphone via `MediaRecorder`,
  transcript review and spoken-reply playback), sales, payments, customers, purchases, expenses
  and history, and a More page with the language preference and connection status. One
  navigation serves both layouts: a bottom bar on phones and a sidebar on desktop.
- **Backend:** FastAPI with Pydantic schemas. Business modules: `auth` (sign-in, sign-up,
  sessions), `shops`, `customers` (registration, aliases, exact-match identification), `ledger`
  (the only writer of money rows), `sales`, `purchases`, `expenses`, `products`, `inventory`,
  `reports`, `smartstock`, `business_brain`, `performance` (monthly profit and loss), `memory`,
  `audit`, `assistant` (rules-first NLU,
  optional LLM step, dialogue, pending actions) and `voice` (transcription and speech endpoints).
- **Providers:** one interface per kind (LLM, speech-to-text, text-to-speech), each chosen
  independently (`LLM_PROVIDER`, `STT_PROVIDER`, `TTS_PROVIDER` = `sarvam` or `mock`). Every
  Sarvam call runs on its own bounded thread pool with a deadline; failures fall back to text.
- **Safety core:** the LLM only proposes structured data and never writes. The backend
  validates, resolves the customer (never guessing between namesakes) and stores a **pending
  action**; only the explicit confirm endpoint writes, once, idempotently.
- **Data:** SQLite with Alembic migrations; all money is stored as **integer paise**;
  transactions are append-only (corrections are reversal rows).
- **Runtime:** Docker Compose with a backend and a frontend service and a named volume for the
  database.

```mermaid
flowchart TD
    Mic["Browser microphone"] --> FE["Frontend: React + Vite"]
    Text["Typed text"] --> FE
    FE -- "voice only: raw audio" --> STT["Sarvam Saaras v4<br/>speech-to-text"]
    STT -- "transcript to review and edit" --> FE
    FE -- "Send" --> NLU["Assistant: rules first"]
    NLU -. "only for what the rules cannot read" .-> LLM["Sarvam 105B<br/>proposes structured data"]
    LLM -. "checked proposal" .-> NLU

    subgraph Deterministic["Deterministic backend (no LLM)"]
        VAL["Validation: amounts in paise,<br/>cash / UPI / udhaar, balances"]
        CR["Customer resolution:<br/>exact match, never guess"]
        PA["Pending action + text preview"]
        CONF["Explicit confirmation"]
        LEDGER["Ledger write (idempotent)"]
    end

    NLU --> VAL --> CR --> PA --> CONF --> LEDGER --> DB[("SQLite<br/>Alembic migrations")]
    PA -- "reply" --> FE
    LEDGER -- "reply" --> FE
    FE -- "spoken replies on, or Play: turn id" --> TTS["Sarvam Bulbul v4 Flash<br/>text-to-speech"]
    TTS -- "MP3" --> Audio["Browser audio playback"]
```

## Technology stack

| Layer | Technology |
|---|---|
| Frontend | React 19, TypeScript 7, Vite 8, Tailwind CSS 4, Lucide icons, self-hosted fonts (Plus Jakarta Sans; Noto Sans Telugu, Devanagari and Kannada) |
| Backend | Python 3.13, FastAPI, Uvicorn, Pydantic 2, pydantic-settings |
| LLM | Sarvam `sarvam-105b` (chat completions, strict JSON schema) |
| Speech-to-text | Sarvam Saaras `saaras:v4` |
| Text-to-speech | Sarvam Bulbul `bulbul:v4-flash` (MP3) |
| Database | SQLite via SQLAlchemy 2 |
| Migrations | Alembic (13 migrations) |
| Containers | Docker Compose (`python:3.13-slim` backend, `node:24-alpine` frontend) |
| Testing and quality | pytest; Vitest + Testing Library; oxlint; TypeScript `tsc` |

Sarvam is called with the Python standard library (no SDK). Dependencies are pinned in
`backend/requirements.txt` / `requirements-dev.txt` and `frontend/package.json`.

## Repository structure

```
DukaanSaathi/
├── backend/
│   ├── app/
│   │   ├── api/                 health and capabilities endpoints
│   │   ├── core/                settings, database, errors, money, clock, languages
│   │   ├── modules/
│   │   │   ├── auth/            shop-owner sign-in, sign-up, sessions (Round 3)
│   │   │   ├── shops/           the signed-in session's shop
│   │   │   ├── customers/       registration, aliases, identification, transliteration
│   │   │   ├── ledger/          sales, repayments, reversals (only money writer)
│   │   │   ├── sales/           product lines on sales
│   │   │   ├── purchases/       purchases, supplier paid / outstanding amounts
│   │   │   ├── expenses/        operating expenses
│   │   │   ├── products/        catalogue, product aliases, low-stock list
│   │   │   ├── inventory/       append-only stock movements
│   │   │   ├── reports/         daily summary, outstanding list, finances
│   │   │   ├── smartstock/      read-only stock projections and reorder suggestions
│   │   │   ├── business_brain/  read-only day / week summary and best sellers
│   │   │   ├── performance/     read-only monthly profit and loss (My Business Performance)
│   │   │   ├── memory/          the shop's saved product and customer names
│   │   │   ├── audit/           append-only audit events
│   │   │   ├── assistant/       NLU rules, LLM step, dialogue, pending actions, locales
│   │   │   └── voice/           transcription + speech endpoints, spoken-text preparation
│   │   ├── providers/           interfaces, mocks, Sarvam LLM / STT / TTS, pools, registry
│   │   └── main.py              FastAPI app factory
│   ├── alembic/                 migrations 0001–0013
│   ├── scripts/                 manage_users.py (shop owners), seed_demo.py, manual live evaluations
│   ├── tests/                   pytest suite and synthetic fixtures
│   ├── Dockerfile
│   └── requirements.txt, requirements-dev.txt
├── frontend/
│   ├── src/
│   │   ├── api/                 typed API client
│   │   ├── assets/brand/        storefront illustration and decorative artwork
│   │   ├── components/          shared UI, navigation, brand mark
│   │   ├── features/            assistant, auth, customers, dashboard, expenses, ledger,
│   │   │                        more, purchases, voice
│   │   ├── i18n/                English, Hindi, Telugu and Kannada UI strings
│   │   └── test/                test helpers and fakes
│   ├── Dockerfile
│   ├── REDESIGN_NOTES.md        Round 3 redesign notes and open points for review
│   └── package.json
├── docs/                        architecture, providers, voice evaluation, demo checklist, Round 3 handoff
├── docker-compose.yml
├── .env.example
└── README.md
```

## Prerequisites

- **Git**
- **Docker Desktop** with Docker Compose
- **A browser with microphone permission** (Chrome recommended) for voice
- **A Sarvam AI API key** for live LLM, speech-to-text and speech output. Without one, the app
  still runs with typed input and the rule-based assistant.

For development without Docker: Python 3.13 and Node 24.

## Environment setup

```powershell
git clone https://github.com/Akshu2811/DukaanSaathi.git
cd DukaanSaathi
copy .env.example .env
```

Edit `.env` (never commit it; it is git-ignored):

```dotenv
SARVAM_API_KEY=your_sarvam_api_key_here
LLM_PROVIDER=sarvam     # or mock
STT_PROVIDER=sarvam     # or mock: the microphone is hidden
TTS_PROVIDER=sarvam     # or mock: spoken replies are hidden
```

- Each provider is chosen **independently**: `sarvam` for live Sarvam, `mock` (the default)
  for none. With `mock`, nothing is sent anywhere and typed input still works.
- A missing key, or the placeholder from `.env.example`, makes the backend fall back to
  `mock`; `GET /api/capabilities` says which providers are active and why.
- Sign-up from the app is **on by default** (`AUTH_SIGNUP_ENABLED=true`, at most
  `AUTH_SIGNUP_MAX_PER_HOUR=20` new shops per hour). Set `AUTH_SIGNUP_ENABLED=false` to turn it
  off; see [Privacy and security](#privacy-and-security).
- Optional settings (models, voices, timeouts, rate limits) are documented in `.env.example`;
  the defaults are `sarvam-105b`, `saaras:v4`, `bulbul:v4-flash` with the voices
  `aparna_en_companion`, `aparna_hi_customer` and `kavitha_te_conversation`.

## Run with Docker Compose

```powershell
docker compose up -d --build          # build and start backend + frontend
docker compose ps                     # status (the backend shows "healthy" when ready)
docker compose logs -f backend        # follow backend logs
docker compose stop                   # stop; containers and data are kept
docker compose up -d                  # start again
```

| What | URL |
|---|---|
| App | http://localhost:5173 |
| API health | http://localhost:8000/api/health |
| Provider status | http://localhost:8000/api/capabilities |
| API docs (Swagger) | http://localhost:8000/docs |

After changing **code**, rebuild only what changed: `docker compose up -d --build backend`
(or `frontend`). After changing **`.env`**, recreate the backend so it reads the new values:
`docker compose up -d --force-recreate backend`. Both keep the database.

> **Warning:** `docker compose down -v` (or deleting volumes) **deletes the local database**.
> Use `docker compose stop` or plain `docker compose down` (which keeps the volume) instead.

**Sign-in and sign-up (Round 3).** Every screen needs a shop owner's sign-in. There are two ways
to get an account:

- **In the app:** on the sign-in screen choose "New shop? Create an account" and enter a shop
  name, a username and a password (at least 8 characters). This creates a new, empty shop with
  you as its owner and signs you in. The link is shown only while `AUTH_SIGNUP_ENABLED` is on.
- **With the script** (works whether or not sign-up is on). To add an owner to the first shop
  (the password is typed at a hidden prompt, twice; it is never a command argument):

```powershell
docker compose exec backend python scripts/manage_users.py create-owner --shop-id 1 --username yourname
```

`create-shop --shop-name "..." --username ...` adds another shop with its owner (an existing
shop name is refused unless you add `--allow-duplicate-name`); `--password-stdin` is for piping
only (typed at a terminal it is not hidden);
`reset-password`, `deactivate`, `activate` and `list` manage owners.

Development without Docker:

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\alembic.exe upgrade head
.\.venv\Scripts\python.exe scripts\manage_users.py create-owner --shop-id 1 --username yourname
.\.venv\Scripts\uvicorn.exe app.main:create_app --factory --reload
# second terminal
cd frontend; npm install; npm run dev
```

## Database and migrations

- **SQLite** file at `/app/data/dukaansaathi.db` inside the backend container, stored on the
  named volume `backend-data`, so it survives rebuilds and restarts.
- **Alembic** migrations (`0001`–`0013` as of Round 3) run automatically when the backend container starts
  (`alembic upgrade head`); they only move the schema forward and never delete data.
  `GET /api/health` reports the current and expected revision.
- **Backup** (no built-in command; stop the backend first so the copy is consistent):

  ```powershell
  docker compose stop backend
  docker compose cp backend:/app/data/dukaansaathi.db ./dukaansaathi-backup.db
  docker compose start backend
  ```

  `*.db` files are git-ignored; keep backups out of the repository.

## Running tests

Tests use temporary databases and never call Sarvam (providers are tested with canned
responses).

```powershell
# Backend
cd backend
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe -m compileall -q app scripts tests

# Frontend
cd frontend
npm test            # Vitest
npm run lint        # oxlint
npm run typecheck   # tsc -b
npm run build       # typecheck + production build
```

Latest run (12 December 2026): backend **3,138 passed**; frontend **238 passed** (24 test files);
lint, typecheck and production build passed.

## API documentation

Interactive docs: **http://localhost:8000/docs**. All routes are under `/api`; errors use
`{"error": {"code", "message", "details"}}` (invalid input: 422 `VALIDATION_ERROR`); money is integer paise.
There are 68 endpoints. [`docs/round-3/API_REFERENCE.md`](docs/round-3/API_REFERENCE.md) documents 67 of them
with examples; it does not yet include `POST /auth/register`. Frontend work:
[`docs/round-3/FRONTEND_HANDOFF.md`](docs/round-3/FRONTEND_HANDOFF.md) and
[`frontend/REDESIGN_NOTES.md`](frontend/REDESIGN_NOTES.md).

| Method and path | Purpose |
|---|---|
| `GET /health`, `GET /capabilities` | Database / migration health; languages and active providers |
| `POST /auth/login`, `POST /auth/logout`, `GET /auth/me` | Sign in, sign out, and who is signed in |
| `POST /auth/register` | Sign-up: create a shop and its owner, then sign in (off when `AUTH_SIGNUP_ENABLED=false`) |
| `GET /shops` | The signed-in user's shop (shops are created by sign-up or with `scripts/manage_users.py`) |
| `GET`, `POST /customers`; `GET`, `PATCH /customers/{customer_id}` | Find, register and update customers |
| `POST /customers/identify`, `POST /customers/transliterate` | Exact-match identification; Telugu / Hindi → English-letter proposals |
| `POST /customers/{customer_id}/aliases`, `DELETE /customers/{customer_id}/aliases/{alias_id}` | Verified alternative spellings |
| `GET /customers/{customer_id}/ledger` | A customer's ledger and balance |
| `POST /ledger/sales/preview`, `POST /ledger/sales` | Preview, then record a sale (`confirmed: true` + idempotency key) |
| `POST /ledger/repayments/preview`, `POST /ledger/repayments` | Preview, then record a repayment |
| `POST /ledger/transactions/{transaction_id}/reversal/preview`, `.../reversal` | Correct a transaction with a reversal row |
| `GET /ledger/transactions`, `GET /ledger/transactions/{transaction_id}` | Transaction history |
| `GET /reports/daily`, `GET /reports/outstanding` | Daily summary; customers with outstanding balances |
| `POST /assistant/conversations`, `GET /assistant/conversations/{conversation_id}` | Start or reopen a chat |
| `POST /assistant/conversations/{conversation_id}/messages` | Send text or a card selection; returns the reply and any preview |
| `POST /assistant/actions/{action_id}/confirm`, `.../cancel` | The only way the chat saves (or drops) a previewed transaction |
| `POST /voice/transcriptions` | Raw audio in, text out for review (stores nothing) |
| `POST /voice/speech` | `{"turn_id"}` of a stored assistant reply → MP3 (stores nothing) |
| `POST /assistant/purchase-actions/{action_id}/confirm`, `.../cancel`; `POST /assistant/expense-actions/{action_id}/confirm`, `.../cancel` | Save (or drop) a purchase or expense previewed in the chat |
| `GET`, `POST /products`; `GET`, `PATCH /products/{product_id}`; `GET /products/low-stock`; product aliases | Product catalogue and saved product names |
| `GET /products/{product_id}/movements`; `POST /inventory/adjustments/preview`, `POST /inventory/adjustments`; movement reversal | Stock history, corrections and their undo |
| `POST /purchases/preview`, `POST /purchases`; `GET /purchases`, `GET /purchases/{purchase_id}`; purchase reversal | Preview, record, list and undo purchases |
| `POST /expenses/preview`, `POST /expenses`; `GET /expenses`, `GET /expenses/{expense_id}`; expense reversal | Preview, record, list and undo expenses |
| `GET /reports/finances` | Money collected, expenses and supplier payments by cash / UPI |
| `GET /smartstock/overview`, `GET /smartstock/products/{product_id}` | Stock projections and reorder suggestions (read-only) |
| `GET /business-brain/summary`, `GET /business-brain/best-sellers` | Day or week summary and best sellers (read-only; profit is never calculated) |
| `GET /business-performance/monthly?month=YYYY-MM&history=1-11` | Monthly sales, cost of products sold, expenses, profit or loss, comparison and reasons (read-only) |
| `GET /memory` | The shop's saved product and customer names |
| `GET /audit-events` | The shop's audit log |

The table lists the main routes; the reference has every route and its request and response.

## Voice interaction

1. **Microphone permission:** open the **Assistant** page of the app on `http://localhost:5173`
   (or HTTPS) and allow the microphone when asked. Plain HTTP from another device is blocked by
   browsers.
2. **Record:** tap the microphone, speak (up to 28 seconds; it stops by itself), tap **Stop**
   (or **Cancel** to discard).
3. **Review:** the transcript appears in the message box under "Check before sending". Correct
   names, amounts and cash / UPI, or **Discard** it.
4. **Send:** only the Send button sends it, as a normal message.
5. **Confirm:** a sale or payment appears as a **review card** marked "Waiting for your
   confirmation"; the shopkeeper explicitly confirms (button or "yes") before anything is saved.
6. **Spoken replies:** the **Spoken replies** switch in the chat header is **off by default**
   and remembered per browser. When on, new replies are read aloud; every eligible reply has
   **Play / Replay / Stop**. Previews waiting for confirmation are not read aloud; spoken
   responses are available for the replies that follow (for example "Saved…").
7. **Language:** the selector in the header, or the list on the More page (Auto-detect, తెలుగు,
   हिन्दी, English, ಕನ್ನಡ); Auto-detect follows the conversation. Kannada changes the screens
   only: the assistant and speech services understand English, Hindi and Telugu, so with Kannada
   chosen the assistant detects each message's language as in Auto-detect.
8. **Text fallback:** typing always works, and any voice failure leaves the text in place.

## Privacy and security

- **Demonstrations used synthetic data only.** Do not use real customer data in this
  prototype without appropriate privacy and provider-policy approval.
- **What goes to Sarvam** (only for providers set to `sarvam`): chat text the rules could not
  fully read (LLM), recordings you choose to transcribe (speech-to-text), and the text of
  replies you ask to hear (text-to-speech), which can include customer names and amounts.
  The backend never stores audio, and never logs message text, audio, transcripts or the key.
- **Sarvam data retention:** `Sarvam written ZDR confirmation: RECEIVED — effective 9 December 2026`
  for Sarvam 105B chat completions, Saaras v4 and Bulbul v4 Flash, the three services the backend
  calls. By Sarvam's statement, prompts, responses, audio and transcripts of those requests are not
  stored after processing or used for training; usage metadata, metadata-only logs (up to 15 days)
  and the Sarvam 105B serving cache (up to about two weeks) still apply, and earlier requests follow
  the earlier settings. This is a vendor statement, not an audit, and it does not cover
  DukaanSaathi's own database, logs or backups. Treating the direct `api.sarvam.ai` endpoints as the
  covered "Model APIs" is our reading of the email, not separately confirmed with Sarvam. With a provider
  set to `sarvam`, the backend refuses to start unless its model is one of those three.
  Details: `docs/architecture.md`, "Sarvam Zero Data Retention".
- **Sign-in (Round 3).** Shop owners sign in with a username and password (scrypt-hashed);
  the server keeps the session (HttpOnly cookie, 12 hours) and every business request works only
  on the signed-in owner's shop. Before Round 3, `X-Shop-Id` selected any shop with no
  authentication. This is still a prototype: it runs on plain HTTP locally, the failed-login
  lockout is in memory per process, and there is no MFA. At most 4 sign-ins check a password at once
  and 64 wait; more get "try again" (503). There is no global sign-in rate limit, so password
  spraying across many usernames is limited only by the per-username lockout and the hashing cost. Do not expose it on untrusted networks.
- **Sign-up is open by default.** Anyone who can reach the app can create a new shop and its
  owner from the sign-in screen. A new owner sees only their own, empty shop, and at most
  `AUTH_SIGNUP_MAX_PER_HOUR` shops (default 20) can be created per hour; that count is in memory
  per process. There is no invitation, email check or CAPTCHA. Set `AUTH_SIGNUP_ENABLED=false`
  wherever the app is reachable from an untrusted network; accounts are then created only with
  `scripts/manage_users.py`.
- **Production requirements:** serve it over HTTPS and set `APP_ENV=production`,
  `AUTH_COOKIE_SECURE=true` and `https://` `CORS_ORIGINS`; the backend refuses to start in
  production mode otherwise. Run one backend process (the lockout is not shared between workers).
  Details: `docs/architecture.md`, "Production security requirements".
- **No live UPI payment processing**, and **no production security claim**.
- The API key stays in the local `.env` and on the backend; it is never sent to the browser.

## Status, limitations and roadmap

| Status | Items |
|---|---|
| **Implemented** | Shop-owner sign-in, sign-up and per-shop authorization (Round 3), ledger, customers, purchases, expenses, reports, multilingual assistant, UPI method recording, monthly profit and loss on the dashboard, Sarvam LLM / STT / TTS integration, microphone and transcript review, spoken replies, the Round 3 redesigned screens, synthetic evaluation scripts |
| **Implemented in the backend, no screen yet** | Product catalogue, inventory and stock corrections, SmartStock, Business Brain, shop Memory, audit log. Stock, summary and memory questions work in the chat |
| **Demonstrated** (synthetic data) | English voice sale + repayment end to end; Hindi and Telugu voice balance lookups with spoken replies; live Sarvam calls in all three languages |
| **Validation in progress** | Pronunciation review by native speakers (Hindi and Telugu wording too); accuracy over a representative set of speakers and accents; noisy-shop conditions |
| **Planned** | Screens for products, inventory, SmartStock, Business Brain and Memory; monitoring; deployment hardening (HTTPS, restricted ports); profit in Business Brain and the chat (only the dashboard calculates it); later payments to suppliers; exports and integrations |

Known limitations: the Round 3 screens were checked in a desktop browser and at an emulated phone
width, not on a real phone, and live speech has not been re-tested on them; the Kannada, Hindi and
Telugu interface text needs a native speaker's review; Saaras returns no confidence for the words themselves, so reviewing the
transcript is the safeguard; the microphone needs HTTPS outside `localhost`; old messages
reloaded from history have no audio controls; rate limits are a per-process demo guard.

## Hackathon demonstration

Synthetic data only (for example a customer named "Demo Customer").

1. Open the **Assistant** page and turn **Spoken replies** on. Tap the mic and say *"Demo
   Customer bought goods for 350 and paid 150"*; review and send the transcript.
2. The assistant asks *"Was ₹150 paid in cash or by UPI?"*; answer *"cash"*.
3. Review the preview: ₹350 sale, ₹150 cash, ₹0 UPI, ₹200 udhaar. Nothing is saved yet.
4. Tap **Confirm**; the "Saved…" reply is read aloud.
5. Record *"Demo Customer paid 100 cash"* and confirm.
6. Ask *"How much does Demo Customer owe?"*: ₹100, read aloud.
7. Hindi: *"रमेश का कितना बकाया है?"* (pick the right Ramesh when asked). Telugu:
   *"డెమో కస్టమర్ బాకీ ఎంత?"*.

More: [docs/voice-demo-checklist.md](docs/voice-demo-checklist.md),
[docs/voice-evaluation.md](docs/voice-evaluation.md),
[docs/architecture.md](docs/architecture.md), [docs/providers.md](docs/providers.md).

## License and contributing

No license file has been added yet, so no open-source license is granted at this time.

Contributions are welcome through issues and pull requests. Please keep the safety rules in
[docs/architecture.md](docs/architecture.md) (the LLM only proposes; every financial write
needs explicit confirmation; money in integer paise), add tests for every change, never
commit `.env` or real customer data, and run the test commands above before opening a pull
request.
