# DukaanSaathi

**Your AI-powered voice assistant for everyday kirana store operations.**

*Speak in Telugu, Hindi or English. DukaanSaathi understands, shows you exactly what it
understood, and saves only after you confirm.*

Built for the Scaler × Wispr Flow India Ransom Voice Hackathon. Status: **Round 2 complete
in code** (ledger, multilingual assistant, UPI, Sarvam LLM and voice); live voice-quality
testing with Sarvam is still pending (see [Current limitations](#current-limitations)).

## Contents

1. [The problem](#the-problem)
2. [The solution](#the-solution)
3. [Key features](#key-features)
4. [Architecture](#architecture)
5. [Technology stack](#technology-stack)
6. [Project structure](#project-structure)
7. [Getting started](#getting-started)
8. [Environment variables](#environment-variables)
9. [API overview](#api-overview)
10. [Testing](#testing)
11. [Voice evaluation](#voice-evaluation)
12. [Safety and data handling](#safety-and-data-handling)
13. [Current limitations](#current-limitations)
14. [Roadmap](#roadmap)
15. [Project status](#project-status)

## The problem

India's kirana and small-shop owners run their business on memory, notebooks and trust:

- **Manual sales records.** Sales are written in a notebook, if at all, and are hard to add up.
- **Informal credit (udhaar).** Regular customers buy now and pay later; who owes what lives
  in a ledger book or in the owner's head.
- **Repayments are hard to track.** Partial payments, cash versus UPI, and old dues get mixed up.
- **Language and technology barriers.** Most accounting apps are English-first, form-heavy
  and slow to use with one hand behind a counter.
- **Slow retrieval.** "How much does Ramesh owe?" or "How much did I sell today?" means
  flipping pages.

## The solution

DukaanSaathi lets the shopkeeper talk (or type) naturally, in their own language, and turns
that into reliable records:

**Speak → Understand → Confirm → Save → Ask → Retrieve**

1. **Speak** (or type): "Ramesh 500 ka saaman liya, 200 cash diye".
2. **Understand**: the backend reads the customer, the amounts and their roles, and shows
   where each number came from.
3. **Confirm**: a preview shows the sale, the cash / UPI / udhaar split and the new balance.
   Nothing is saved yet.
4. **Save**: only an explicit Confirm (or "yes" / "हाँ" / "అవును") writes to the ledger.
5. **Ask**: "How much does Ramesh owe me?", "Show Ramesh's history", "How much did I sell today?".
6. **Retrieve**: answers come from the ledger, optionally read aloud.

## Key features

Everything below is implemented and covered by automated tests. "Live" voice quality is the
one thing not yet verified (see [Voice evaluation](#voice-evaluation)).

| Area | What works | Milestone |
|---|---|---|
| Ledger | Customers, sales (cash, UPI, udhaar or a mix), repayments, balances, append-only history with reversals | P1, 2U |
| Reports | Daily summary in the business timezone ("cash collected", UPI and credit separately), outstanding list | P1, 2U |
| Screens | Dashboard, customers, register customer, customer ledger, record sale, record payment, history | P1 |
| Conversational assistant | Text chat that records sales and repayments, asks one question when something is unclear, saves only on confirmation | 2A |
| Three languages | English, Hindi and Telugu, including romanized and code-mixed messages ("Ramesh 500 ka saaman, 200 cash") | 2B |
| Customer identity | Exact-match identification (first name → surname → mobile → explicit pick), namesake verification, aliases in Telugu / Hindi script, registration in the chat | P1, 2C |
| Read-only questions | Balance, history and today's summary, in the chat | 2C |
| UPI | UPI as a declared payment method in forms, chat and reports | 2U |
| Sarvam LLM (optional) | `sarvam-105b` fills only the gaps the rules leave, after grounding and agreement checks; never decides cash, UPI or udhaar | 2D |
| Speech-to-text (optional) | Sarvam Saaras (`saaras:v4`) via `POST /api/voice/transcriptions` | 2E-1 |
| Text-to-speech (optional) | Sarvam Bulbul v4 Flash (`bulbul:v4-flash`) via `POST /api/voice/speech`, one persona per language | 2E-2 |
| Microphone | Record up to 28 s in the chat, then review and edit the transcript before sending | 2E-3 |
| Spoken replies | Off by default; Play / Replay / Stop; previews waiting for confirmation are never read | 2E-4 |
| Voice evaluation | Synthetic test set and a gated live-evaluation script | 2E-5 |

Without any API keys, everything except speech works: the rule-based parser handles all
three languages, and the microphone and spoken replies simply stay hidden.

## Architecture

```mermaid
flowchart LR
    subgraph Browser["Browser: React 19 + Vite"]
        UI["Screens and chat<br/>(features/*)"]
        Mic["Microphone<br/>useVoiceRecorder"]
        Player["Spoken replies<br/>useVoicePlayback"]
    end

    subgraph Backend["FastAPI backend"]
        Routers["Routers /api/*<br/>shops, customers, ledger,<br/>reports, assistant, voice, system"]
        Assistant["Assistant<br/>dialogue + NLU rules"]
        LLMStep["LLM gap-filler<br/>nlu/llm.py"]
        Pending["Pending action<br/>explicit confirm"]
        Ledger["Ledger service<br/>only writer of money rows"]
        Voice["Voice module<br/>audio checks, speech_text"]
        Pools["Provider pools<br/>LLM / STT / TTS, 4 each"]
    end

    DB[("SQLite<br/>SQLAlchemy + Alembic")]

    subgraph Sarvam["Sarvam AI (optional)"]
        LLM["sarvam-105b"]
        STT["Saaras v4"]
        TTS["Bulbul v4 Flash"]
    end

    UI -- "/api via Vite proxy" --> Routers
    Mic -- "raw audio" --> Routers
    Player -- "turn_id → MP3" --> Routers
    Routers --> Assistant
    Assistant --> LLMStep
    LLMStep --> Pools
    Assistant --> Pending
    Pending -- "after Confirm" --> Ledger
    Routers --> Ledger
    Ledger --> DB
    Assistant --> DB
    Routers --> Voice
    Voice --> Pools
    Pools --> LLM
    Pools --> STT
    Pools --> TTS
```

How a voice message flows:

1. The browser records with `MediaRecorder` and uploads the raw audio to
   `/api/voice/transcriptions`. The backend checks type, size and signature, calls Saaras on
   its own thread pool, and returns **text only**. Nothing is stored.
2. The transcript appears in the message box. The shopkeeper corrects it and taps **Send**.
   It then goes through the normal chat endpoint, exactly like typed text.
3. The assistant (rules first, the LLM only for gaps) builds a **preview**. Only the
   confirm endpoint writes to the ledger, idempotently, in one transaction.
4. If spoken replies are on, the browser asks `/api/voice/speech` for a stored reply by id;
   the backend builds the spoken text from that reply and calls Bulbul. No audio is stored.

Provider calls never run inside a database transaction, every provider has a deadline and
its own capacity, and every failure falls back to text. More detail:
[docs/architecture.md](docs/architecture.md) and [docs/providers.md](docs/providers.md).

## Technology stack

| Layer | Technology (version) |
|---|---|
| Frontend | React 19.3, TypeScript 7.0, Vite 8.4, Tailwind CSS 4.3 |
| Backend | Python 3.13, FastAPI 0.165, Uvicorn 0.55, Pydantic 2.14, pydantic-settings 2.16 |
| Database | SQLite, SQLAlchemy 2.1, Alembic 1.20 (5 migrations) |
| LLM (optional) | Sarvam `sarvam-105b`, chat completions with a strict JSON schema |
| Speech-to-text (optional) | Sarvam Saaras `saaras:v4` (REST, up to 30 s per request) |
| Text-to-speech (optional) | Sarvam Bulbul `bulbul:v4-flash`, MP3 output |
| HTTP to Sarvam | Python standard library (no SDK) |
| Containers | Docker Compose: `python:3.13-slim` backend, `node:24-alpine` frontend |
| Testing | pytest 9.2 (backend); Vitest 5.1, Testing Library, jsdom (frontend); oxlint |

## Project structure

```
DukaanSaathi/
├── backend/
│   ├── app/
│   │   ├── api/            health and capabilities
│   │   ├── core/           settings, database, errors, money, clock, languages
│   │   ├── modules/
│   │   │   ├── shops/      shop selection (X-Shop-Id)
│   │   │   ├── customers/  registration, aliases, identification, transliteration
│   │   │   ├── ledger/     sales, repayments, reversals (the only money writer)
│   │   │   ├── reports/    daily summary, outstanding list
│   │   │   ├── assistant/  chat: NLU rules, LLM step, dialogue, confirmation, locales
│   │   │   └── voice/      transcription and speech endpoints, spoken-text preparation
│   │   └── providers/      interfaces, mocks, Sarvam LLM / STT / TTS, pools, registry
│   ├── alembic/            migrations 0001–0005
│   ├── scripts/            manual live evaluations (LLM, voice)
│   └── tests/              pytest suite and synthetic fixtures
├── frontend/
│   └── src/
│       ├── api/            typed API client
│       ├── features/       assistant, customers, dashboard, ledger, voice
│       ├── i18n/           English, Hindi and Telugu UI strings
│       └── test/           test helpers and fakes
├── docs/                   architecture, providers, voice evaluation, demo checklist
├── docker-compose.yml
└── .env.example
```

## Getting started

### Prerequisites

- **Docker Desktop**, or **Python 3.13** and **Node 24** for local development.
- A Sarvam AI key only if you want the optional LLM or voice features.

### Clone

```powershell
git clone https://github.com/Akshu2811/DukaanSaathi.git
cd DukaanSaathi
```

### Run with Docker (recommended)

No `.env` and no API keys are needed.

```powershell
docker compose up -d --build
```

| What | URL |
|---|---|
| App | http://localhost:5173 |
| API health | http://localhost:8000/api/health |
| API docs (Swagger) | http://localhost:8000/docs |

`docker compose down` stops the stack and keeps the data in the `backend-data` volume
(`docker compose down -v` would delete it).

### Run locally without Docker

```powershell
# Backend (terminal 1)
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\alembic.exe upgrade head
.\.venv\Scripts\uvicorn.exe app.main:create_app --factory --reload
```

```powershell
# Frontend (terminal 2)
cd frontend
npm install
npm run dev
```

Open http://localhost:5173. The Vite dev server proxies `/api` to `http://localhost:8000`.

## Environment variables

Every variable is optional; copy `.env.example` to `.env` to change one. **Never commit
`.env`** (it is git-ignored).

| Variable | Example / default | Purpose |
|---|---|---|
| `DATABASE_URL` | `sqlite:///./data/dukaansaathi.db` | SQLite file (Docker uses its own volume) |
| `BUSINESS_TIMEZONE` | `Asia/Kolkata` | Day boundaries for the daily summary |
| `DEFAULT_LANGUAGE` | `en` | `en`, `hi` or `te` |
| `CORS_ORIGINS` | `http://localhost:5173` | Allowed browser origins |
| `LLM_PROVIDER` | `mock` | `sarvam` turns on LLM extraction |
| `STT_PROVIDER` | `mock` | `sarvam` turns on the microphone (Saaras) |
| `TTS_PROVIDER` | `mock` | `sarvam` turns on spoken replies (Bulbul) |
| `SARVAM_API_KEY` | `paste_your_sarvam_api_key_here` | Your key; the placeholder means "no key" |
| `SARVAM_LLM_MODEL` | `sarvam-105b` | LLM model |
| `SARVAM_STT_MODEL` / `SARVAM_STT_MODE` | `saaras:v4` / `transcribe` | Speech-to-text model and mode |
| `SARVAM_TTS_MODEL` | `bulbul:v4-flash` | Text-to-speech model |
| `SARVAM_TTS_SPEAKER_EN` / `_HI` / `_TE` | `aparna_en_companion` / `aparna_hi_customer` / `kavitha_te_conversation` | One Bulbul persona per language |
| `SARVAM_*_TIMEOUT_SECONDS` | `10` / `15` / `10` | How long a request waits for Sarvam (LLM / STT / TTS) |
| `VOICE_STT_REQUESTS_PER_MINUTE` / `VOICE_TTS_REQUESTS_PER_MINUTE` | `20` / `30` | Demo-level credit guard per shop |

**Using Sarvam locally:** create a key in the Sarvam dashboard, put it in your local `.env`
as `SARVAM_API_KEY=...`, set the providers you want to `sarvam`, and restart the backend.
`GET /api/capabilities` shows which providers are active. The key stays on the backend; it is
never sent to the browser or written to logs. If a key is missing or a provider fails, the
app falls back to the rules and typed input.

## API overview

All routes are under `/api`; interactive docs at `/docs`. Errors use one shape:
`{"error": {"code", "message", "details"}}`. Money is always **integer paise**.

| Method and path | Purpose |
|---|---|
| `GET /health`, `GET /capabilities` | Database / migration health; languages and active providers |
| `GET`, `POST /shops` | List or create shops |
| `GET`, `POST /customers`; `GET`, `PATCH /customers/{id}` | Find, register and update customers |
| `POST /customers/identify`, `POST /customers/transliterate` | Exact-match identification; Telugu / Hindi → Latin proposals |
| `POST`, `DELETE /customers/{id}/aliases[/{alias_id}]` | Verified alternative spellings |
| `POST /ledger/sales/preview`, `POST /ledger/sales` | Preview, then record a sale (`confirmed: true` + idempotency key) |
| `POST /ledger/repayments/preview`, `POST /ledger/repayments` | Preview, then record a repayment |
| `POST /ledger/transactions/{id}/reversal[/preview]` | Correct a transaction with a reversal row |
| `GET /ledger/transactions[/{id}]`, `GET /customers/{id}/ledger` | History and a customer's ledger |
| `GET /reports/daily`, `GET /reports/outstanding` | Daily summary; customers with outstanding balances |
| `POST /assistant/conversations`, `GET /assistant/conversations/{id}` | Start or reopen a chat |
| `POST /assistant/conversations/{id}/messages` | Send text or a card selection; returns the reply and any preview |
| `POST /assistant/actions/{id}/confirm`, `.../cancel` | The only way the chat saves (or drops) a previewed transaction |
| `POST /voice/transcriptions` | Raw audio in, text out, for review; stores nothing |
| `POST /voice/speech` | `{"turn_id"}` of a stored assistant reply → MP3; stores nothing |

## Testing

Commands (PowerShell, from the repository root):

```powershell
cd backend; .\.venv\Scripts\python.exe -m pytest
cd frontend; npm test; npm run lint; npm run build
```

Results of the last full run (30 November 2026, no network calls; providers are tested with
canned HTTP responses and fakes):

| Check | Result |
|---|---|
| Backend (pytest) | 1,119 passed, 0 failed, 0 skipped |
| Frontend (Vitest) | 180 passed, 0 failed (15 test files) |
| Frontend lint (oxlint) | No warnings or errors |
| Typecheck and production build (`tsc -b && vite build`) | Passed |

The suites check the safety rules directly: nothing is saved before confirmation, voice
transcripts are never sent automatically, spoken replies are off by default, previews are
never spoken, and the API key never appears in responses or logs.

## Voice evaluation

`backend/scripts/evaluate_voice.py` evaluates Saaras and Bulbul with a **synthetic** test set
(`backend/tests/fixtures/voice_eval.json`: 33 utterances in English, Hindi, Telugu and
code-mixed speech, plus 13 assistant replies; invented names and amounts only).

- `tts`: speaks the synthetic replies and saves the MP3s for listening.
- `roundtrip`: Bulbul speaks each utterance and Saaras transcribes it (synthetic speech).
- `clips`: transcribes your own recordings of the utterances (the real-voice test).

Each transcript is compared through the app's own parser: a changed amount or request type
is a failure, whatever the language confidence says. The script refuses to run without
`--confirm-retention` (see below). **The live evaluation has not been run yet**; results,
the device checklist and the end-to-end scenarios are in
[docs/voice-evaluation.md](docs/voice-evaluation.md), and the demo steps in
[docs/voice-demo-checklist.md](docs/voice-demo-checklist.md).

## Safety and data handling

- **Explicit confirmation before every financial write.** Forms and chat show a preview;
  only the confirm step writes, once, idempotently. A voice transcript is reviewed and sent
  by hand; audio playback never confirms anything.
- **The backend decides.** Amounts are integer paise, balances and splits are calculated and
  validated by the backend, and transactions are append-only (corrections are reversals).
- **The LLM only proposes.** It never writes, never gets tools, and its suggestions must
  match the amounts in the message and agree with the rules. It never decides cash, UPI or
  udhaar.
- **UPI is declared, not verified.** DukaanSaathi records the method the shopkeeper states.
  There is no bank, UPI app or payment-gateway integration and no reconciliation.
- **Customers are never guessed.** Exact matches only; similar names are suggestions; people
  with the same name must be verified.
- **What goes to Sarvam** (only when a provider is set to `sarvam`): chat text the rules could
  not fully read (LLM), recordings you choose to transcribe (STT), and the text of replies
  you ask to hear (TTS). Nothing is sent with the default `mock` providers. The backend never
  stores audio. Sarvam keeps workspace data **indefinitely by default** unless the workspace
  owner sets a retention period; this project makes no claim about Sarvam's retention. Set
  it to 0 days in the Sarvam dashboard before using voice.
- **Use synthetic data** for any external testing; never real customers, mobiles or amounts.
- **`X-Shop-Id` is not authentication.** The API picks the shop from this header (default
  shop 1). It is a demo-level separation, not security: any client that can reach the API can
  act on any shop. Do not expose DukaanSaathi to untrusted networks or store real customer
  data in it until proper authentication and per-shop authorization exist.

## Current limitations

- **Live voice not verified:** Saaras accuracy, Bulbul pronunciation (amounts, dates, names,
  "UPI" in Hindi and Telugu), latency, and real browsers / phones are still to be tested.
- **Sarvam retention** must be checked by the workspace owner before any live voice test.
- **Hindi and Telugu wording** (UI strings, replies, spoken text) needs a native speaker's
  review. Sarvam recommends no Telugu persona; `kavitha_te_conversation` is a first choice.
- **No transcript confidence** from Saaras; reviewing the transcript before Send is the safeguard.
- **Phones need HTTPS** for the microphone; plain HTTP works only on `localhost`.
- **Old messages** have no audio controls after a reload (they cannot be told apart from previews).
- **No authentication**; in-memory rate limits per shop are a demo-level credit guard.
- **Prototype:** passing tests is not a production sign-off.

## Roadmap

Round 3 ideas (not implemented):

- Expenses and profit tracking.
- Weekly and monthly reports.
- Inventory and low-stock alerts.
- More guided multilingual onboarding.
- Exports and integrations.

## Project status

Round 2 (P0, P1, 2A–2D, 2U and 2E-1 to 2E-5) is implemented and tested in code; the live
voice evaluation awaits the Sarvam retention check. The project report PDF belongs in
[docs/project-report/](docs/project-report/) and has not been added yet.
