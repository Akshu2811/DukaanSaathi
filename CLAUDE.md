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
- The daily summary says "cash collected", never "cash in hand".
- Amount grounding compares normalized numeric values (200 = ₹200 = "do sau"), not literal strings.
- The app must start with no API keys. Typed input must always work.
- Build only the current phase. Round 3 features (expenses, inventory, suppliers, insights)
  are new packages under `backend/app/modules/` later. Don't add speculative abstractions now.

## Layout

- `backend/`: FastAPI app factory `app.main:create_app` (run with `--factory`).
  - `app/core/`: settings (`config.py`), engine and session (`db.py`), languages.
  - `app/providers/`: STT/TTS/LLM interfaces (`base.py`), mocks, and `registry.py`
    (unknown or unimplemented providers fall back to mock).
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
      grounding, language, confirm words, `requests.py` for 2C questions / aliases / registration;
      pure, no DB), `dialogue.py` (the step machine for one turn; sales, repayments, read-only
      questions, and alias / registration proposals kept in the conversation state and saved
      only on an explicit yes), `pending.py` (atomic confirmation), `service.py` (turn
      transaction + conditional state write), `locales/{en,hi,te}.py` (replies), `router.py`.
      Add language words to `nlu/lexicon.py`, not to the parser. Number words need a scale or
      currency word to count as money.
      Never hold a DB transaction across extraction or provider calls. Only `pending.confirm`
      calls `ledger.record_*` (with `commit=False`) from the chat.
  - `app/core/`: `errors.py` (`DomainError` → `{"error": {code, message, details}}`), `money.py`
    (`Paise` = StrictInt), `clock.py` (`app.state.clock`, replaced in tests).
  - `alembic/`: migrations. SQLite uses `render_as_batch=True`. `0002` adds the append-only
    triggers, `0003` adds `customer_aliases`, and `0004` adds the assistant tables
    (`conversations`, `conversation_turns`, `pending_actions`). Every transaction takes the SQLite write lock
    (`BEGIN IMMEDIATE`), so tests that read through the `db` fixture must `db.rollback()`
    before making more API calls.
- `frontend/`: Vite + React 19 + TypeScript 7 + Tailwind 4. The browser calls `/api/*`,
  which Vite proxies to `VITE_API_PROXY_TARGET` (default `http://localhost:8000`).
  - Hash routes live in `src/router.ts`. Screens are in `src/features/*`. API calls go
    through `src/api/client.ts`, which throws `ApiError` with the backend's error `code`.
  - Money: `src/lib/money.ts` parses rupee strings into integer paise without float math.
    The UI never calculates balances or credit; it shows the server's preview and response.

## Commands (PowerShell, from the repo root)

- Backend tests: `cd backend; .\.venv\Scripts\python.exe -m pytest`
- Backend dev server: `cd backend; .\.venv\Scripts\alembic.exe upgrade head; .\.venv\Scripts\uvicorn.exe app.main:create_app --factory --reload`
- Frontend dev server: `cd frontend; npm run dev`
- Frontend checks: `cd frontend; npm test; npm run lint; npm run build`
- Full stack: `docker compose up -d --build`, then open http://localhost:5173

## Conventions

- Pinned Python dependencies live in `backend/requirements*.txt` (Python 3.13). Node 24.
- Every new backend feature gets pytest coverage. Tests use temporary SQLite files through
  `tests/conftest.py`'s `make_settings` (ignores the real `.env`). `tests/api.py` has the request
  helpers, and the `clock` fixture controls timestamps.
- Frontend tests use Vitest + Testing Library. `src/test/helpers.tsx` has `mockApi`, which
  records every request, so tests can assert that nothing was saved before confirmation.
- Migrations: `cd backend; .\.venv\Scripts\alembic.exe revision --autogenerate -m "..."`, then review the file by hand.
- UI strings live in `frontend/src/i18n/strings.ts`. Telugu and Hindi need a native speaker's review.
