# DukaanSaathi: notes for Claude Code

DukaanSaathi is a voice-first business assistant for kirana shop owners (Telugu, Hindi,
English). Two people share one laptop and one Claude Code session. Claude creates and
manages every file. Use "DukaanSaathi" as the product name everywhere.

Read `docs/architecture.md` before changing behaviour. It holds the approved product
rules. `docs/providers.md` holds the verified Sarvam AI support matrix.

## Hard rules (never break)

- The LLM only proposes structured data. It never writes to the database and never gets tools.
- Ledger writes happen only through the confirm endpoint, after explicit user confirmation, idempotently.
- Money is integer paise. No floats.
- Transactions are append-only. Corrections are reversal rows.
- Customers are identified by exact normalized match (canonical name or verified alias):
  first name → surname → mobile → explicit pick. Phonetic or transliteration matches are
  suggestions only. Never auto-select or merge.
- Canonical customer names are Latin script. Telugu/Hindi input gets a transliteration
  proposal that the shopkeeper confirms. Originals become verified aliases (`customer_aliases`).
- Sales and repayments for a customer who shares a full name with another active customer
  need `identity_confirmed: true` (otherwise `CUSTOMER_VERIFICATION_REQUIRED`).
- `X-Shop-Id` is demo-level shop selection, not authentication. Never describe it as secure.
- A repayment above the outstanding balance is never silently accepted. Advances need their
  own explicitly confirmed workflow.
- The daily summary says "cash collected", never "cash in hand". Cash and UPI are reported
  separately; credit is never money collected.
- UPI is a payment method the shopkeeper declares. Never claim or imply it was verified, and
  never assume a payment's method: if cash or UPI wasn't said, ask.
- Amount grounding compares normalized numeric values (200 = ₹200 = "do sau"), not literal strings.
- The app must start with no API keys. Typed input must always work.
- Build only the current phase. Round 3 features (expenses, inventory, suppliers, insights)
  are new packages under `backend/app/modules/` later. Don't add speculative abstractions now.

## Layout

- `backend/`: FastAPI app factory `app.main:create_app` (run with `--factory`).
  - `app/core/`: settings (`config.py`), engine and session (`db.py`), languages.
  - `app/providers/`: STT/TTS/LLM interfaces (`base.py`), mocks, `sarvam.py` (the Sarvam LLM,
    2D; standard-library HTTP, key only in the header, never logged), `sarvam_speech.py`
    (Saaras STT, 2E-1), `sarvam_tts.py` (Bulbul v4 Flash TTS, 2E-2; persona must match its language), `pool.py` (a bounded thread pool per provider kind: caller deadline,
    busy = refuse at once, slots returned on done or cancel), and `registry.py`
    (unknown, unimplemented or keyless providers fall back to mock).
  - `app/api/system.py`: `GET /api/health` (503 if the DB is down or migrations are pending)
    and `GET /api/capabilities`.
  - `app/modules/`: business domains, each with models, schemas, service and router.
    Register new models in `alembic/env.py`.
    - `shops/`: the `X-Shop-Id` dependency (`ShopId`). Default shop id is 1.
    - `customers/`: registration and updates, `normalize.py` (exact-match keys, Latin canonical
      check), `transliterate.py` (script detection, proposals, phonetic keys for suggestions),
      aliases, and progressive `identify_customer`.
    - `ledger/`: the only writer of financial rows. Preview/commit for sales, repayments and reversals.
    - `reports/`: the daily summary in the business timezone, and the outstanding list.
    - `assistant/`: Phase 2 chat. `nlu/` (tokens, lexicon per language, numbers, rules, roles,
      grounding, language, confirm words, `requests.py` for 2C questions / aliases / registration,
      `llm.py` for 2D LLM extraction that only fills gaps the rules leave, after grounding and
      agreement checks, never deciding cash or UPI; pure, no DB), `dialogue.py` (the step machine for one turn; sales, repayments, read-only
      questions, and alias / registration proposals kept in the conversation state and saved
      only on an explicit yes), `pending.py` (atomic confirmation), `service.py` (turn
      transaction + conditional state write), `locales/{en,hi,te}.py` (replies), `router.py`.
      Add language words to `nlu/lexicon.py`, not to the parser. Number words need a scale or
      currency word to count as money.
      Never hold a DB transaction across extraction or provider calls. Only `pending.confirm`
      calls `ledger.record_*` (with `commit=False`) from the chat.
    - `voice/`: 2E. `POST /api/voice/transcriptions` (raw audio body → text for review; checks
      in `audio.py`, per-shop in-memory limit in `limits.py`). Never stores audio or
      transcripts, never calls the assistant, never writes; rolls back the shop check first.
      `POST /api/voice/speech {turn_id}` (2E-2): MP3 for one stored assistant turn of the
      requesting shop only, spoken text built by `speech_text.py` (never browser text); reads
      the turn, rolls back, then calls Bulbul. Never stores audio; never triggered by the chat.
  - `app/core/`: `errors.py` (`DomainError` → `{"error": {code, message, details}}`), `money.py`
    (`Paise` = StrictInt), `clock.py` (`app.state.clock`, replaced in tests).
  - `alembic/`: migrations. SQLite uses `render_as_batch=True`. `0002` adds the append-only
    triggers, `0003` adds `customer_aliases`, `0004` adds the assistant tables
    (`conversations`, `conversation_turns`, `pending_actions`), and `0005` rebuilds
    `transactions` for UPI (`upi_paise`, `repayment_method`). `env.py` turns SQLite foreign
    keys off on the migration connection (a table rebuild needs it). On SQLite, Alembic
    commits each migration in its own transaction, so a migration that rebuilds a table must
    run `PRAGMA foreign_key_check` itself before it ends (as 0005 does); a violation then rolls
    that migration back. `env.py`'s final check only reports. Back up the database before any
    rebuild, and never re-run a migration on a database that already has it. Every transaction takes the SQLite write lock
    (`BEGIN IMMEDIATE`), so tests that read through the `db` fixture must `db.rollback()`
    before making more API calls.
