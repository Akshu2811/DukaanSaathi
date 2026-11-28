# DukaanSaathi

A voice-first AI business assistant for Indian kirana and small-shop owners. Shopkeepers
record sales, udhaar (credit), repayments and balances, and get daily summaries, by
talking in **Telugu, Hindi or English**.

Built for the Scaler × Wispr Flow India Ransom Voice Hackathon.

> **Status: Phase 0 (foundation).** The app starts with no API keys and shows backend,
> database and provider status, plus a language selector. The ledger, the conversation
> engine and live voice are added in Phases 1–4. See [docs/architecture.md](docs/architecture.md).

## Quick start (Docker)

Requires Docker Desktop. No `.env` and no API keys are needed.

```powershell
docker compose up -d --build
```

- App: http://localhost:5173
- API health: http://localhost:8000/api/health
- API docs: http://localhost:8000/docs

To stop the stack, run `docker compose down`. Your data stays in the `backend-data` volume;
to wipe it as well, run `docker compose down -v`.

## Local development (without Docker)

Requires Python 3.13 and Node 24.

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

Then open http://localhost:5173. The Vite dev server proxies `/api` to `localhost:8000`.

## Tests and checks

```powershell
cd backend; .\.venv\Scripts\python.exe -m pytest
cd frontend; npm run lint; npm run build
```

## Configuration

Copy `.env.example` to `.env` if you want to change anything. Every value is optional.
The provider settings (`STT_PROVIDER`, `TTS_PROVIDER`, `LLM_PROVIDER`) default to `mock`.
Sarvam AI support is planned for Phases 3–4. Supported languages and models are
documented in [docs/providers.md](docs/providers.md).

## Project layout

```
backend/    FastAPI, SQLAlchemy, Alembic, SQLite, provider interfaces
frontend/   React, TypeScript, Vite, Tailwind CSS
docs/       Architecture decisions and provider notes
```
