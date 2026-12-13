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
- Since Round 3 Module 4 every business endpoint needs a signed-in session (HttpOnly cookie); the
  shop comes from the session, and an `X-Shop-Id` naming another shop is refused (403). Never call
  the app production-secure: local HTTP, in-memory lockout, no MFA. Every new route must depend
  on the session (`tests/test_authorization.py` enumerates all routes and fails otherwise).
  `APP_ENV=production` refuses to start without `AUTH_COOKIE_SECURE=true` and https origins; keep
  that check. The lockout counts only FAILED attempts; per username it admits a check only while
  failures + checks in progress < 5, others wait (`auth/throttle.py`); never count successes.
  Login admission (`auth/gate.py`): at most 4 logins check a password at once, 64 wait, any more get
  503 `LOGIN_BUSY` with `Retry-After: 2` before anything else happens; waiting holds no thread. Keep
  `login` async and every path releasing its place. No global login rate limit (documented).
- A provider set to `sarvam` may only use `sarvam-105b`, `saaras:v4` or `bulbul:v4-flash` (the models
  Sarvam's written ZDR confirmation lists; `ZDR_MODELS` in `config.py`); startup refuses anything
  else. Never claim DukaanSaathi itself has zero data retention.
- A repayment above the outstanding balance is never silently accepted. Advances need their
  own explicitly confirmed workflow.
- The daily summary says "cash collected", never "cash in hand". Cash and UPI are reported
  separately; credit is never money collected.
- UPI is a payment method the shopkeeper declares. Never claim or imply it was verified, and
  never assume a payment's method: if cash or UPI wasn't said, ask. No form pre-selects one and
  no API or service defaults one (`RepaymentInput.method` is required since D-01, 11 Dec 2026).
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
    - `shops/`: the `ShopId` dependency: the signed-in session's shop (Round 3 Module 4); a
      different `X-Shop-Id` is 403. `GET /api/shops` lists only that shop; shops are created by
      `scripts/manage_users.py`, or by sign-up unless `AUTH_SIGNUP_ENABLED=false` (see `auth/`).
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
  - `app/core/`: `errors.py` (every error is `{"error": {code, message, details}}`; 422
    `VALIDATION_ERROR` never repeats input; unexpected = 500 `INTERNAL_ERROR`, still raised and logged),
    `limits.py` (`DbId`, `StrictDbId`, `CalendarDate`: use them for every request id and date), `money.py`
    (`Paise` = StrictInt), `clock.py` (`app.state.clock`, replaced in tests), `quantity.py` (Round 3:
    integer thousandths, `format_quantity`, whole-unit check), `confirmation.py` (the shared
    `confirmed` + `idempotency_key` schema), `idempotency.py` (`find_replay`, `commit_or_conflict`).
  - Round 3 Module 1 (`docs/architecture.md`, "Round 3, Module 1"):
    - `audit/`: append-only `audit_events`, written in the same transaction as the change
      (`service.record`, never commits); `GET /api/audit-events`.
    - `products/`: catalogue, confirmed aliases (exact match), `resolve` (exact phrase match,
      suggestions only otherwise), low-stock list. Products are deactivated, never deleted.
    - `inventory/`: append-only `stock_movements` (opening, adjustment, reversal, purchase,
      sale). Stock = sum of movements (`stock.py`). Preview, then confirmed idempotent commit;
      stock never goes below zero for tracked products. `lines.py` plans and writes product
      lines for purchases and sales (Module 2).
    - `assistant/stock_answers.py`: read-only stock and low-stock answers in the chat.
  - Round 3 Module 2 (`docs/architecture.md`, "Round 3, Module 2"):
    - `purchases/`: append-only `purchases` + `purchase_lines`; paid / partial / unpaid with the
      outstanding amount (no supplier accounts); date never in the future; reversal takes stock
      back out. Preview, then confirmed idempotent commit.
    - `sales/`: `sale_lines` on ledger sales, called only by the ledger. Optional `lines`; a sale
      without lines is exactly Round 2 (never reads `sale_lines`, response keys omitted).
      `STOCK_INSUFFICIENT` for tracked products; reversing the sale restores stock.
    - `assistant/sale_lines.py`: one product line for a chat sale only on an exact product match
      with one quantity; unit prices ("15 each") make the chat ask for the total.
    - NLU intents `purchase`, `expense`, `ambiguous` (explicit words only; Round 2 fallback to a
      sale unchanged). Expense and ambiguous save nothing. `tests/fixtures/round2_intent_baseline.json`
      pins the Round 2 parser's results.
    - Chat purchases: `assistant/purchase_flow.py` (asks for product, quantity, total, paid now,
      cash or UPI; never guesses) and `assistant/pending_purchases.py` (the `pending.confirm`
      protocol on the separate `pending_purchases` table; Round 2 `pending_actions` is unchanged).
      State key `pending_purchase_id`; one open preview per conversation across both tables;
      endpoints `/api/assistant/purchase-actions/{id}/confirm|cancel`; response fields
      `pending_purchase` / `purchase_result` are omitted when empty.
  - Round 3 Module 3 (`docs/architecture.md`, "Round 3, Module 3"):
    - `expenses/`: append-only `expenses` (fixed categories; cash or UPI always given, never
      assumed; money already paid, no unpaid bills); preview, then confirmed idempotent commit;
      reversal rows; audit. Stock bought for resale is a purchase, not an expense.
    - `reports/finances.py`: `GET /api/reports/finances?from=&to=` (read-only; money collected,
      expenses and supplier payments by cash / UPI, recorded net movement, balances both ways).
      Never "cash in hand", never profit. `/api/reports/daily` is unchanged.
    - Chat expenses: `assistant/expense_flow.py` (category, amount, cash or UPI; never guesses) and
      `assistant/pending_expenses.py` (the same protocol on `pending_expenses`). State key
      `pending_expense_id`; one open preview per conversation across all three pending tables;
      endpoints `/api/assistant/expense-actions/{id}/confirm|cancel`; response fields
      `pending_expense` / `expense_result` are omitted when empty. Category words
      (`lexicon.EXPENSE_CATEGORY_WORDS`) never start an expense by themselves. Since Day 2 (Guided
      Voice, D-03): with the shop paying or spending ("I spent 200 on transport", "ఇచ్చాను") they
      start an expense; with an unspecified "paid / gave" ("Paid 200 for transport") the chat asks
      "a sale, a repayment, or an expense?" (`Parsed.clarify`, state key `clarify`; one clear answer
      continues that flow with the amounts said, "customer" / unclear answers are asked again, at most
      three questions) and
      never guesses a customer; a name made only of category words is checked against registered
      customers by exact match only when it opens the message as the payer (`Parsed.clarify_name`:
      "Auto paid 200" with a customer "Auto" is a repayment; "Paid 200 for transport" is always
      asked). "spent / spend" are never a name; without "I / we" they are asked about too. Names are dropped only in an expense or that D-03 pattern, never
      just for containing a category word ("Auto Ramesh 500"). An expense preview can be corrected ("300", "UPI", "it was
      electricity"); the old preview is superseded, never saved.
  - Round 3 Module 4 (`docs/architecture.md`, "Round 3, Module 4"):
    - `auth/`: `users` and `sessions` (0011); scrypt passwords (`passwords.py`), login / logout / me,
      in-memory lockout (`throttle.py`), login admission gate (`gate.py`), `get_current_user` (cookie `ds_session`, puts the user id on
      `db.info` so `audit.record` fills `actor_user_id`). `core/origin.py` refuses cross-site writes.
    - Round 2 writes are audited in the same transaction (customers, aliases, sales, repayments,
      reversals); replays and refusals write no event. 0012 adds same-shop INSERT triggers on
      `transactions` and `customer_aliases` (never `pending_actions`).
    - `scripts/manage_users.py`: create owners / shops, reset password, (de)activate, list. Passwords
      only at a hidden prompt or `--password-stdin`, never as arguments, never printed.
    - Sign-up (13 Dec 2026): `POST /api/auth/register` (`auth/router.py`), the only write route with no
      session: shop name, username and password make a shop and its owner (`create_shop_with_owner`),
      then the ordinary login. Open to anyone unless `AUTH_SIGNUP_ENABLED=false`; at most
      `AUTH_SIGNUP_MAX_PER_HOUR` shops per hour (`auth/signup_limit.py`, in memory: 429 `SIGNUP_LOCKED`);
      it runs through the login gate. `GET /api/capabilities` reports `signup_enabled`. Keep the hourly
      limit and the off switch (`tests/test_signup.py`); never call open sign-up production-secure.
  - Day 2, Phase 2 (`docs/architecture.md`, "Day 2, Phase 2: SmartStock"):
    - `smartstock/`: read-only `GET /api/smartstock/overview` and `/api/smartstock/products/{id}`.
      Stock from `stock_levels`; units sold = un-reversed `sale` movements over 30 business days from
      the first stock entry (7 days minimum); reorder only to the configured threshold. Never writes,
      never invents a threshold or a lead time.
  - Day 2, Phase 3 (`docs/architecture.md`, "Day 2, Phase 3: Business Brain"):
    - `business_brain/`: read-only `GET /api/business-brain/summary?period=day|week` and `/best-sellers`.
      Reuses `daily_summary`, `finances` and the customer ledger; best sellers from un-reversed sale
      lines by value; profit is never calculated (no approved costing method; purchases are not COGS).
    - Off-script questions (12 Dec 2026): `nlu/llm.py` `question_fallback`. For a message with no
      amount that the rules cannot read, the LLM may name ONE of the existing read-only questions
      (fixed list; a customer name must be in the message). `Parsed.fallback_request` is used by
      `dialogue.on_text` only when nothing is in progress; the answer still comes from the report
      code. It can never start an entry and never returns a figure. Also by rule: "Who has not paid
      me yet?", "What is selling well?", "What should I restock?" (never starts a purchase), "What
      did Ramesh buy?" (history). `nlu/language.py`: plain English with no Hindi or Telugu word
      switches the reply back to English. An "ambiguous" entry replaces an open read-only question.
    - `scripts/seed_demo.py --username <owner>`: demonstration data for an EMPTY shop only, through
      the services (`tests/test_seed_demo.py`); five full months plus the current one (13 Dec 2026).
    - Review fixes (12 Dec 2026, `tests/test_assistant_review_fixes.py`): a how-word with a business
      word ("How was business this week?") is the sales question; "Who owes me (the most)?" is the
      outstanding question; a three-word name ("Ramesh Ramesh Seth", `Parsed.name_before`) is tried
      by exact match before its last two words, never as a suggestion; `NO_OUTSTANDING_BALANCE`
      carries `customer_name` / `customer_code` and the reply names the customer.
    - Chat: `assistant/nlu/brain.py` (pure; only messages without an amount) → `QueryRequest(kind="brain")`,
      answered by `assistant/brain_answers.py`; today's sales stay the Round 2 summary. Reply text only,
      no `result` (the frozen frontend's result card throws on types it does not know);
      `tests/test_chat_result_types.py` checks every chat result against `AssistantResultCard.tsx`.
  - Day 2, Shop-specific Memory (`docs/architecture.md`, "Day 2: Shop-specific Memory MVP"; no table):
    - `memory/`: read-only `GET /api/memory` (the session shop's product and customer aliases).
    - Chat: `nlu/requests.py` `ProductAliasRequest` ("noodles means / matlab / అంటే Maggi") and
      `MemoryRequest` (`list`: "What do you remember?"; `forget`: "forget noodles"), only without an
      amount; "forget" alone is still cancel. `dialogue.py` side step `confirming_memory`
      (`state["proposal"]` kinds `product_alias` / `forget`): saved or removed only on a typed yes via
      `products.add_alias` / `delete_alias` and `customers.delete_alias` with `commit=False`; no card
      in the API (`proposal` / `offer` stay null). "remember X as Y" stays `AliasRequest`: a product
      alias only when no customer matches and a product is named. Conflicts (user decision): another
      product's name or alias, or a chat command word, is never saved: `products.alias_conflict`, used by
      `add_alias` (API 409 `ALIAS_TAKEN` / `ALIAS_IS_PRODUCT_NAME`, 422 `ALIAS_RESERVED_WORD`) and the chat
      (no proposal; re-checked at the yes). Older data may still share an alias: listed, never picked.
      A new or renamed product name may not be another product's alias, inactive included (409
      `PRODUCT_NAME_IS_ALIAS`, checked only when the name changes). The chat list is reply text only
      (no `result`: the frozen frontend draws unknown result types as the daily summary).
  - Monthly Profit & Loss (13 Dec 2026, `docs/architecture.md`, "Monthly Profit & Loss"):
    - `performance/`: read-only `GET /api/business-performance/monthly?month=YYYY-MM&history=1-11`.
      Gross profit = net sales − cost of products sold; net profit = gross profit − expenses. Cost of a
      sale line = weighted average cost of stock on hand, replayed from `stock_movements` (`CostBook`;
      opening stock at the product's cost price; untracked products: average purchase price up to the
      sale day). Any sale without lines or a product without a known cost → profit is `null`, never
      estimated. Purchases are never expenses or COGS; repayments are never sales; a reversal counts in
      the month it is recorded. Reasons are deterministic codes (no LLM). Business Brain's profit
      refusal is unchanged (a separate decision). Frontend `features/dashboard/BusinessPerformance.tsx`.
  - `docs/round-3/ROUND_3_FINAL_VERIFICATION_CHECKLIST.md`: the single list of outstanding Round 3
    checks; update it after every phase.
  - `alembic/`: migrations. SQLite uses `render_as_batch=True`. `0002` adds the append-only
    triggers, `0003` adds `customer_aliases`, `0004` adds the assistant tables
    (`conversations`, `conversation_turns`, `pending_actions`), and `0005` rebuilds
    `transactions` for UPI (`upi_paise`, `repayment_method`), and `0006` adds `products`,
    `product_aliases`, `stock_movements` and `audit_events` (append-only and same-shop triggers;
    its downgrade refuses while those tables have rows), and `0007` adds `purchases`,
    `purchase_lines` and `sale_lines` (same rules), and `0008` adds `pending_purchases` (additive;
    its triggers refuse a pending purchase beside a pending sale or repayment, and its downgrade
    refuses while it has rows), and `0009` adds `expenses` (append-only; downgrade refuses with
    rows), and `0010` adds `pending_expenses` and one trigger on `pending_purchases` (no table is
    rebuilt; `pending_actions` is untouched), and `0011` adds `users` and `sessions` (downgrade refuses
    with users), and `0012` adds three same-shop triggers on Round 2 tables (no rebuild), and `0013` adds
    `shop_name_keys` (unique normalized shop names; `shops` unchanged). `env.py` turns SQLite foreign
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
    `VoiceControls`). A transcript only fills the composer: never auto-send it, except in
    Hands-free (`useHandsFree`, OFF by default, only its switch changes it; needs speech input and
    output): then the transcript is sent as an ordinary message, every new reply is read aloud (a
    preview included), the recording ends after a pause (`createSilenceWatch`), and the microphone
    opens again only while the assistant waits for an answer. Saving still needs an explicit yes.
    The pause detection has unit tests only; it has not been tried with a real microphone. Tests use
    `src/test/fakeMedia.ts`; `mockApi` records raw bodies, headers and the query string, and
    can answer with a `blob`.
  - Purchases (Round 3 Module 2): `src/features/purchases/PurchasesScreen.tsx` (`#/purchases`);
    no default payment method; quantities parsed with `parseQuantityToMilli` (`src/lib/quantity.ts`).
    In the chat, `PendingPurchaseCard.tsx` shows a purchase preview and uses the purchase endpoints.
  - Products and stock (12 Dec 2026): `src/features/products/` (`#/products`, `/products/new`,
    `/products/:id`, `/products/:id/edit`): list, add / edit (no unit pre-selected), opening stock
    and corrections (preview, then confirm with an idempotency key), stock history with undo for
    opening and correction entries only, other names saved or removed only after an explicit yes,
    and SmartStock's explanation shown as sent. The screens never compute stock.
    `features/dashboard/DashboardExtras.tsx` adds read-only cards (this week, expenses today, low
    stock, best sellers, restock, recent activity); a card whose request fails is left out. Never
    profit, never "cash in hand".
  - Sign-in (Round 3 Module 4): `src/features/auth/` (`useAuth` asks `/auth/me`; any 401 returns to
    `SignInScreen`; sign-out revokes on the server and forgets the stored conversation id). Nothing
    but sign-in renders while signed out. `client.ts` `onSignedOut`. Vite proxy keeps `changeOrigin: false`.
  - Expenses (Round 3 Module 3): `src/features/expenses/ExpensesScreen.tsx` (`#/expenses`, linked
    from the dashboard): no default category or method; the "Money in and out" card shows the
    backend's finances figures as they are. `PendingExpenseCard.tsx` in the chat.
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
  `tests/conftest.py`'s `make_settings` (ignores the real `.env`; low scrypt cost). `tests/api.py` has the
  request helpers, and the `clock` fixture controls timestamps. The `client` fixture is signed in as
  shop 1's owner; `new_shop(client)` makes another shop with a signed-in owner and `headers(shop)`
  carries that owner's session; `anonymous_client` has none; `sign_in(client)` for clients a test builds.
- Frontend tests use Vitest + Testing Library. `src/test/helpers.tsx` has `mockApi`, which
  records every request, so tests can assert that nothing was saved before confirmation.
- Migrations: `cd backend; .\.venv\Scripts\alembic.exe revision --autogenerate -m "..."`, then review the file by hand.
- UI strings live in `frontend/src/i18n/strings.ts`. Telugu and Hindi need a native speaker's review.
