# DukaanSaathi

A voice-first AI business assistant for Indian kirana and small-shop owners. Shopkeepers
record sales, udhaar (credit), repayments and balances, and get daily summaries, by
talking in **Telugu, Hindi or English**.

Built for the Scaler × Wispr Flow India Ransom Voice Hackathon.

> **Status: Phase 1 (customer identity and ledger foundation).**
>
> - Working screens for the dashboard, customers, recording sales (cash, credit or both) and
>   payments, customer ledgers, transaction history and the daily summary, in Telugu, Hindi
>   and English.
> - Customer names are saved in English letters. Telugu and Hindi spellings are kept as
>   verified aliases, so customers can be found in any of the three scripts.
> - Every financial write is previewed and then explicitly confirmed.
>
> - **Phase 2, milestones 2A–2B:** a text chat on the home screen records **sales and
>   customer payments in Telugu, Hindi and English**, including romanized and code-mixed
>   messages, in cash and udhaar.
>   - It shows where each amount came from.
>   - It asks one question whenever an amount or customer is unclear.
>   - It saves only after an explicit Confirm or "yes" (అవును / हाँ).
>   - No API keys are needed.
>
> - **2C:** balance, history and today's summary questions, nicknames and new customers in
>   the chat.
> - **2U:** sales split into cash, UPI and udhaar, and repayments in cash or UPI, in the forms
>   and the chat. **UPI is what the shopkeeper declares**: nothing is verified with a bank or
>   UPI app, and there is no payment gateway, QR code or reconciliation.
>
> - **2D:** optional Sarvam LLM extraction (`LLM_PROVIDER=sarvam` plus `SARVAM_API_KEY`) helps
>   read messages the rules can't, such as amounts with no cue word. Its answers are checked
>   against the message and the rules, it never decides cash or UPI, and every entry still
>   needs your confirmation. Without a key, everything works through the rules.
>
> - **2E (in progress):** voice. 2E-1 adds the backend speech-to-text endpoint
>   (`STT_PROVIDER=sarvam`, Saaras). It only turns a recording into text for you to review;
>   the microphone and spoken replies come in the next steps.
>
> See [docs/architecture.md](docs/architecture.md).

> **Privacy: what is sent to Sarvam.** With `LLM_PROVIDER=sarvam`, the text of some chat
> messages, those the built-in rules cannot fully read (for example an amount with no word
> saying what it is), is sent to Sarvam's external API to help interpret it. That text can
> include customer names and amounts you typed. Messages the rules understand on their own,
> short answers ("500", "cash"), questions and record requests are not sent, and nothing
> from the database is sent. The API key stays on the backend and is never sent to the
> browser or written to logs. If Sarvam fails or is slow, the app falls back to the rules.
> Avoid typing sensitive details the shop doesn't need. With `STT_PROVIDER=sarvam`, each
> recording you choose to transcribe is sent to Sarvam's speech API; the backend keeps it only
> in memory for that request and never stores or logs the audio or the transcript. Sarvam
> keeps workspace data indefinitely unless the workspace owner sets a retention period, so
> set it to 0 days in the Sarvam dashboard before using voice. With the default
> `LLM_PROVIDER=mock` and `STT_PROVIDER=mock`, nothing is sent anywhere. Details:
> [docs/providers.md](docs/providers.md).

> **Security notice: `X-Shop-Id` is not authentication.** The API picks the shop from the
> `X-Shop-Id` request header, or uses shop 1 when the header is absent. This is a
> demo-level way to keep shops' data separate. It is **not** authentication or
> authorization: any client that can reach the API can send any shop id and read or write
> that shop's data. DukaanSaathi is **not** a secure multi-tenant system. Do not expose
> it to untrusted networks or store real customers' data in it until proper user
> authentication and per-shop authorization have been added.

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
cd frontend; npm test; npm run lint; npm run build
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
