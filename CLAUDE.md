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
- Customers are identified by exact normalized match: first name → surname → mobile.
  Phonetic or transliteration matches are suggestions only. Never auto-select or merge.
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
  - `app/modules/`: business domains. Register new models in `alembic/env.py`.
  - `alembic/`: migrations. SQLite uses `render_as_batch=True`.
- `frontend/`: Vite + React 19 + TypeScript 7 + Tailwind 4. The browser calls `/api/*`,
  which Vite proxies to `VITE_API_PROXY_TARGET` (default `http://localhost:8000`).

## Commands (PowerShell, from the repo root)

- Backend tests: `cd backend; .\.venv\Scripts\python.exe -m pytest`
- Backend dev server: `cd backend; .\.venv\Scripts\alembic.exe upgrade head; .\.venv\Scripts\uvicorn.exe app.main:create_app --factory --reload`
- Frontend dev server: `cd frontend; npm run dev`
- Frontend checks: `cd frontend; npm run lint; npm run build`
- Full stack: `docker compose up -d --build`, then open http://localhost:5173

## Conventions

- Pinned Python dependencies live in `backend/requirements*.txt` (Python 3.13). Node 24.
- Every new backend feature gets pytest coverage. Tests use temporary SQLite files through
  `tests/conftest.py`'s `make_settings` (ignores the real `.env`).
- Migrations: `cd backend; .\.venv\Scripts\alembic.exe revision --autogenerate -m "..."`, then review the file by hand.
- UI strings live in `frontend/src/i18n/strings.ts`. Telugu and Hindi need a native speaker's review.