- `frontend/`: Vite + React 19 + TypeScript 7 + Tailwind 4. The browser calls `/api/*`,
  which Vite proxies to `VITE_API_PROXY_TARGET` (default `http://localhost:8000`).
  - Hash routes live in `src/router.ts`. Screens are in `src/features/*`. API calls go
    through `src/api/client.ts`, which throws `ApiError` with the backend's error `code`.
  - Voice input (2E-3): `src/features/voice/` (`useVoiceRecorder` = MediaRecorder with track
    cleanup and the 28 s limit, `useVoiceInput` = one upload to `/api/voice/transcriptions`,
    `VoiceControls`). A transcript only fills the composer: never auto-send it. Tests use
    `src/test/fakeMedia.ts`; `mockApi` records raw bodies, headers and the query string, and
    can answer with a `blob`.
  - Spoken replies (2E-4): `useSpokenReplies` (OFF by default, only the switch changes it),
    `useVoicePlayback` (one `<audio>`, object URLs revoked, stop on new answer / mic / unmount),
    `SpeechControls`. A reply is speakable only if it leaves no pending action
    (`speakableTurns` in `ChatScreen.tsx`); history is never read.
  - Money: `src/lib/money.ts` parses rupee strings into integer paise without float math.
    The UI never decides balances or credit; it shows the server's preview and response.
    A form may compute an integer-paise display hint (the sale form's "₹X will be udhaar"
    line, `src/lib/breakdown.ts`) and use it to keep Review disabled, but the hint is not
    authoritative: the backend validates the full breakdown on its own, and only the
    backend's preview is what the shopkeeper confirms.

## Commands (PowerShell, from the repo root)

- Backend tests: `cd backend; .\.venv\Scripts\python.exe -m pytest`
- Backend dev server: `cd backend; .\.venv\Scripts\alembic.exe upgrade head; .\.venv\Scripts\uvicorn.exe app.main:create_app --factory --reload`
- Frontend dev server: `cd frontend; npm run dev`
- Frontend checks: `cd frontend; npm test; npm run lint; npm run build`
- Full stack: `docker compose up -d --build`, then open http://localhost:5173

## Conventions

- Pinned Python dependencies live in `backend/requirements*.txt` (Python 3.13). Node 24.
- Automated tests never call Sarvam: providers are tested with canned HTTP responses and the
  chat with a fake LLM. `backend/scripts/evaluate_llm.py` is the manual live evaluation (uses
  the real key from `.env`, about 60 small calls). `backend/scripts/evaluate_voice.py` is the
  manual live voice evaluation (synthetic fixture `tests/fixtures/voice_eval.json`); it refuses
  to run without `--confirm-retention`: never run it before the user confirms Sarvam's
  workspace retention setting. Results go to `docs/voice-evaluation.md`.
- Every new backend feature gets pytest coverage. Tests use temporary SQLite files through
  `tests/conftest.py`'s `make_settings` (ignores the real `.env`). `tests/api.py` has the request
  helpers, and the `clock` fixture controls timestamps.
- Frontend tests use Vitest + Testing Library. `src/test/helpers.tsx` has `mockApi`, which
  records every request, so tests can assert that nothing was saved before confirmation.
- Migrations: `cd backend; .\.venv\Scripts\alembic.exe revision --autogenerate -m "..."`, then review the file by hand.
- UI strings live in `frontend/src/i18n/strings.ts`. Telugu and Hindi need a native speaker's review.
