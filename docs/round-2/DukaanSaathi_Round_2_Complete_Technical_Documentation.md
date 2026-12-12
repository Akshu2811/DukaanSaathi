# DukaanSaathi: Round 2 Complete Technical Documentation

**A voice-first business assistant for kirana shops, in Telugu, Hindi and English**

| | |
|---|---|
| Document type | Technical audit, architecture reference, debugging history and Round 3 readiness review |
| Repository | `https://github.com/Akshu2811/DukaanSaathi`, branch `main` |
| Code audited at | commit `9054c18` (HEAD, identical to `origin/main`) |
| Audit date | 8 December 2026 |
| Revision | 9 December 2026: history corrected after the historical accuracy audit (`docs/round-2/DukaanSaathi_Historical_Accuracy_Audit.md`) |
| Audience | The two DukaanSaathi developers, a hackathon mentor or judge |
| Method | Source, migrations, tests, docs and Git history read directly; test suites run; four local Claude Code session logs reviewed |

---

## 1. About this document

### 1.1 What this document is

This is a complete technical record of DukaanSaathi as it exists at the end of Round 2. It is written for two people who built the product with heavy help from Claude Code and who now need to be able to explain, debug and extend it on their own.

Every factual claim was checked against one of these sources:

1. **The source code** at commit `9054c18` (backend, frontend, migrations, Docker files, configuration).
2. **The Git history**: all 11 commits, their messages and file changes.
3. **The test suites**, run during this audit on 8 December 2026.
4. **The project documents** in the repository: `README.md`, `CLAUDE.md`, `docs/architecture.md`, `docs/providers.md`, `docs/voice-evaluation.md`, `docs/voice-demo-checklist.md`, `docs/project-report/`.
5. **Claude Code session logs** stored locally in the user's Claude Code project folder (four sessions; the main session has 92 user-role entries, of which 45 are prompts written by the developers and the rest are task notifications, images and continuation notices). These give the original requirements, review findings and bug reports.

### 1.2 Evidence labels used in this document

| Label | Meaning |
|---|---|
| **Verified (code)** | Read directly in the source at `9054c18`. |
| **Verified (run)** | Executed during this audit and the result observed. |
| **Verified (git)** | Seen in `git log` / `git show`. |
| **Recorded (session)** | Stated in a Claude Code session log (a prompt, a review result or a final report). Not re-executed. |
| **Recorded (docs)** | Stated in a repository document. Not re-executed. |
| **Historical detail not recoverable from available records** | The evidence does not exist locally. Nothing is invented to fill the gap. |
| **Retrospective analysis** | This audit's own analysis, written now. It is not a record of what the team discussed at the time. |

### 1.3 How each chapter is written

Where it helps, a topic is explained in four steps:

1. **In everyday words**: an analogy or plain description.
2. **How it is built**: the technical implementation, with file paths.
3. **In DukaanSaathi**: a concrete example from this project.
4. **Why it matters**: the consequence of the design.

> **Note on names.** The product name is DukaanSaathi. Early prompts spell it "DukanSaathi"; the code and docs use "DukaanSaathi" everywhere.

### 1.4 What was not done in this audit

- No application source file, migration, database or Git ref was changed. Only files in `docs/round-2/` were created.
- Revised on 9 December 2026: the corrections listed in `DukaanSaathi_Historical_Accuracy_Audit.md` were applied to the historical chapters. No technical content changed.
- No live Sarvam API call was made. Live results quoted here come from the repository's own evaluation records.
- The running Docker stack and its database were not opened or queried.
- The production build (`npm run build`) was run once to verify it; its output goes to `frontend/dist/`, which Git ignores.

---

## 2. Project overview

### 2.1 The problem

**In everyday words.** A kirana shop owner sells on credit ("udhaar") to regular customers and keeps the record in a paper notebook. At the end of the day they want to know: how much did I sell, how much cash did I collect, and who owes me what? Existing apps expect them to tap through forms in English. Many shopkeepers would rather just *say* "Ramesh took goods worth 500, paid 200 cash" in Telugu or Hindi.

**The product goal.** Let the shopkeeper record sales, repayments and customers, and ask questions about balances and the day's business, by typing or speaking in Telugu, Hindi or English. The app must never save money records it is unsure of.

### 2.2 The users

- **Primary user:** a kirana or small-shop owner, possibly not comfortable with English software, speaking Telugu, Hindi, English, or a mix ("code-mixing").
- **Their customers** do not use the app. They appear only as records (name, optional mobile number, balance).

### 2.3 The solution in one paragraph

DukaanSaathi is a web app (React frontend, FastAPI backend, SQLite database). The shopkeeper types or speaks a sentence. Speech is turned into text by **Sarvam Saaras**; the shopkeeper reviews and edits that text before sending it. A **rule-based language parser** reads amounts, names and intent in three languages; only when the rules cannot fully read a sale or payment does it ask the **Sarvam 105B** language model for help, and that help is checked before use. The backend then identifies the customer exactly, builds a **preview** of what would be saved, and waits for an **explicit "yes"**. Only then does it write one **append-only ledger row**. Replies can be spoken back by **Sarvam Bulbul v4 Flash**, if the shopkeeper switches spoken replies on.

### 2.4 Technology stack (verified against the code)

| Layer | Technology | Version (pinned or declared) | Where |
|---|---|---|---|
| Frontend framework | React | ^19.3.1 | `frontend/package.json` |
| Frontend language | TypeScript | ~7.0.2 | `frontend/package.json` |
| Build tool / dev server | Vite | ^8.4.0 | `frontend/package.json` |
| Styling | Tailwind CSS | ^4.3.5 | `frontend/package.json` |
| Frontend tests | Vitest, Testing Library, jsdom | Vitest ^5.1.2 | `frontend/package.json` |
| Frontend lint | oxlint | ^1.94.0 | `frontend/.oxlintrc.json` |
| Backend framework | FastAPI | 0.165.0 | `backend/requirements.txt` |
| Server | Uvicorn | 0.55.0 | `backend/requirements.txt` |
| ORM | SQLAlchemy | 2.1.9 | `backend/requirements.txt` |
| Migrations | Alembic | 1.20.1 | `backend/requirements.txt` |
| Validation | Pydantic / pydantic-settings | 2.14.4 / 2.16.3 | `backend/requirements.txt` |
| Database | SQLite (WAL mode) | bundled with Python 3.13 | `backend/app/core/db.py` |
| Backend tests | pytest, httpx2 (TestClient) | 9.2.0 / 2.16.2 | `backend/requirements-dev.txt` |
| Speech-to-text | Sarvam Saaras `saaras:v4` | configurable | `backend/app/providers/sarvam_speech.py` |
| Text-to-speech | Sarvam Bulbul `bulbul:v4-flash` | configurable | `backend/app/providers/sarvam_tts.py` |
| Language model | Sarvam `sarvam-105b` | configurable | `backend/app/providers/sarvam.py` |
| Containers | Docker Compose; `python:3.13-slim`, `node:24-alpine` | | `docker-compose.yml`, `*/Dockerfile` |
| Version control | Git, GitHub (`Akshu2811/DukaanSaathi`) | | |

There is **no HTTP client library** for Sarvam: all three providers use Python's standard library (`urllib.request`). There is **no frontend router library**: routing is a 35-line hash router (`frontend/src/router.ts`). There is **no state-management library** (no Redux etc.): React state and hooks only.

### 2.5 Hard product rules (from `CLAUDE.md` and `docs/architecture.md`, verified in code)

These rules shape every chapter that follows.

| # | Rule | Where it is enforced |
|---|---|---|
| R1 | The LLM only proposes structured data. It never writes to the database and has no tools. | `providers/base.py` (`LLMProvider.complete_json` returns a dict only); `assistant/nlu/llm.py` |
| R2 | Ledger writes happen only after explicit confirmation, idempotently. | Ledger `_Confirmation` schema (`confirmed: true` + `idempotency_key`); `assistant/pending.py` |
| R3 | Money is integer paise. No floats. | `core/money.py` (`StrictInt`), `BigInteger` columns, `frontend/src/lib/money.ts` |
| R4 | Transactions are append-only; corrections are reversal rows. | Triggers in migration `0002`; `ledger/service.py` |
| R5 | Customers are identified by exact normalized match; phonetic matches are suggestions only. | `customers/service.py` (`identify_customer`) |
| R6 | Canonical customer names are Latin script; native spellings become verified aliases. | `customers/normalize.py`, `transliterate.py`, `customer_aliases` table |
| R7 | Namesakes need `identity_confirmed: true` for sales and repayments. | `ledger/service.py` (`CUSTOMER_VERIFICATION_REQUIRED`) |
| R8 | `X-Shop-Id` is demo-level shop selection, not authentication. | `shops/deps.py`, API description in `main.py` |
| R9 | A repayment above the outstanding balance is never silently accepted. | `ledger/service.py` (`REPAYMENT_EXCEEDS_BALANCE`) |
| R10 | The daily summary says "cash collected", never "cash in hand"; cash and UPI separate; credit is never collected money. | `reports/service.py`, `reports/router.py` field descriptions |
| R11 | UPI is declared, never verified; a payment method is never assumed. | `assistant/nlu/grounding.py` (asks "cash or UPI?"); UI notes |
| R12 | Amount grounding compares normalized values (200 = ₹200 = "do sau"). | `assistant/nlu/numbers.py`, `grounding.py`, `llm.py` |
| R13 | The app starts with no API keys; typed input always works. | `core/config.py` defaults; `providers/registry.py` falls back to mock |
| R14 | Build only the current phase; no speculative Round 3 abstractions. | Process rule (see Chapter 3) |


## 3. The development journey

### 3.1 How the project was built

**In everyday words.** The team worked like a small company with a strict reviewer. Each piece of work ("milestone") was planned first, reviewed, built, reviewed again by an independent pass, fixed, and only then committed. Claude Code wrote the code; the two developers wrote the requirements, approved plans and decided what to fix.

**What the records show (Recorded (session)).** The main Claude Code session ran from 28 November 2026, 19:16 IST, to 30 November 2026, 22:40 IST (its last recorded event). Its prompts follow a repeated pattern:

1. **Plan request**: "inspect the codebase, propose a plan, do not modify code yet."
2. **Plan corrections** by the developers (for example, the confirmation-design fix in 2A).
3. **Implementation** of exactly one milestone.
4. **Independent pre-commit review** ("PASS WITH CONCERNS" verdicts appear for 2U, 2D and the 2D final verification; the 2E-1 review returned "ready to accept" with six Low findings).
5. **Approved fixes only**, with an explicit "do not expand scope".
6. **Final verification**, then a commit with an exact message, and (later) a push.

The memory note saved in the project (`phase-gated-verified-work`) records the same rule: build one approved phase at a time, verify by running, and report honestly.

### 3.2 Timeline

All times are IST (+05:30), from `git log --date=iso`. "Pushed" is verified for every commit: `git ls-remote origin` on 8 December 2026 returned `refs/heads/main = 9054c18…`, and all 11 commits are ancestors of it. The pushes themselves are in the session log (see 4.4): the first nine commits reached GitHub together on 30 Nov at 15:38 IST, and `55eb24a` and `9054c18` were pushed the same evening. Session logs store UTC; times from them are given in IST here unless marked UTC.

| # | Milestone | Commit | Date (IST) | Files | +/− lines | What it delivered |
|---|---|---|---|---|---|---|
| 1 | **P0** Foundation | `832d338` | 28 Nov 20:06 | 57 | +4,077 | FastAPI app factory, settings, SQLite + Alembic baseline, `/api/health`, `/api/capabilities`, mock STT/TTS/LLM providers, React shell with language selector, Docker Compose |
| 2 | **P1** Customer identity and ledger (incl. corrections) | `e134e79` | 28 Nov 23:49 | 86 | +9,518 / −83 | Shops, customers, aliases, append-only ledger, preview/commit, reversals, daily report, frontend forms |
| 3 | **2A** English text assistant (sales) | `5aa7587` | 29 Nov 05:38 | 41 | +4,226 / −90 | Conversations, rule-based NLU, dialogue steps, pending actions, atomic confirmation |
| 4 | **2B** Telugu/Hindi + repayments | `e3c6868` | 29 Nov 06:09 | 33 | +2,403 / −413 | Lexicons, native-script tokens, number words, language detection, `hi`/`te` reply templates, repayments in chat |
| 5 | **2C** Customer identity and questions in chat | `cdf8b31` | 29 Nov 17:36 | 28 | +3,553 / −59 | Balance/history/summary questions, alias proposals, conversational registration |
| 6 | **2U** UPI as a payment method | `58591c9` | 29 Nov 19:28 | 49 | +2,909 / −426 | Migration 0005 (`upi_paise`, `repayment_method`), cash/UPI/udhaar split everywhere |
| 7 | **2D** Sarvam LLM extraction | `6e4099c` | 29 Nov 21:43 | 31 | +1,778 / −33 | `SarvamLLM`, checked LLM extraction, evaluation script |
| 8 | **2E-1** Saaras speech-to-text (backend) | `d9d5104` | 30 Nov 04:19 | 22 | +1,360 / −51 | `/api/voice/transcriptions`, upload checks, `ProviderPool`, rate limiter |
| 9 | **2E-2 to 2E-5** TTS, microphone, playback, evaluation | `043f857` | 30 Nov 15:38 | 40 | +4,755 / −131 | Bulbul v4 Flash TTS, `/api/voice/speech`, recorder, transcript review, spoken replies, evaluation harness, README |
| 10 | Post-test fixes and docs | `55eb24a` | 30 Nov 22:00 | 11 | +642 / −328 | Surname-answer fix, daily-summary phrasing fix, README rewrite, live evidence recorded |
| 11 | Project report | `9054c18` | 30 Nov 22:34 | 4 | +513 / −4 | Corrected project-report PDF and its HTML source |

Totals: 11 commits, 402 file changes, about 35,734 lines added and 1,618 removed (the frontend `package-lock.json` accounts for about 3,000 of the added lines).

```mermaid
gantt
    title DukaanSaathi Round 2 commits (IST)
    dateFormat YYYY-MM-DD HH:mm
    axisFormat %d %b %H:%M
    section Foundation
    P0 832d338            :milestone, 2026-11-28 20:06, 0m
    P1 e134e79            :milestone, 2026-11-28 23:49, 0m
    section Assistant
    2A 5aa7587            :milestone, 2026-11-29 05:38, 0m
    2B e3c6868            :milestone, 2026-11-29 06:09, 0m
    2C cdf8b31            :milestone, 2026-11-29 17:36, 0m
    2U 58591c9            :milestone, 2026-11-29 19:28, 0m
    2D 6e4099c            :milestone, 2026-11-29 21:43, 0m
    section Voice
    2E-1 d9d5104          :milestone, 2026-11-30 04:19, 0m
    2E-2..5 043f857       :milestone, 2026-11-30 15:38, 0m
    section Release
    Fixes 55eb24a         :milestone, 2026-11-30 22:00, 0m
    Report 9054c18        :milestone, 2026-11-30 22:34, 0m
```

> **Important: milestone naming.** The prompts sometimes say "Phase 2", "Round 2", "milestone 2A" or "2E-3". In this document **P0** and **P1** are the foundation phases, and **2A–2E** (plus **2U**) are the Phase 2 milestones of the hackathon's Round 2. The architecture document's own phase table (P0–P5) is an early plan; the actual work was organised as the milestones above.

### 3.3 Before P0: the product brief and the approved architecture

- **Original requirement (Recorded (session), 28 Nov 13:46 UTC).** "Build a hackathon product called DukanSaathi for the Scaler x Wispr Flow India … Voice Hackathon. Act as a senior software architect … prepare a practical implementation plan."
- **The first plan was corrected before any code** (prompt "Change decisions first", then an approval with adjustments). The adjustments that survive in `docs/architecture.md`:
  - progressive customer identification (first name → surname → mobile → explicit pick);
  - a repayment above the balance is never silently accepted;
  - the daily summary must not say "cash in hand";
  - amount grounding must compare numeric values, not strings.
- A first session (`27703111…`) was interrupted twice; the work continued in the main session (`15c90b9a…`).

### 3.4 P0: Project foundation (`832d338`)

| Question | Answer |
|---|---|
| Requirement | A runnable skeleton: backend, frontend, database with migrations, provider interfaces, Docker. |
| Why | Every later milestone needs a place to live, a test harness and a way to start without API keys. |
| Created | `backend/app/main.py` (app factory), `core/config.py`, `core/db.py`, `core/languages.py`, `api/system.py`, `providers/base.py`, `mock.py`, `registry.py`, `alembic/` with `0001_baseline.py`, backend tests (health, capabilities, provider fallback, config, migrations); `frontend/` shell (`App.tsx`, `LanguageSelector`, `SystemStatusPanel`, `useSystemStatus`, i18n strings); `docker-compose.yml`, both Dockerfiles; `CLAUDE.md`, `docs/architecture.md`, `docs/providers.md`. |
| Architectural decisions | App factory (`create_app`) so tests build isolated apps; provider interfaces with mock defaults and a registry that **never fails startup**; SQLite in WAL mode on a named Docker volume; Alembic from day one. |
| Challenges / bugs | No bug of note is recorded. The session log keeps the P0 test runs (13 backend tests passed) and one failed `git commit` attempt (a PowerShell here-string read as a pathspec), retried at once with a message file. |
| Verification | Commit message lists the tests added. Recorded (git). |
| Pushed | Yes, but only on 30 Nov at 15:38 IST, together with the next eight commits (see 4.4). |
| Lesson (retrospective analysis) | Starting with mocks and a capabilities endpoint made "the app must start with no keys" testable from the first day. |

### 3.5 P1: Customer identity and ledger foundation (`e134e79`)

| Question | Answer |
|---|---|
| Requirement | Customer management and a financial ledger engine, then a second round of "Phase 1 corrections" before Phase 2 (Recorded (session), prompts #6 and #9). |
| Why | The assistant can only be safe if the underlying ledger enforces the money rules on its own. |
| Created | Migrations `0002_customers_ledger.py` (shops, customers, transactions, append-only triggers, default shop) and `0003_customer_aliases.py`; `core/clock.py`, `core/errors.py`, `core/money.py`; modules `customers/` (models, normalize, transliterate, schemas, service, router), `ledger/`, `reports/`, `shops/`; 14 backend test files; frontend screens for customers, sales, repayments, history and dashboard; `lib/money.ts`; `router.ts`; `test/helpers.tsx`. |
| The "corrections" (prompt #9) | Canonical customer names in Latin script (transliterated, never translated), a `customer_aliases` table for verified spellings, the strict identification order, mandatory surname, mobile mandatory only for duplicate full names, unique mobile per shop, a daily summary with separate categories (sales, cash, credit, repayments, reversals, net, outstanding), reversal integrity, and documenting `X-Shop-Id` as not authentication. |
| Decisions | Preview + commit endpoints with `idempotency_key`; balance always computed as `SUM(balance_delta_paise)`; database CHECK constraints and triggers that back up the service rules; `BEGIN IMMEDIATE` on every transaction. |
| Bugs | The corrections were **requirement changes and enhancements**, not bug fixes. Test failures during the work are in the session log (for example `test_telugu_and_hindi_names_can_be_registered`, and failing `CustomerFinder` and `RecordSaleScreen` tests) but are not reconstructed here. |
| Verification | `test_migrations.py` upgrades a database populated at 0002 and compares every row after 0003 (Verified (code)). |
| Pushed | Yes, on 30 Nov at 15:38 IST, in the first push (see 4.4). |
| Lesson (retrospective analysis) | Putting rules in the database (CHECK, UNIQUE, triggers) means even a future bug in Python cannot silently break the ledger. |

### 3.6 2A: Text assistant for English sales (`5aa7587`)

| Question | Answer |
|---|---|
| Requirement | A typed chat that turns "Ramesh bought goods worth 500, paid 200 cash" into a confirmed sale, with no LLM and no API key. |
| Created | Migration `0004_assistant_conversations.py`; `assistant/dialogue.py`, `pending.py`, `service.py`, `router.py`, `schemas.py`, `models.py`, `replies.py`, `locales/en.py`; `nlu/tokens.py`, `numbers.py`, `rules.py`, `roles.py`, `grounding.py`, `confirm.py`; frontend `ChatScreen`, `ChoiceCards`, `PendingActionCard`. |
| Plan corrections (Recorded (session), prompts #12, #13) | **Amount grounding strengthened**: numbers must match numerically. **Confirmation design fixed before coding** (see Bug 1 in Chapter 11): the plan would have set `status='confirmed'` before `transaction_id` existed, which the CHECK constraint forbids. The approved design inserts and flushes the ledger row first, then sets status and `transaction_id` in one conditional UPDATE, in one transaction. The developers also asked to verify that `state_version` really prevents lost conversation updates. |
| Decisions | Pending actions in their own table with a partial unique index (one live action per conversation); conversation state written only with `UPDATE … WHERE state_version = :read`; the shop-check transaction is rolled back **before** extraction so no lock is held while text is understood. |
| Verification | `test_assistant_confirmation.py` and `test_assistant_state.py` cover 10 concurrent messages and 10 concurrent confirmations producing one ledger row (Recorded (docs), Verified (code)). |
| Pushed | Yes, on 30 Nov at 15:38 IST, in the first push (see 4.4). |
| Lesson (retrospective analysis) | Reviewing a design against the database constraints *before* coding caught a bug that would otherwise have shown up only under concurrency. |

### 3.7 2B: Telugu, Hindi and repayments (`e3c6868`)

| Question | Answer |
|---|---|
| Requirement | The same chat in Telugu and Hindi, plus customer repayments in all three languages (Recorded (session), prompt #17). |
| Created | `nlu/lexicon.py`, `nlu/language.py`, `locales/hi.py`, `locales/te.py`, tests `test_assistant_multilingual.py`, `test_assistant_nlu_multilingual.py`, `test_assistant_repayments.py`, frontend `App.test.tsx`. |
| Key technical problems solved | Python's `\w` splits Telugu/Devanagari words at vowel signs, so `tokens.py` keeps combining marks inside words. Hindi postpositions (को / ने) and Telugu suffixes (కి, గారు) mark customers. Hindi fractional number words (डेढ़, ढाई, साढ़े, सवा, पौने) are computed in quarter-rupees, never floats. A number word counts as money only with a scale or currency word ("दो" can mean "give"). |
| Migration | None needed. |
| Bugs | Test failures during development are in the session log (for example the Hindi ambiguous-amount and payment-ambiguity tests) but are not reconstructed here. |
| Pushed | Yes, on 30 Nov at 15:38 IST, in the first push (see 4.4). |
| Lesson (retrospective analysis) | Multilingual NLU is mostly careful tokenization and word lists, not machine learning. |

### 3.8 2C: Customer identity and read-only questions (`cdf8b31`)

| Question | Answer |
|---|---|
| Requirement | (Recorded (session), prompt #19.) Identification by name, surname and mobile with explicit selection; namesake blocking; backend validation of taps; alias workflow ("we call him Ravi anna"); conversational registration; read-only questions (balance, history, today's summary) in three languages; frontend cards. |
| Created | `nlu/requests.py`, `AssistantResultCard.tsx`, `ProposalCard.tsx`, tests `test_assistant_aliases.py`, `test_assistant_queries.py`, `test_assistant_registration.py`, `test_assistant_requests_nlu.py`, `ChatScreen2C.test.tsx`. |
| Decisions | No migration: proposals (alias, registration) live in the versioned conversation state; `pending_actions` stays limited to sales and repayments. Questions never write; tests compare full table snapshots before and after. |
| Process note | The 2C brief was first sent to a separate session (`544d5c0d…`), which was interrupted after 19 seconds of read-only inspection; all 2C work happened in the main session, which was compacted right after it received the brief. The developers asked for a final Git review and staging of exactly "the 28 reviewed Milestone 2C files" (matches the 28 files in `cdf8b31`). |
| Bugs | Test failures during 2C are in the session log (for example a Telugu suffix not stripped inside a question) but are not reconstructed here; two 2C-era behaviours were fixed later (Bugs 11 and 12). |
| Pushed | Yes, on 30 Nov at 15:38 IST, in the first push (see 4.4). |

### 3.9 2U: UPI as a payment method (`58591c9`)

| Question | Answer |
|---|---|
| Requirement | Record UPI as its own payment method across the ledger, reports, forms and assistant, without ever claiming it is verified (Recorded (session), prompt #23). |
| Created / changed | Migration `0005_upi_payments.py` (rebuilds `transactions` to add `upi_paise` and `repayment_method`, and new CHECKs); `lib/breakdown.ts`; tests `test_migration_0005.py`, `test_upi_ledger.py`, `test_assistant_upi.py`, `Upi.test.tsx`. |
| Decisions | Legacy repayments are backfilled as `'cash'` (that is what they meant). Downgrade is refused while UPI data exists. The assistant asks "Was ₹X paid in cash or by UPI?" whenever the method was not said. |
| Independent review | "PASS WITH CONCERNS" with two defects: the foreign-key check ran after the migration was committed (Bug 2), and a hidden udhaar value in the walk-in sale form (Bug 3). Both fixed before commit. |
| Verification | Recorded (session): backend 767 and frontend 102 tests passed before the commit; `test_upgrade_with_an_orphaned_reference_rolls_back_completely` and `test_downgrade_with_an_orphaned_reference_rolls_back_completely` exist (Verified (code)). |
| Pushed | Yes, on 30 Nov at 15:38 IST, in the first push (see 4.4). |
| Lesson (retrospective analysis) | SQLite cannot alter CHECK constraints, so schema changes to money tables need a careful table rebuild and a self-contained integrity check. |

### 3.10 2D: Sarvam LLM extraction (`6e4099c`)

| Question | Answer |
|---|---|
| Requirement | Use Sarvam's LLM only where the rules cannot read a sale or payment, and only after strict checks (Recorded (session), prompts #27–#40). |
| Created | `providers/sarvam.py`, `assistant/nlu/llm.py`, `scripts/evaluate_llm.py`, `tests/fixtures/llm_eval.json` (60 utterances), `test_assistant_llm.py`, `test_sarvam_provider.py`. |
| Decisions | The LLM may only give `total` or `paid` roles to amounts with no cue word; it never decides cash/UPI or udhaar; every amount must be grounded in the message; disagreements reject the whole answer; any failure falls back to the rules. |
| Reviews | Three review rounds. Findings fixed: unexpected transport errors caused HTTP 500 (Bug 4); the timeout did not really bound the wait (Bug 5); a cancelled queued call leaked a semaphore slot (Bug 6); the LLM could classify udhaar (Bug 7); remainder answers ignored a stated amount (Bug 8); stale comments and an outdated 56/60 figure (Bug 9). A README privacy disclosure was added. |
| Evaluation (Recorded (docs)) | Application (rules + checked LLM): 55/60 exactly understood, 0 wrong fields; rules alone 50/60 with 2 wrong fields; model alone: intent 93%, roles 83%; 4 invented amounts, all rejected by grounding. |
| Known follow-up | The 2U "cash or UPI?" answer has the same amount-mismatch problem as Bug 8. It was deliberately left for later and **is still open** (Bug 13, reproduced in this audit). |
| Pushed | Yes, on 30 Nov at 15:38 IST, in the first push (see 4.4). |

### 3.11 2E-1: Saaras speech-to-text (`d9d5104`)

| Question | Answer |
|---|---|
| Requirement | A backend endpoint that turns a recording into text for review; never stores audio, never calls the assistant, never writes. |
| Created | `modules/voice/` (`audio.py`, `limits.py`, `router.py`, `schemas.py`, `service.py`), `providers/pool.py` (extracted from the 2D LLM code), `providers/sarvam_speech.py`, `test_voice_api.py`, `test_sarvam_speech_provider.py`. |
| Decisions | Raw audio body (no multipart form); media-type allowlist, 2 MiB maximum, 1 KiB minimum, container signature check; a separate thread pool per provider kind; an in-memory per-shop rate limit (a credit guard, not security). The browser's Web Speech API was rejected because in Chrome it sends audio to Google. |
| Review | Independent review found an ERROR traceback when a client disconnected mid-upload (Bug 10). Fixed before commit. |
| Pushed | Yes, on 30 Nov at 15:38 IST, in the first push (see 4.4). |

### 3.12 2E-2 to 2E-5: TTS, microphone, spoken replies, evaluation (`043f857`)

These four milestones were implemented in sequence but **committed together** in `043f857` (Recorded (session), prompt #57: "The 2E-2 through 2E-5 changes are uncommitted").

| Milestone | Requirement | Main files |
|---|---|---|
| **2E-2** Backend TTS | MP3 for one stored assistant turn of the requesting shop; spoken text built on the backend, never sent from the browser. | `providers/sarvam_tts.py`, `voice/speech_text.py`, `POST /api/voice/speech`, `test_sarvam_tts_provider.py`, `test_speech_text.py`, `test_voice_speech_api.py` |
| **2E-3** Microphone and transcript review | Record in the browser, upload, put the transcript in the composer for review; never auto-send. | `useVoiceRecorder.ts`, `useVoiceInput.ts`, `VoiceControls.tsx`, `test/fakeMedia.ts`, `VoiceInput.test.tsx` |
| **2E-4** Spoken replies | Play / Replay / Stop; a "Spoken replies" switch, OFF by default; previews are never spoken. | `useSpokenReplies.ts`, `useVoicePlayback.ts`, `SpeechControls.tsx`, `SpokenReplies.test.tsx` |
| **2E-5** Evaluation | Gated live evaluation script, fixture, results document, demo checklist. | `scripts/evaluate_voice.py`, `tests/fixtures/voice_eval.json`, `test_voice_eval.py`, `docs/voice-evaluation.md`, `docs/voice-demo-checklist.md` |
| **TTS upgrade** | Bulbul v3 → **Bulbul v4 Flash**, using verified persona IDs; a persona must match its language. | `sarvam_tts.py`, `config.py` |

- **Pricing correction.** The upgrade prompt quoted "₹1 per 1,000 characters". The repository's provider document records ₹2.00 per 1,000 characters (pay-as-you-go, excluding GST) for Bulbul v4 Flash, "re-checked 2026-11-30" against Sarvam's pricing page. The ₹1 figure also appeared in an early report and was corrected in `9054c18` (Bug 14).
- **Push.** The first GitHub push happened during the "Final Round 2 Review, README, GitHub Backup & Push" task (prompt #59). The session log shows the GitHub repository was still empty at 09:36 IST on 30 Nov; `git remote add origin` and `git push -u origin main` ran at 15:38:32 IST and sent all nine commits from `832d338` to `043f857` at once (Recorded (session)). The next prompt (#63) states "Our Round 2 project has already been pushed successfully … Latest known commit: `043f857`".

### 3.13 After 2E: manual testing, live activation and fixes (`55eb24a`)

1. **Manual testing (Recorded (session), prompt #64).** With providers on mock, the team tested in the browser. Balance lookup, duplicate-name disambiguation and history worked. Two problems were found: the registration surname answer "Customer" was not understood (Bug 11), and natural phrasings of the daily summary failed (Bug 12).
2. **Read-only audit (prompt #66)**, then **activation of live Sarvam providers (prompt #68)**: the `.env` provider settings were switched from `mock` to `sarvam` (the `.env` file is not in Git). Before this, the developers reported (prompt #66) that they had rebuilt the backend (`docker compose up -d --build backend`) and verified the surname fix in the running app. Live spot checks run by Claude followed, and the developers later reported a browser demonstration with synthetic data (see Chapter 10.9).
3. **Release (prompt #70)**: README rewritten for judges, live evidence recorded in `docs/voice-evaluation.md`, `docs/providers.md` and `docs/architecture.md`, regression tests added; commit `55eb24a` (backend 1,170 and frontend 181 tests reported).

### 3.14 Project report (`9054c18`)

A report PDF was regenerated from `docs/project-report/source/report.html` with headless Chrome, using the Windows "Nirmala UI" font so that ₹, Devanagari and Telugu render. The prompt listed defects in the earlier report (Bug 14). It was first committed as `fa4fcee` ("Add DukaanSaathi project report PDF and its source", 22:34 IST); at the developers' request the message was amended before any push, producing `9054c18` (author date 22:34:19, committer date 22:39:59 IST), which was pushed at 22:40:11 IST.

### 3.15 Work after the last commit

| Item | State on 8 Dec 2026 |
|---|---|
| `AGENTS.md` | Untracked. A copy of `CLAUDE.md` adapted for another coding agent ("notes for Codex"). |
| `docs/project-report/DukaanSaathi_Project_Documentation_and_Demo_Runbook.pdf` | Untracked. The earlier report whose defects are listed in Bug 14; it was protected from changes in prompt #64. It first appears in the session log on 30 Nov (prompt #63); how it was produced is not in any Claude Code record. |
| `.env` | Ignored by Git. Contains the provider settings and the key (values not read for this audit; only variable names were listed). |


## 4. Git and GitHub history audit

### 4.1 Commands run (read-only)

```text
git status --short --branch
git remote -v
git branch -avv
git tag --list
git log --all --graph --decorate --oneline
git log --all --date=iso --format=...
git log --reverse --shortstat
git show --stat <each commit>
git show 55eb24a -- <assistant files>
git ls-remote origin
```

Nothing was pushed, pulled, fetched into refs, reset, rebased or amended.

### 4.2 Repository state

| Item | Value |
|---|---|
| Current branch | `main` |
| Upstream | `origin/main`, in sync (`## main...origin/main`, no ahead/behind) |
| Remote | `origin` → `https://github.com/Akshu2811/DukaanSaathi.git` (fetch and push) |
| Branches | `main` only (local), `remotes/origin/main` |
| Tags | none |
| Commits | 11, linear history, no merges |
| Remote HEAD (live check, `git ls-remote`) | `9054c183ce9af5e8861f117f5562e60ca2e39d00` = local HEAD |
| Author of every commit | Akshitha Ganji; every commit carries a `Co-Authored-By: Claude Opus 5.5` trailer |
| Untracked | `AGENTS.md`, `docs/project-report/DukaanSaathi_Project_Documentation_and_Demo_Runbook.pdf` |

### 4.3 Commit-by-commit record

| Hash | Date (IST) | Message | Added / modified / deleted | Functionality | On `origin/main` |
|---|---|---|---|---|---|
| `832d338` | 2026-11-28 20:06 | Phase 0: project foundation for DukaanSaathi | 57 added | App factory, health, capabilities, mocks, Alembic baseline, React shell, Docker | Yes |
| `e134e79` | 2026-11-28 23:49 | feat: complete phase 1 customer identity and ledger foundation | 67 added, 19 modified | Migrations 0002–0003, customers, aliases, ledger, reports, shops, forms | Yes |
| `5aa7587` | 2026-11-29 05:38 | feat: add text-based conversational sales assistant | 28 added, 12 modified, 1 deleted (`AssistantPanel.tsx`) | Migration 0004, assistant module, NLU, pending actions, chat UI | Yes |
| `e3c6868` | 2026-11-29 06:09 | feat: add multilingual sales and repayment conversations | 8 added, 25 modified | Lexicons, language detection, hi/te templates, repayments | Yes |
| `cdf8b31` | 2026-11-29 17:36 | feat: complete multilingual customer identity and conversational queries | 8 added, 20 modified | Questions, aliases, registration in chat | Yes |
| `58591c9` | 2026-11-29 19:28 | feat: add UPI payment support across ledger and assistant | 6 added, 43 modified | Migration 0005, UPI everywhere | Yes |
| `6e4099c` | 2026-11-29 21:43 | feat: integrate Sarvam LLM for multilingual assistant | 7 added, 24 modified | SarvamLLM, checked extraction, evaluation | Yes |
| `d9d5104` | 2026-11-30 04:19 | feat: add Sarvam Saaras speech-to-text | 10 added, 12 modified | Voice transcription endpoint, provider pool | Yes |
| `043f857` | 2026-11-30 15:38 | feat: complete multilingual voice assistant and documentation | 20 added, 20 modified | TTS, microphone, spoken replies, evaluation, README | Yes |
| `55eb24a` | 2026-11-30 22:00 | Finalize DukaanSaathi multilingual voice prototype and documentation | 11 modified | Surname and summary fixes, docs, live evidence | Yes |
| `9054c18` | 2026-11-30 22:34 (amended 22:39) | Add corrected multilingual DukaanSaathi project report | 3 added, 1 modified | Report PDF, HTML source, build script | Yes |

(Counts from `git show --name-status`: A = added, M = modified, D = deleted.)

### 4.4 About the commits named in the brief

| Hash in the brief | Exists? | What it is |
|---|---|---|
| `e3c6868` | Yes | 2B multilingual sales and repayments |
| `cdf8b31` | Yes | 2C customer identity and questions |
| `d9d5104` | Yes | 2E-1 speech-to-text |
| `043f857` | Yes | 2E-2 to 2E-5 |
| `55eb24a` | Yes | post-test fixes and docs |
| (not in the brief) | `832d338`, `e134e79`, `5aa7587`, `58591c9`, `6e4099c`, `9054c18` | P0, P1, 2A, 2U, 2D, report |

**When each commit reached GitHub (Recorded (session)).** Every commit is on GitHub now (verified live). The main session log records every push:

| Time (IST, 30 Nov) | Event |
|---|---|
| 09:36:21 | `git ls-remote` on the new GitHub repository returns no refs: nothing had been pushed yet |
| 15:38:32 | `git remote add origin` and `git push -u origin main`: the first push, containing all nine commits `832d338` … `043f857` |
| 22:00:05 | `043f857..55eb24a main -> main` |
| 22:40:11 | `55eb24a..9054c18 main -> main` |

So before 30 November no milestone existed on GitHub; all work was local. Pull requests and releases: none are referenced anywhere in the repository or sessions; the GitHub CLI was not used in this audit, so their absence on GitHub itself is not verified.

### 4.5 Observations

- **Good:** one commit per milestone, descriptive messages for P0 and the final fix commit, a linear history, no secrets committed (`.env` ignored; `.env.example` holds only the placeholder `paste_your_sarvam_api_key_here`).
- **Operational notes (Recorded (session)):** two `git commit` attempts failed because a PowerShell here-string was read as a pathspec (P0 and 2D) and were retried at once with a message file; `9054c18` was amended from `fa4fcee` before it was pushed, so no published history was rewritten.
- **Could be better:** four milestones (2E-2…2E-5) share one commit, so they cannot be reverted separately; most commit messages have no body explaining *why*; there are no tags marking milestones (for example `round-2-final`).

## 5. System architecture

### 5.1 The big picture in everyday words

Think of DukaanSaathi as a shop counter with three people:

- **The front desk (frontend, in the browser)** listens, shows things and asks the shopkeeper to confirm. It never decides money.
- **The accountant (backend)** checks every number, finds the right customer, prepares a written preview, and writes in the ledger book only after the shopkeeper says "yes".
- **Outside helpers (Sarvam services)**: one writes down what was said (Saaras), one reads replies aloud (Bulbul), and one helps understand an unclear sentence (Sarvam 105B). The helpers only *suggest*; the accountant decides.

The **ledger book (SQLite database)** can only be added to. Mistakes are fixed by writing a new "reversal" line, never by erasing.

### 5.2 Responsibilities

| Part | Responsible for | Never does |
|---|---|---|
| Frontend (React) | Input (typing, microphone), showing previews/cards/results, sending explicit confirm/cancel, playing audio, language selection, display-only hints | Compute balances, decide credit, save without the backend, auto-send transcripts |
| Backend (FastAPI) | Validation, NLU (rules), customer identification, previews, pending actions, ledger writes, reports, building spoken text, calling Sarvam | Hold a DB lock while calling Sarvam; trust browser-provided speech text |
| AI model (Sarvam 105B) | Propose intent, customer name and amount roles as JSON for sentences the rules cannot fully read | Touch the database, decide cash/UPI/udhaar, produce reply text |
| External speech services (Saaras, Bulbul) | Speech → text; text → MP3 | Store anything in DukaanSaathi; trigger any action |
| Database (SQLite) | Store shops, customers, aliases, transactions, conversations, turns, pending actions; enforce CHECK/UNIQUE/trigger rules | Allow UPDATE or DELETE on `transactions` |

### 5.3 Diagram A: High-level system architecture

```mermaid
flowchart TB
    B["BROWSER: React 19 + TypeScript<br/>Screens: Chat, Dashboard, Sale, Payment, Customers, History<br/>Microphone (MediaRecorder) and MP3 playback"]
    R["FastAPI routers under /api"]
    A["Assistant<br/>rules NLU, dialogue, pending actions"]
    V["Voice<br/>upload checks, spoken text"]
    S["Customers, Ledger (only money writer), Reports"]
    P["Provider registry + bounded thread pools<br/>(one pool of 4 per provider kind)"]
    DB[("SQLite, WAL mode, Docker volume")]
    X["SARVAM AI (external, HTTPS)<br/>Saaras v4 speech-to-text | sarvam-105b LLM | Bulbul v4 Flash text-to-speech"]
    B -- "JSON requests, raw audio upload" --> R
    R -- "JSON replies, MP3 audio" --> B
    R --> A
    R --> V
    A --> S
    S --> DB
    A --> DB
    A -. "only unclear sale/payment text" .-> P
    V --> P
    P -. "api-subscription-key header" .-> X
```

**Explanation.** The browser talks only to `/api/*` (in development Vite proxies it to `localhost:8000`; in Docker, `vite preview` proxies it to `backend:8000`). The backend is one FastAPI process with domain packages. All Sarvam calls go through the provider registry and a bounded thread pool per provider kind. Only the ledger service writes financial rows.

### 5.4 Diagram B: Frontend-to-backend communication

```mermaid
sequenceDiagram
    participant U as Shopkeeper
    participant F as React app
    participant C as api/client.ts
    participant B as FastAPI
    participant D as SQLite
    U->>F: types "Ramesh 500 ka saaman, 200 cash"
    F->>C: sendAssistantMessage(id, {text, language_override})
    C->>B: POST /api/assistant/conversations/{id}/messages
    B->>D: shop check (BEGIN IMMEDIATE) then rollback
    B->>B: extract(text): rules, maybe LLM (no lock held)
    B->>D: BEGIN IMMEDIATE, read state, apply turn, write pending action, conditional state write, COMMIT
    B-->>C: 200 AssistantReply {conversation, pending_action, offer, result}
    C-->>F: typed object (or ApiError with backend code)
    F-->>U: preview card with "Confirm" / "Cancel"
```

**Explanation.** `api/client.ts` wraps `fetch`. Every non-2xx answer becomes an `ApiError` carrying the backend's stable `code` (for example `CASH_EXCEEDS_TOTAL`), which the UI maps to a localized message (`i18n/useI18n.ts`). A network failure becomes `NETWORK_ERROR`. The client does **not** send `X-Shop-Id`, so the shipped UI always works on the default shop 1.

### 5.5 Diagram C: Voice interaction pipeline

```mermaid
flowchart TD
    A["Tap mic"] --> B["getUserMedia + MediaRecorder (first supported type: webm/opus, ogg, mp4...)"]
    B --> C["Stop / Cancel / auto-stop at 28 s; < 0.7 s = nothing heard"]
    C --> D["POST /api/voice/transcriptions (raw Blob, real Content-Type, ?language= if manual)"]
    D --> E{"Backend checks: type allowlist, <= 2 MiB, >= 1 KiB, container signature, rate limit"}
    E -- fail --> E1["415 / 413 / 422 / 429 with code"]
    E -- ok --> F["STT_POOL -> Saaras saaras:v4 (mode transcribe)"]
    F -- "error / timeout / busy" --> F1["503 VOICE_UNAVAILABLE + reason"]
    F --> G["{text, language, language_probability}"]
    G --> H["Composer filled + 'Check before sending' banner"]
    H --> I["Shopkeeper edits, taps Send (never automatic)"]
    I --> J["Normal chat message -> rules -> checked LLM -> identity -> preview"]
    J --> K["Explicit Confirm -> ledger row"]
    K --> L{"Spoken replies ON?"}
    L -- yes --> M["POST /api/voice/speech {turn_id}"]
    M --> N["Backend builds spoken text, TTS_POOL -> Bulbul v4 Flash -> MP3"]
    N --> O["One shared audio element plays it"]
```

### 5.6 Diagram D: Intent extraction pipeline

```mermaid
flowchart TD
    T["Message text"] --> TK["tokens.py: keep Telugu/Devanagari marks inside words"]
    TK --> NU["numbers.py: money amounts as integer paise (digits, words in 3 languages)"]
    NU --> RU["rules.py + requests.py: intent, customer name, question/alias/registration request"]
    RU --> RO["roles.py: link amounts to total / cash / upi / credit / paid by cue words"]
    RO --> NM{"needs_model? (amount without cue or no name, >= 3 tokens, not a question or yes/no)"}
    NM -- no --> OUT["Parsed result"]
    NM -- "yes and LLM available" --> LL["LLM_POOL -> sarvam-105b, strict JSON schema"]
    LL -- "failure / timeout / busy" --> OUT
    LL --> V1["Schema check, Decimal -> paise"]
    V1 --> V2["Grounding: every amount equals one found in the text"]
    V2 --> V3["Agreement with cue words"]
    V3 --> V4["Limits: only total/paid; never cash, UPI or udhaar"]
    V4 -- "any check fails" --> OUT
    V4 -- ok --> MG["merge(): fill gaps, source = model"]
    MG --> OUT
    OUT --> GR["grounding.py: one question at a time; cash+UPI+credit = total; no unexplained amount"]
```

### 5.7 Diagram E: Customer identification and resolution

```mermaid
flowchart TD
    S["Name from message"] --> F1{"Exact normalized first name (canonical or verified alias)"}
    F1 -- "0 matches" --> SG["Suggestions (transliteration / sound), never auto-selected"]
    SG --> NF["Offer: pick a suggestion, register new customer or correct spelling"]
    F1 -- "1 match" --> NS
    F1 -- "> 1" --> F2{"Ask surname; exact canonical or alias"}
    F2 -- "1" --> NS
    F2 -- "> 1" --> F3{"Ask mobile; exact last 10 digits"}
    F3 -- "1" --> NS
    F3 -- "cannot separate" --> F4["Candidate cards: explicit pick (requires_explicit_selection)"]
    F4 --> NS
    NS{"Another active customer with the same full name?"}
    NS -- no --> OK["Customer identified (immutable id)"]
    NS -- "yes, and a write" --> VC["Verify card showing code and mobile -> identity_confirmed"]
    VC --> OK
```

A 10-digit mobile number alone also identifies a customer exactly (2C). Card taps are validated on the backend against the stored offer id (conversation id + state version), the offered card type, an offered customer and an active customer of this shop (`SELECTION_NOT_OFFERED`, `SELECTION_STALE`).

### 5.8 Diagram F: Pending action and confirmation workflow

```mermaid
stateDiagram-v2
    [*] --> pending: preview created, old live action superseded
    pending --> confirmed: explicit yes or Confirm, ledger row inserted in the same transaction
    pending --> cancelled: no or Cancel
    pending --> superseded: a correction or a new preview
    pending --> expired: confirm after expires_at, TTL 600 s
    pending --> failed: ledger rejects at confirm, for example a new namesake
    confirmed --> confirmed: repeated confirm returns the original row, replayed
```

The conversation itself moves through steps: `idle → collecting → identifying → verifying → awaiting_confirmation` (`dialogue.py`).

### 5.9 Diagram G: Transaction recording workflow (atomic confirmation)

```mermaid
sequenceDiagram
    participant F as Frontend
    participant S as assistant/service.py
    participant P as pending.py
    participant L as ledger/service.py
    participant D as SQLite
    F->>S: POST /assistant/actions/{id}/confirm
    S->>D: BEGIN IMMEDIATE (write lock)
    S->>P: confirm(action)
    P->>D: read action (if already confirmed, replay the original)
    P->>L: record_sale/record_repayment(idempotency_key=action.key, commit=False)
    L->>L: re-validate everything (balance, namesake, split)
    L->>D: INSERT transactions row, flush
    P->>D: UPDATE pending_actions SET status='confirmed', transaction_id=X WHERE status='pending' AND expires_at > now
    alt 0 rows updated
        P-->>S: RetryTurn, so ROLLBACK and retry (max 3)
    end
    S->>D: UPDATE conversations ... WHERE state_version = read_version
    S->>D: INSERT conversation_turns, then COMMIT (all or nothing)
    S-->>F: AssistantReply {transaction, customer_balance_paise, replayed}
```

If the ledger rejects at re-validation, everything rolls back and a new transaction marks the action `failed` with the error code (`ConfirmValidationFailed`).

### 5.10 Diagram H: Database relationships

```mermaid
erDiagram
    shops ||--o{ customers : has
    shops ||--o{ customer_aliases : scopes
    shops ||--o{ transactions : has
    shops ||--o{ conversations : has
    shops ||--o{ pending_actions : scopes
    customers ||--o{ customer_aliases : "known as"
    customers |o--o{ transactions : "owes via (null = walk-in)"
    transactions |o--o| transactions : "reverses_id (at most once)"
    conversations ||--o{ conversation_turns : contains
    conversations ||--o{ pending_actions : holds
    transactions |o--o| pending_actions : "confirmed as"
```

### 5.11 Diagram I: Error handling and fallback flows

```mermaid
flowchart TD
    E0["Request"] --> E1{"Pydantic validation"}
    E1 -- invalid --> R422["422 {detail} -> frontend VALIDATION_ERROR"]
    E1 --> E2{"Business rule (DomainError)"}
    E2 -- violated --> RD["4xx {error: {code, message, details}}"]
    E2 --> E3{"Provider needed?"}
    E3 -- "LLM fails / slow / busy" --> RF["Use rule-based result; message kept; nothing saved"]
    E3 -- "STT/TTS fails" --> R503["503 VOICE_UNAVAILABLE + reason; typing keeps working"]
    E3 -- "no key at startup" --> RM["Registry falls back to mock; /api/capabilities says why"]
    E2 --> E4{"Concurrent conversation write?"}
    E4 -- "state_version changed" --> R409["409 CONVERSATION_CHANGED (after 3 attempts)"]
    E0 --> E5{"DB down / migrations pending"}
    E5 --> RH["/api/health 503"]
```

### 5.12 Diagram J: Deployment architecture (Docker Compose)

```mermaid
flowchart TB
    subgraph Host["Developer laptop"]
        BR["Browser http://localhost:5173"]
        subgraph Compose["docker compose project: dukaansaathi"]
            FE["frontend: node:24-alpine, npm ci, npm run build, vite preview :5173, proxies /api"]
            BE["backend: python:3.13-slim, alembic upgrade head, uvicorn :8000, healthcheck /api/health"]
            VOL[("named volume backend-data -> /app/data/dukaansaathi.db")]
        end
        ENV[".env (ignored by Git)"]
    end
    BR --> FE
    FE -- "http://backend:8000" --> BE
    BE --> VOL
    ENV -. env_file, optional .-> BE
    BE -. "HTTPS, api-subscription-key header" .-> SV["api.sarvam.ai"]
```

The frontend container waits for the backend's healthcheck (`depends_on: condition: service_healthy`). Ports 8000 and 5173 are published on the host. There is no reverse proxy, no HTTPS and no authentication: this is a local demo deployment.

### 5.13 From voice to database record: the full story

1. The shopkeeper taps the microphone. The browser asks for permission and records with `MediaRecorder` (WebM/Opus in Chrome).
2. On Stop, the recording (a Blob in memory) is uploaded as the raw request body to `POST /api/voice/transcriptions`.
3. The backend checks the shop, **rolls back** that transaction, checks type, size and signature, applies the per-shop rate limit, and sends the audio to Saaras on the STT thread pool. The audio is never written to disk.
4. Saaras returns text and a detected language. The backend maps `te-IN/hi-IN/en-IN` to `te/hi/en` and returns it.
5. The frontend puts the text in the message box with a "Check before sending" banner. Nothing else happens.
6. The shopkeeper corrects it if needed and taps **Send**. From here on it is exactly a typed message.
7. The backend rolls back the shop check, runs the rules (and, if needed, the checked LLM) with **no lock held**, then opens one locked transaction.
8. The dialogue identifies the customer exactly, checks for namesakes, plans the sale with `ledger.plan_sale` (saves nothing), and stores a **pending action** with the exact payload, a preview and the evidence for every amount.
9. The reply shows the preview; previews are never spoken.
10. The shopkeeper taps **Confirm** (or types "yes"). In one transaction the ledger re-validates and inserts the row, the pending action becomes `confirmed` with that row's id, the conversation state advances, and everything commits together.
11. The "Saved" reply may be spoken: the frontend sends only the `turn_id`; the backend rebuilds the spoken text from the stored reply and calls Bulbul; MP3 comes back and plays.

## 6. Frontend technical documentation

### 6.1 Why React, TypeScript, Vite and Tailwind

**In everyday words.** React lets the screen be built from small reusable pieces ("components"). TypeScript checks, before the app runs, that the data passed between pieces has the right shape. Vite is the fast development server and bundler. Tailwind is a set of ready-made style classes.

**Recorded reasons.** The P0 commit and architecture document state the stack but not a comparison of alternatives. *Retrospective analysis:* React and TypeScript give a well-tested ecosystem (Testing Library, Vitest), type-safe mirrors of the backend's response models (`api/types.ts`), and nothing exotic for a two-person team to learn.

### 6.2 Directory structure (`frontend/src`)

| Path | Role |
|---|---|
| `main.tsx` | Entry point: mounts `<App/>` into `#root` |
| `App.tsx` | Shell: header, language selector, router switch, bottom navigation, i18n context |
| `router.ts` | 35-line hash router (`#/sale`, `#/customers/12`); works with `vite preview` without server rewrites |
| `api/client.ts` | Every HTTP call; `ApiError` with the backend's code |
| `api/types.ts` | TypeScript mirrors of backend schemas |
| `components/` | `BottomNav`, `LanguageSelector`, `SystemStatusPanel`, `ui.tsx` (shared small UI parts) |
| `features/assistant/` | `ChatScreen`, `ChoiceCards`, `PendingActionCard`, `ProposalCard`, `AssistantResultCard` |
| `features/customers/` | `CustomersScreen`, `CustomerFinder`, `CustomerDetails`, `CustomerLedgerScreen`, `RegisterCustomerScreen`, `VerifyCustomerCard` |
| `features/ledger/` | `RecordSaleScreen`, `RecordRepaymentScreen`, `HistoryScreen`, `TransactionRow` |
| `features/dashboard/` | `DashboardScreen` (today's summary, top outstanding) |
| `features/voice/` | `useVoiceRecorder`, `useVoiceInput`, `VoiceControls`, `useSpokenReplies`, `useVoicePlayback`, `SpeechControls` |
| `hooks/` | `useApi` (load with abort and reload), `useLanguagePreference`, `usePreselectedCustomer`, `useSystemStatus` |
| `i18n/` | `strings.ts` (958 lines of en/hi/te UI text), `useI18n.ts` (error-code → message) |
| `lib/` | `money.ts` (rupees ↔ paise without floats), `breakdown.ts` (display-only sale hint), `format.ts` (dates, idempotency keys), `script.ts` |
| `test/` | `helpers.tsx` (`mockApi` that records every request), `fakeMedia.ts` (fake microphone), `setup.ts` |

### 6.3 Screens and routes

| Route | Screen | Backend APIs |
|---|---|---|
| `#/` (home) | `ChatScreen` + `DashboardScreen` + `SystemStatusPanel` | assistant endpoints, voice endpoints, `/reports/daily`, `/reports/outstanding`, `/health`, `/capabilities` |
| `#/sale?customer=ID` | `RecordSaleScreen` | `/customers/identify`, `/ledger/sales/preview`, `/ledger/sales` |
| `#/repayment?customer=ID` | `RecordRepaymentScreen` | `/customers/{id}`, `/ledger/repayments/preview`, `/ledger/repayments` |
| `#/customers` | `CustomersScreen` | `GET /customers?q=` |
| `#/customers/new` | `RegisterCustomerScreen` | `/customers/transliterate`, `POST /customers` |
| `#/customers/{id}` | `CustomerLedgerScreen` (+ `CustomerDetails`) | `/customers/{id}`, `/customers/{id}/ledger`, `PATCH /customers/{id}`, alias endpoints, reversal endpoints |
| `#/history` | `HistoryScreen` | `GET /ledger/transactions?kind=&before_id=&limit=` (paged) |

### 6.4 Important components

| Component | What it does | Receives | Produces | APIs | Used by |
|---|---|---|---|---|---|
| `ChatScreen` | The assistant conversation: thread, composer, cards, voice controls | `languageOverride`, `onLanguage`, `voiceInput`, `voiceOutput`, `onSaved` | Messages, selections, confirm/cancel | `createConversation`, `getConversation`, `sendAssistantMessage`, `confirmAssistantAction`, `cancelAssistantAction` | `App` (home) |
| `PendingActionCard` | Shows the sale/payment **exactly as it will be saved**, with where each amount came from (`evidence`) | `pending_action` | Confirm / Cancel clicks | via `ChatScreen` | `ChatScreen` |
| `ChoiceCards` | Customer candidate / suggestion / namesake cards | backend `offer` | a selection with `offer_id` | via `ChatScreen` | `ChatScreen` |
| `ProposalCard` | Alias or new-customer proposal; Yes/No | backend `proposal` | `remember_alias` / `confirm_registration` / `decline` | via `ChatScreen` | `ChatScreen` |
| `AssistantResultCard` | Balance, history, summary answers | backend `result` | display only | none | `ChatScreen` |
| `RecordSaleScreen` | Form → server preview → confirm, with cash/UPI/udhaar and Walk-in | optional customer id | sale | sale preview/commit | route |
| `CustomerFinder` | Progressive identification UI (first name → surname → mobile → pick) | | selected customer | `/customers/identify`, alias add | sale/repayment screens |
| `VerifyCustomerCard` | Shown on `CUSTOMER_VERIFICATION_REQUIRED`; shopkeeper checks code + mobile | candidates | `identity_confirmed: true` | | sale/repayment screens |
| `TransactionRow` | One ledger line; reversal with mandatory reason (preview → confirm) | transaction | reversal | reversal preview/commit | history, customer ledger |
| `DashboardScreen` | Today's figures and top-5 outstanding | | | `/reports/daily`, `/reports/outstanding?limit=5` | home |
| `SystemStatusPanel` | Backend, database and provider status | `useSystemStatus` | retry | `/health`, `/capabilities` | home |

### 6.5 State management

- **Plain React state and hooks**; no global store. `I18nContext` is the only context.
- **Persisted in `localStorage`** (per browser, not per shop, not synced): `dukaansaathi.conversation` (current conversation id), `dukaansaathi.language` (Auto/te/hi/en), `dukaansaathi.spokenReplies` (`on`/`off`; absent or invalid = OFF).
- `useApi(load, key)` loads data with an `AbortController`, reloads when `key` changes, and exposes `{data, error, loading, reload}`.
- The home screen re-mounts `DashboardScreen` after the chat saves something (a `key` counter) so today's figures refresh.

### 6.6 API client

`request()` in `api/client.ts` prefixes `/api`, sets JSON headers, and turns failures into `ApiError(status, code, message, details)`. 422 validation errors without a domain code become `VALIDATION_ERROR`; fetch failures become `NETWORK_ERROR`. Audio uploads (`transcribeAudio`) and speech (`synthesizeSpeech`) use their own `fetch` calls because the bodies are binary.

### 6.7 Voice recording and upload

- `useVoiceRecorder`: chooses the first `MediaRecorder.isTypeSupported()` type from `audio/webm;codecs=opus`, `audio/webm`, `audio/ogg;codecs=opus`, `audio/ogg`, `audio/mp4;codecs=mp4a.40.2`, `audio/mp4`, `audio/aac`; stops by itself at **28 s** (`MAX_RECORDING_MS`; Sarvam's synchronous limit is 30 s); discards recordings under **0.7 s**; always stops microphone tracks (stop, cancel, limit, error, unmount, `pagehide`). Errors are typed: `insecure`, `unsupported`, `unsupported_format`, `denied`, `no_microphone`, `mic_unavailable`, `too_short`, `empty`, `failed`.
- `useVoiceInput`: one upload at a time; aborts on unmount; maps backend codes (413, 415, 422, 429, 503, network) to plain messages.
- The microphone button is shown only when `/api/capabilities` reports an available STT provider.

### 6.8 Language selection

`LanguageSelector` offers Auto / తెలుగు / हिन्दी / English (each in its own script). A manual choice is sent as `language_override`; Auto sends nothing and the UI follows the language the assistant detected. Assistant reply text always comes from backend templates; only screen labels come from `strings.ts`.

### 6.9 Loading, error, confirmation and validation

- Chat shows a "Working…" state while a reply is pending; voice controls show recording time, uploading, playing and error states.
- Forms are three-step: **fill → server preview → confirm**. The confirm request carries `confirmed: true` and a fresh `idempotency_key` (`lib/format.ts`, `crypto.getRandomValues`).
- `lib/money.ts` parses typed rupees ("1,250.50") into integer paise by splitting the string, never with float math, and caps at ₹1 crore like the backend.
- `lib/breakdown.ts` gives a **display-only** "₹X will be udhaar" hint and keeps Review disabled for impossible splits; the backend re-validates everything (rule recorded in `CLAUDE.md`).

### 6.10 Responsive design

A single centred column (`max-w-3xl`), a fixed bottom navigation, Tailwind dark-mode classes. Mobile layout on a real phone is listed as **Not tested** in `docs/voice-evaluation.md` (device checklist). The microphone needs HTTPS outside `localhost`, which the demo deployment does not provide.

---

## 7. Backend technical documentation

### 7.1 Entry point and request lifecycle

**In everyday words.** An API is like a waiter: the frontend gives an order (request), the kitchen (backend) prepares it, and the waiter brings back the dish (response) or an apology with a reason code.

**How it is built.** `app/main.py:create_app(settings)` (run with `uvicorn app.main:create_app --factory`):

1. Loads `Settings` (environment / `.env`, every value has a safe default).
2. Creates the SQLAlchemy engine (SQLite pragmas: `foreign_keys=ON`, `journal_mode=WAL`, `busy_timeout=5000`; every transaction starts with `BEGIN IMMEDIATE`).
3. Builds the providers (`build_providers`), the STT/TTS rate limiters, and an injectable clock (`app.state.clock`).
4. Adds CORS middleware (origins from `CORS_ORIGINS`), the `DomainError` handler, and seven routers under `/api`.

A request then goes: router function → dependencies (`DbSession`, `ShopId`, `Now`) → Pydantic validation of the body → service function → `DomainError` (rendered as `{"error": {code, message, details}}`) or a response model.

### 7.2 Modules

| Module | Problem it solves | Files | Depends on |
|---|---|---|---|
| `core/` | Settings, DB engine/session, errors, money type, clock, languages | `config.py`, `db.py`, `errors.py`, `money.py`, `clock.py`, `languages.py` | none |
| `api/system.py` | Health (DB reachable, migrations current) and capabilities (languages, provider status) | | `core`, `providers` |
| `shops/` | Shop table and the `ShopId` dependency (`X-Shop-Id`, default 1) | `models.py`, `deps.py`, `router.py` | `core` |
| `customers/` | Registration, update, aliases, normalization, transliteration proposals, progressive identification | `models.py`, `normalize.py`, `transliterate.py`, `schemas.py`, `service.py`, `router.py` | `shops`, `ledger` (balances) |
| `ledger/` | The only writer of financial rows: sale, repayment, reversal; plan (preview) and record (commit); balances, history | `models.py`, `schemas.py`, `service.py`, `router.py` | `customers` |
| `reports/` | Daily summary in the business timezone; outstanding list | `service.py`, `router.py` | `ledger`, `customers` |
| `assistant/` | Chat: NLU, dialogue steps, pending actions, conversation state | `nlu/*`, `dialogue.py`, `pending.py`, `service.py`, `router.py`, `locales/*`, `replies.py` | `customers`, `ledger`, `reports`, `providers` |
| `voice/` | Transcription upload checks and limits; spoken-text building; TTS for one stored turn | `audio.py`, `limits.py`, `speech_text.py`, `service.py`, `router.py`, `schemas.py` | `assistant` models (read only), `providers` |
| `providers/` | Interfaces, mocks, Sarvam adapters, registry, thread pools | `base.py`, `mock.py`, `sarvam.py`, `sarvam_speech.py`, `sarvam_tts.py`, `pool.py`, `registry.py` | `core` |

### 7.3 The assistant's NLU package (`assistant/nlu/`, pure functions, no DB)

| File | Job |
|---|---|
| `tokens.py` | Tokenize keeping Indic combining marks inside words; ZWNJ as word break; danda and "and" words as clause boundaries |
| `lexicon.py` | English, Hindi and Telugu word lists (native and romanized): sale/payment verbs, role cues, question/summary words, yes/no, honorifics |
| `numbers.py` | Money amounts as integer paise: digits, ₹/Rs, Indian grouping, "2k", number words in three languages, fractional Hindi words; ignores quantities, phones, dates |
| `rules.py` | Intent, customer name, walk-in, cue phrases, UPI mentions |
| `roles.py` | Link each amount to total / cash / upi / credit / paid using cue words within 3 tokens |
| `grounding.py` | Evidence labels (explicit, structural, answer, derived, model); one question at a time; consistency checks; method and remainder answers |
| `requests.py` | 2C requests: `QueryRequest` (balance/history/summary), `AliasRequest`, `RegisterRequest`; `surname_answer` (added in `55eb24a`) |
| `language.py` | Reply language: manual override → script → romanized keywords with a margin and ≥ 3 words → keep current |
| `confirm.py` | Yes / no / cancel classification from fixed word lists |
| `llm.py` | When to ask the LLM, the JSON schema, validation, grounding, agreement, merge |

### 7.4 Configuration (environment variable names only; values never printed)

`APP_ENV`, `DATABASE_URL`, `CORS_ORIGINS`, `BUSINESS_TIMEZONE` (Asia/Kolkata), `DEFAULT_LANGUAGE`, `STT_PROVIDER`, `TTS_PROVIDER`, `LLM_PROVIDER` (`mock` default, or `sarvam`), `SARVAM_API_KEY`, `SARVAM_LLM_MODEL` (sarvam-105b), `SARVAM_TIMEOUT_SECONDS` (10), `SARVAM_STT_MODEL` (saaras:v4), `SARVAM_STT_MODE` (transcribe; never translate), `SARVAM_STT_TIMEOUT_SECONDS` (15), `VOICE_STT_REQUESTS_PER_MINUTE` (20), `SARVAM_TTS_MODEL` (bulbul:v4-flash), `SARVAM_TTS_SPEAKER_EN/HI/TE`, `SARVAM_TTS_PREPROCESSING` (true), `SARVAM_TTS_TIMEOUT_SECONDS` (10), `VOICE_TTS_REQUESTS_PER_MINUTE` (30), and `ASSISTANT_PENDING_TTL_SECONDS` (600, has a code default, not listed in `.env.example`). A blank key or the `.env.example` placeholder is treated as "no key".

### 7.5 Cross-cutting concerns

| Concern | Implementation |
|---|---|
| Dependency injection | FastAPI `Depends`: `DbSession` (session per request), `ShopId` (header + existence check), `Now` (injectable clock). Settings and providers live on `app.state`. |
| Middleware | Only `CORSMiddleware`. |
| Authentication / authorization | **None.** `X-Shop-Id` selects a shop; any client can send any id. |
| Exceptions | `DomainError` (422), `NotFoundError` (404), `ConflictError` (409), status overridable; one handler renders the stable JSON shape. Pydantic errors use FastAPI's default 422 `{"detail": [...]}`. |
| Validation | Pydantic v2 with `extra="forbid"` on inputs, `StrictInt` paise, `StrictBool` confirmations, regex-checked idempotency keys; service-level business rules; DB CHECK constraints. |
| Logging | Python `logging`; provider fallbacks logged as warnings. The key, audio and transcripts are never logged (stated in code and docs). No request logging, metrics or tracing. |
| Background processing | No job queue. Only provider calls run on bounded thread pools (`ProviderPool`, 4 workers each for LLM, STT, TTS). |

### 7.6 Design patterns: what is actually there

| Pattern | Present? | Evidence |
|---|---|---|
| Layered architecture | **Yes** | router (HTTP) → service (rules) → models (ORM) in every module |
| Separation of concerns | **Yes** | NLU is pure (no DB); only `ledger/service.py` writes money rows; voice never calls the assistant |
| Service layer | **Yes** | `customers/service.py`, `ledger/service.py`, `reports/service.py`, `assistant/service.py` |
| Repository pattern | **No** | Services use SQLAlchemy sessions and `select()` directly; there are no repository classes |
| Dependency injection | **Yes (FastAPI-style)** | `Depends` for session, shop, clock; app-factory settings; tests replace the clock and settings |
| Strategy / Adapter | **Yes** | `SpeechToTextProvider`, `TextToSpeechProvider`, `LLMProvider` ABCs; `Mock*` and `Sarvam*` adapters translate Sarvam's HTTP API to the interface; the registry chooses one per kind |
| Factory | **Yes** | `create_app`, provider factory dictionaries in `registry.py` |
| State machine for pending actions | **Yes** | Action statuses enforced by CHECK constraints and conditional UPDATEs; conversation steps in `dialogue.py` |
| Optimistic concurrency | **Yes** | `state_version` conditional writes (`write_state`) |
| Idempotency | **Yes** | `idempotency_key` UNIQUE per shop on transactions and pending actions; replay returns the original |
| Event sourcing | **Partially (in spirit)** | The ledger is append-only and balances are derived sums, but there is no event bus or replay tooling |

## 8. API documentation

### 8.1 Conventions (all endpoints)

- Base path `/api`. JSON unless stated. Interactive docs at `http://localhost:8000/docs` (FastAPI's generated OpenAPI).
- **`X-Shop-Id`** (optional integer header, > 0): selects the shop; default 1; unknown shop → 404 `SHOP_NOT_FOUND`. *Not authentication.* The shipped frontend never sends it. Endpoints marked "no shop" do not read it.
- All money is **integer paise** (`50000` = ₹500).
- Domain errors: `{"error": {"code": "...", "message": "...", "details": {...}}}`. Schema errors: FastAPI's 422 `{"detail": [...]}`.
- Writes are two-step: `…/preview` saves nothing; the commit needs `"confirmed": true` and an `idempotency_key` (8–64 chars, `[A-Za-z0-9_-]`). Same key + same request → 200 with `replayed: true`; same key + different request → 409 `IDEMPOTENCY_KEY_REUSED`.

### 8.2 Summary table (30 endpoints, all verified in the routers)

| # | Method | Path | Purpose | Writes? | Frontend caller |
|---|---|---|---|---|---|
| 1 | GET | `/api/health` | DB reachable + migrations current (503 otherwise); no shop | No | `useSystemStatus` |
| 2 | GET | `/api/capabilities` | Languages, default language, provider status; no shop | No | `useSystemStatus`, `App` |
| 3 | GET | `/api/shops` | List shops; no shop | No | **none** |
| 4 | POST | `/api/shops` | Create shop `{name}`; no shop | Yes | **none** |
| 5 | GET | `/api/customers?q=&include_inactive=` | Customers with balances | No | `CustomersScreen` |
| 6 | POST | `/api/customers` | Register customer | Yes | `RegisterCustomerScreen` |
| 7 | POST | `/api/customers/transliterate` | Latin spelling proposals | No | `RegisterCustomerScreen`, `CustomerDetails` |
| 8 | POST | `/api/customers/identify` | Progressive identification | No | `CustomerFinder` |
| 9 | GET | `/api/customers/{id}` | One customer with balance | No | `CustomerLedgerScreen`, `RecordRepaymentScreen` |
| 10 | PATCH | `/api/customers/{id}` | Update names / mobile | Yes (customers only) | `CustomerDetails` |
| 11 | POST | `/api/customers/{id}/aliases` | Add verified alias (`confirmed: true`) | Yes | `CustomerDetails`, `CustomerFinder` |
| 12 | DELETE | `/api/customers/{id}/aliases/{alias_id}` | Remove alias (204) | Yes | `CustomerDetails` |
| 13 | GET | `/api/customers/{id}/ledger` | Customer history with running balances | No | `CustomerLedgerScreen` |
| 14 | POST | `/api/ledger/sales/preview` | Validate a sale | No | `RecordSaleScreen` |
| 15 | POST | `/api/ledger/sales` | Record a sale | Yes | `RecordSaleScreen` |
| 16 | POST | `/api/ledger/repayments/preview` | Validate a repayment | No | `RecordRepaymentScreen` |
| 17 | POST | `/api/ledger/repayments` | Record a repayment | Yes | `RecordRepaymentScreen` |
| 18 | POST | `/api/ledger/transactions/{id}/reversal/preview` | Validate a reversal | No | `TransactionRow` |
| 19 | POST | `/api/ledger/transactions/{id}/reversal` | Record a reversal | Yes | `TransactionRow` |
| 20 | GET | `/api/ledger/transactions?customer_id=&kind=&before_id=&limit=` | List (newest first, 1–200, default 50) | No | `HistoryScreen` (not `customer_id`) |
| 21 | GET | `/api/ledger/transactions/{id}` | One transaction | No | **none** |
| 22 | GET | `/api/reports/daily?date=YYYY-MM-DD` | Daily summary (default: today in `BUSINESS_TIMEZONE`) | No | `DashboardScreen` |
| 23 | GET | `/api/reports/outstanding?limit=` | Top customers who owe (1–100, default 10) | No | `DashboardScreen` (limit 5) |
| 24 | POST | `/api/assistant/conversations` | New conversation (201) | Yes (conversation) | `ChatScreen` |
| 25 | GET | `/api/assistant/conversations/{id}` | Turns, step, live action, offer, proposal | No | `ChatScreen` |
| 26 | POST | `/api/assistant/conversations/{id}/messages` | One turn: `text` **or** `selection` | Yes (state; alias/registration only after yes) | `ChatScreen` |
| 27 | POST | `/api/assistant/actions/{id}/confirm` | The only chat path that writes the ledger | Yes | `ChatScreen` |
| 28 | POST | `/api/assistant/actions/{id}/cancel` | Cancel a pending action | Yes (action status) | `ChatScreen` |
| 29 | POST | `/api/voice/transcriptions?language=` | Raw audio → text for review | No | `useVoiceInput` |
| 30 | POST | `/api/voice/speech` | `{turn_id}` → MP3 of a stored assistant turn | No | `useVoicePlayback` |

### 8.3 Ledger: sales

**Request** (`SaleInput`; `extra="forbid"`):

```json
{
  "customer_id": 1,
  "total_paise": 50000,
  "cash_paise": 20000,
  "upi_paise": 0,
  "credit_paise": 30000,
  "note": "rice and oil",
  "identity_confirmed": false
}
```

`customer_id` may be null for a walk-in sale (then no credit allowed). `credit_paise` is optional and, if sent, must equal `total − cash − upi`. The commit body adds `"confirmed": true, "idempotency_key": "k7f3a9c2d1e0"`.

**Preview response** (`SalePreviewOut`):

```json
{
  "customer": {"id": 1, "code": "C-0001", "full_name": "Ramesh Kumar", "mobile": null},
  "total_paise": 50000, "cash_paise": 20000, "upi_paise": 0, "credit_paise": 30000,
  "note": "rice and oil", "balance_before_paise": 0, "balance_after_paise": 30000
}
```

**Commit response** (`RecordResultOut`, 201, or 200 when replayed):

```json
{
  "transaction": {
    "id": 7, "kind": "sale",
    "customer": {"id": 1, "code": "C-0001", "full_name": "Ramesh Kumar", "mobile": null},
    "total_paise": 50000, "cash_paise": 20000, "upi_paise": 0, "credit_paise": 30000,
    "repayment_paise": 0, "repayment_method": null, "balance_delta_paise": 30000,
    "note": "rice and oil", "reason": null, "reverses_id": null, "reversed_by_id": null,
    "occurred_at": "2026-11-30T10:15:00Z", "created_at": "2026-11-30T10:15:00Z"
  },
  "customer_balance_paise": 30000,
  "replayed": false
}
```

**Errors:** `SALE_TOTAL_NOT_POSITIVE`, `CASH_EXCEEDS_TOTAL`, `UPI_EXCEEDS_TOTAL`, `PAID_EXCEEDS_TOTAL`, `CREDIT_MISMATCH`, `CREDIT_REQUIRES_CUSTOMER`, `CUSTOMER_NOT_FOUND`, `CUSTOMER_INACTIVE`, `CUSTOMER_VERIFICATION_REQUIRED` (namesake), `IDEMPOTENCY_KEY_REUSED` (409).

**Processing:** router → `ledger.plan_sale` (validate, compute balance before/after) → for the commit `ledger.record_sale` inside `BEGIN IMMEDIATE` (idempotency check, re-validation, INSERT, commit).

### 8.4 Ledger: repayments and reversals

Repayment request: `{"customer_id": 1, "amount_paise": 10000, "method": "upi", "note": null, "identity_confirmed": false}` (method defaults to `"cash"`). Preview: `{customer, amount_paise, method, note, balance_before_paise, balance_after_paise}`. Errors: `REPAYMENT_NOT_POSITIVE`, `NO_OUTSTANDING_BALANCE`, `REPAYMENT_EXCEEDS_BALANCE` (balance in `details`), `INVALID_PAYMENT_METHOD`, `CUSTOMER_VERIFICATION_REQUIRED`.

Reversal request: `{"reason": "entered twice"}` (+ confirmation fields). Preview: `{original: TransactionOut, balance_before_paise, balance_after_paise}`. Errors: `REVERSAL_REASON_REQUIRED`, `TRANSACTION_NOT_FOUND`, `ALREADY_REVERSED`, `CANNOT_REVERSE_REVERSAL`, `REVERSAL_WOULD_CREATE_ADVANCE`.

### 8.5 Customers

Register (`CustomerCreate`):

```json
{"first_name": "Suresh", "last_name": "Reddy", "mobile": "9876500001",
 "native_first_name": "సురేష్", "native_last_name": "రెడ్డి", "transliteration_confirmed": true}
```

Response 201: `{"customer": CustomerOut, "warnings": []}` where `CustomerOut` has `id, code, first_name, last_name, full_name, mobile, is_active, created_at, aliases[], name_needs_review`. Errors include `NAME_REQUIRED`, `NAME_TOO_LONG`, `NAME_INVALID_CHARACTERS`, `CANONICAL_NAME_NOT_LATIN` (proposal in `details`), `TRANSLITERATION_NOT_CONFIRMED`, `INVALID_MOBILE`, `MOBILE_ALREADY_REGISTERED`, `MOBILE_REQUIRED_FOR_DUPLICATE_NAME`; warning `SAME_NAME_CUSTOMER_WITHOUT_MOBILE`.

Identify (`IdentifyRequest` `{first_name, last_name?, mobile?}`) returns:

```json
{"status": "needs_surname", "customer": null, "matched_via": null,
 "candidates": [ /* CustomerOut … */ ], "requires_explicit_selection": false,
 "not_found_at": null, "suggestions": []}
```

`status` ∈ `matched | needs_surname | needs_mobile | not_found`. The backend never picks among candidates or suggestions.

Transliterate `{first_name, last_name}` → `{first_name: NameProposal, last_name: NameProposal, needs_confirmation}`, where a `NameProposal` is `{input, script, language, proposal, needs_confirmation}`.

Aliases: `POST {name_part: "first"|"last", alias, confirmed: true}` → 201 `AliasOut`; errors `ALIAS_ALREADY_EXISTS`, `ALIAS_MATCHES_CANONICAL`, `ALIAS_NOT_FOUND`.

### 8.6 Reports

`GET /api/reports/daily` returns 32 fields (`DailySummaryOut`): `date`, `timezone`; gross sales (`total_sales_paise`, `cash_sales_paise`, `upi_sales_paise`, `credit_given_paise`, `sale_count`); gross repayments (`repayments_paise`, `cash_repayments_paise`, `upi_repayments_paise`, `repayment_count`); reversals (`reversal_count` and eight `reversed_*` positive amounts); net (`net_*`, seven fields); collected (`cash_collected_paise`, `upi_collected_paise`, `total_collected_paise`); balances (`outstanding_end_of_day_paise`, `current_outstanding_paise`, `customers_with_outstanding`). Example (fictional synthetic day):

```json
{"date": "2026-11-30", "timezone": "Asia/Kolkata",
 "total_sales_paise": 35000, "cash_sales_paise": 15000, "upi_sales_paise": 0, "credit_given_paise": 20000,
 "repayments_paise": 10000, "cash_repayments_paise": 10000, "upi_repayments_paise": 0,
 "net_sales_paise": 35000, "cash_collected_paise": 25000, "upi_collected_paise": 0,
 "total_collected_paise": 25000, "current_outstanding_paise": 145000, "customers_with_outstanding": 4,
 "...": "remaining reversal / net fields"}
```

### 8.7 Assistant

Send a message (`MessageIn`, exactly one of `text` / `selection`):

```json
{"text": "Ramesh 500 ka saaman liya, 200 cash diye", "language_override": null}
```

```json
{"selection": {"offer_id": "12-5", "type": "candidate", "customer_id": 3}}
```

Selection types: `candidate`, `suggestion`, `verify_namesake`, `remember_alias` (need `customer_id`), `confirm_registration`, `decline`. Text is at most 500 characters.

Response (`AssistantReply`):

```json
{
  "conversation": {
    "id": 12, "language": "hi", "step": "awaiting_confirmation", "state_version": 5,
    "turns": [{"id": 40, "role": "assistant", "text": "…", "source": "text", "created_at": "…"}],
    "pending_action": {
      "id": 9, "kind": "sale", "status": "pending",
      "preview": {"total_paise": 50000, "cash_paise": 20000, "upi_paise": 0, "credit_paise": 30000, "...": "…"},
      "evidence": {"total": {"paise": 50000, "source": "explicit", "text": "500 ka saaman"}},
      "expires_at": "2026-11-30T10:25:00Z"
    },
    "offer": null, "proposal": null
  },
  "transaction": null, "customer_balance_paise": null, "replayed": false, "result": null
}
```

`result` carries read-only answers: `{"type": "balance" | "history" | "summary", …}` with amounts in paise. Errors: `CONVERSATION_NOT_FOUND`, `CONVERSATION_CHANGED` (409), `SELECTION_NOT_OFFERED`, `SELECTION_STALE`, `ACTION_NOT_FOUND`, `ACTION_EXPIRED`, plus 409 for an action that is cancelled / superseded / failed.

**Processing of a text message:** shop check → rollback → `extract()` (rules, maybe LLM; no lock) → language detection → up to 3 attempts of one locked transaction (read state, `Turn.on_text`, add turn rows, conditional state write, commit).

### 8.8 Voice

**Transcription.** `POST /api/voice/transcriptions?language=te` with body = raw audio and `Content-Type: audio/webm;codecs=opus`. Response `{"text": "రమేష్ బాకీ ఎంత", "language": "te", "language_probability": 0.99}`. Errors: 415 `AUDIO_FORMAT_UNSUPPORTED`, 413 `AUDIO_TOO_LARGE`, 400 `AUDIO_INCOMPLETE` (client disconnected), 422 `AUDIO_EMPTY` / `AUDIO_MALFORMED` / `AUDIO_REJECTED` / `NOTHING_HEARD`, 429 `VOICE_RATE_LIMITED` (`retry_after_seconds`), 503 `VOICE_UNAVAILABLE` (`details.reason`: `not_configured`, `timeout`, `busy`, `quota`, `auth`, `rate_limited`, `provider_error`, `malformed`, `unreachable`, `unavailable`).

**Speech.** `POST /api/voice/speech` `{"turn_id": 40}` (extra fields such as `text` are refused). Response: MP3 bytes, `Content-Type: audio/mpeg`, `Cache-Control: no-store`. Errors: 404 `TURN_NOT_FOUND` (unknown or another shop's turn, same answer), 422 `TURN_NOT_SPEAKABLE` (a user turn), 422 `NOTHING_TO_SPEAK`, 429, 503 (adds reason `rejected`).

### 8.9 System

`GET /api/health` → `{"status": "ok", "app": "DukaanSaathi", "version": "…", "database": {"ok": true, "revision": "0005_upi_payments", "head_revision": "0005_upi_payments", "migrations_current": true, "error": null}}` (HTTP 503 with `"status": "degraded"` when not healthy). `GET /api/capabilities` → `{languages[], default_language, typed_input: true, providers: [{kind, requested, active, available, reason}]}`.

### 8.10 The life of one request, in plain words

The browser sends JSON to `/api/...`. FastAPI finds the matching function, opens a database session, checks the shop, and checks the body's shape with Pydantic. The service applies the business rules and either raises a coded error or returns data. FastAPI turns the result into JSON. The session closes; if anything failed, nothing was committed.

---

## 9. Database documentation

### 9.1 Overview

SQLite file `data/dukaansaathi.db` (Docker: `/app/data/dukaansaathi.db` on the `backend-data` volume). Schema is created only by Alembic migrations `0001`–`0005` (head `0005_upi_payments`). Seven application tables plus `alembic_version`. Timestamps are stored as naive UTC and returned as aware UTC (`UTCDateTime`). Constraint names follow a naming convention so batch migrations work.

### 9.2 Entity-relationship diagram

```mermaid
erDiagram
    shops {
        int id PK
        varchar name
        datetime created_at
    }
    customers {
        int id PK
        int shop_id FK
        varchar first_name
        varchar last_name
        varchar first_name_key
        varchar last_name_key
        varchar mobile "nullable, unique per shop"
        bool is_active
        datetime created_at
    }
    customer_aliases {
        int id PK
        int shop_id FK
        int customer_id FK
        varchar name_part "first | last"
        varchar alias
        varchar normalized
        varchar script
        varchar language
        datetime verified_at
        datetime created_at
    }
    transactions {
        int id PK
        int shop_id FK
        int customer_id FK "null = walk-in"
        varchar kind "sale | repayment | reversal"
        bigint total_paise
        bigint cash_paise
        bigint upi_paise
        bigint credit_paise
        bigint repayment_paise
        varchar repayment_method "cash | upi | null"
        bigint balance_delta_paise
        varchar note
        int reverses_id FK "unique"
        varchar reason
        varchar idempotency_key
        datetime occurred_at
        datetime created_at
    }
    conversations {
        int id PK
        int shop_id FK
        varchar language
        bool language_locked
        json state
        int state_version
        datetime created_at
        datetime updated_at
    }
    conversation_turns {
        int id PK
        int conversation_id FK
        varchar role "user | assistant"
        varchar text
        varchar language
        varchar source "text | selection | button"
        json nlu
        datetime created_at
    }
    pending_actions {
        int id PK
        int shop_id FK
        int conversation_id FK
        varchar kind "sale | repayment"
        varchar status
        json payload
        json preview
        json evidence
        varchar idempotency_key
        int transaction_id FK "unique"
        varchar error_code
        datetime expires_at
        datetime created_at
        datetime resolved_at
    }
    shops ||--o{ customers : ""
    shops ||--o{ transactions : ""
    shops ||--o{ conversations : ""
    customers ||--o{ customer_aliases : ""
    customers |o--o{ transactions : ""
    transactions |o--o| transactions : "reverses"
    conversations ||--o{ conversation_turns : ""
    conversations ||--o{ pending_actions : ""
    transactions |o--o| pending_actions : ""
```

### 9.3 Tables

| Table | Purpose | Keys, constraints and indexes | Migration |
|---|---|---|---|
| `shops` | One row per shop; shop 1 created by migration | PK `id` | 0002 |
| `customers` | Customer identity; canonical Latin names + normalized match keys | PK; FK `shop_id`; UNIQUE (`shop_id`, `mobile`) (NULLs allowed many times); index (`shop_id`, `first_name_key`, `last_name_key`) | 0002 |
| `customer_aliases` | Verified alternative spellings | PK; FKs `shop_id`, `customer_id`; UNIQUE (`customer_id`, `name_part`, `normalized`); index (`shop_id`, `name_part`, `normalized`); CHECK `name_part IN ('first','last')`; CHECK `script IN ('latin','telugu','devanagari','mixed','other')` | 0003 |
| `transactions` | The append-only ledger | PK; FKs `shop_id`, `customer_id`, `reverses_id`; UNIQUE (`shop_id`, `idempotency_key`); UNIQUE `reverses_id`; indexes (`shop_id`, `customer_id`), (`shop_id`, `occurred_at`); CHECKs `kind`, `sale_amounts`, `repayment_amounts`, `reversal_reference`, `reversal_method`, `repayment_method`, `sale_split` (`cash+upi+credit = total`), `credit_customer`; triggers `trg_transactions_no_update`, `trg_transactions_no_delete` | 0002, rebuilt by 0005 |
| `conversations` | Chat state (JSON) with optimistic `state_version` | PK; FK `shop_id` | 0004 |
| `conversation_turns` | Every user and assistant message | PK; FK `conversation_id`; CHECK `role`; index (`conversation_id`, `id`) | 0004 |
| `pending_actions` | A previewed sale/repayment waiting for yes | PK; FKs; CHECK `status` (6 values); CHECK `kind`; CHECK `confirmed_has_transaction` (`confirmed ⇔ transaction_id NOT NULL`); UNIQUE (`shop_id`, `idempotency_key`); UNIQUE `transaction_id`; partial unique index `uq_pending_actions_one_live` on `conversation_id` WHERE `status='pending'` | 0004 |

`alembic_version` holds the current revision; `/api/health` compares it to the head.

### 9.4 Example records (fictional)

| table | example |
|---|---|
| customers | `id=1, shop_id=1, first_name='Ramesh', last_name='Kumar', first_name_key='ramesh', last_name_key='kumar', mobile=NULL, is_active=1` |
| customer_aliases | `customer_id=1, name_part='first', alias='रमेश', normalized='रमेश', script='devanagari', language='hi'` |
| transactions (sale) | `id=7, kind='sale', customer_id=1, total=50000, cash=20000, upi=0, credit=30000, repayment=0, method=NULL, delta=+30000` |
| transactions (repayment) | `id=8, kind='repayment', customer_id=1, repayment=10000, method='upi', delta=-10000` |
| transactions (reversal of 8) | `id=9, kind='reversal', reverses_id=8, repayment=-10000, method='upi', delta=+10000, reason='entered twice'` |
| pending_actions | `id=9, conversation_id=12, kind='sale', status='confirmed', transaction_id=7, idempotency_key='pa-…'` |

### 9.5 How a sale or payment is stored

- **Sale:** `total = cash + upi + credit`; `balance_delta = credit`. A walk-in has `customer_id NULL` and `credit = 0` (enforced by `credit_customer`).
- **Repayment:** only `repayment_paise` and `repayment_method`; `balance_delta = −repayment`.
- **Reversal:** a new row storing the negated amounts of the original and its `reverses_id`; copies the repayment method. Because amounts are negated, plain sums over any period are net of corrections.
- **Balance** = `SUM(balance_delta_paise)` for the customer; never stored, never computed in the frontend.
- **Customer link:** every row references the immutable `customers.id`; renaming a customer touches no ledger row.

### 9.6 Pending actions

Created by the dialogue (`pending.create`) after first superseding any live action in the conversation. `payload` holds the exact keyword arguments for `ledger.record_*`; `preview` what the shopkeeper saw; `evidence` where each amount came from. Confirmation is the atomic sequence in Diagram G.

### 9.7 Consistency, duplicates and integrity

| Risk | Protection |
|---|---|
| Double submit / network retry | `idempotency_key` UNIQUE per shop; replay returns the original row |
| Two confirmations at once | `BEGIN IMMEDIATE` serializes; conditional UPDATE on `status='pending'`; UNIQUE `transaction_id`; tested with 10 concurrent confirms |
| Lost conversation update | `state_version` conditional write; `CONVERSATION_CHANGED` |
| Editing history | UPDATE/DELETE triggers on `transactions` |
| Reversing twice | UNIQUE `reverses_id`; service refuses reversing a reversal |
| Negative balance via reversal | `REVERSAL_WOULD_CREATE_ADVANCE` |
| Bad split | CHECK `sale_split`, per-kind CHECKs |
| Orphaned rows | `PRAGMA foreign_keys=ON` in the app; migration 0005 runs `foreign_key_check` inside its own transaction |

## 10. AI and voice engineering

### 10.1 The whole pipeline, step by step

| Step | What happens | Where |
|---|---|---|
| 1. Start recording | Mic button (shown only if STT is available) → `getUserMedia({audio: true})` | `VoiceControls.tsx`, `useVoiceRecorder.ts` |
| 2. Capture | `MediaRecorder` in the first supported format; elapsed time; auto-stop 28 s | `useVoiceRecorder.ts` |
| 3. Transmit | Raw Blob as the request body with its real `Content-Type`; manual language as `?language=` | `api/client.ts: transcribeAudio` |
| 4. Speech-to-text | Checks, rate limit, `STT_POOL` → Saaras `saaras:v4`, mode `transcribe`, multipart to `https://api.sarvam.ai/speech-to-text` | `voice/service.py`, `providers/sarvam_speech.py` |
| 5. Detected language | `te-IN/hi-IN/en-IN` → `te/hi/en`, else null; shown in the UI only, never changes the setting | `sarvam_speech.py`, `ChatScreen.tsx` |
| 6. Text → structure | Rules first; checked LLM only for unclear sales/payments | `assistant/nlu/*` |
| 7. Validation | Grounding, agreement, limits, `cash+UPI+credit = total`, no unexplained amount | `grounding.py`, `llm.py` |
| 8. Missing information | One question at a time: total, paid, method ("cash or UPI?"), remainder, surname, mobile | `dialogue.py: _ask` |
| 9. Customer identification | Exact progressive match, cards, namesake verification | `customers/service.py`, `dialogue.py: _identify` |
| 10. Pending action | `pending.create` with payload, preview, evidence, TTL 600 s | `pending.py` |
| 11. Confirmation | Typed yes / Confirm button | `dialogue.py: _confirm` |
| 12. Commit | Atomic ledger insert + action update + state write | `pending.confirm`, `ledger.record_*` |
| 13. Response | Deterministic templates per language; all money text built by the backend | `locales/{en,hi,te}.py`, `replies.py` |
| 14. Text-to-speech | `{turn_id}` → backend rebuilds spoken text → `TTS_POOL` → Bulbul `bulbul:v4-flash`, MP3, 22050 Hz, preprocessing on | `voice/speech_text.py`, `providers/sarvam_tts.py` |
| 15. Playback | One shared `<audio>`; object URLs (max 5) revoked; stops on new answer, mic, unmount | `useVoicePlayback.ts` |

### 10.2 Saaras (speech-to-text)

- **What it is:** Sarvam's speech recognition model for Indian languages. Model `saaras:v4`; 30 s per synchronous REST call.
- **How DukaanSaathi uses it:** never with `translate` mode (that would answer in English and hide what the shopkeeper actually said). No transcript confidence is returned (only *language* probability), so **human review before send** is the safety net.
- **Limits of our checks:** the server does not decode audio, so duration and codec are not verified; the browser keeps recordings under 28 s.

### 10.3 Bulbul (text-to-speech)

- **What it is:** Sarvam's speech synthesis. Upgraded during 2E from `bulbul:v3` to `bulbul:v4-flash`.
- **Voices (defaults):** `aparna_en_companion` (en-IN), `aparna_hi_customer` (hi-IN), `kavitha_te_conversation` (te-IN). A persona must carry its language's tag or the provider refuses without calling Sarvam, so Telugu is never read with a Hindi voice.
- **Spoken text** is built on the backend from the stored reply (`speech_text.py`): evidence brackets, customer codes and `#` references removed; `₹1,25,050.50` becomes "125050 rupees and 50 paise" in the reply language; at most ~600 characters, cut between sentences. The browser can never send its own text to be spoken.
- **Never spoken:** previews and "say yes to save" prompts, and history loaded after a reload.

### 10.4 Sarvam 105B (language understanding)

- **What it is:** Sarvam's chat LLM, called at `https://api.sarvam.ai/v1/chat/completions` with `model=sarvam-105b`, temperature 0.2, `max_tokens` 400, `reasoning_effort: null`, and a **strict JSON schema** response format.
- **Schema:** `intent` (`sale|repayment|other`), `customer_name`, and `amounts[]` of `{value, role}` with role in `total, cash, upi, credit, paid, unknown`.
- **When it is called (`needs_model`):** the message has an amount and at least 3 tokens, is not a question, alias/registration request or yes/no, and either an amount has no cue word or a sale/payment has no customer name. Short answers never go to it. In the recorded evaluation it was consulted for 12 of 60 messages.
- **How its answer is trusted (or not):** schema → grounding (every amount must be one the rules found in the text) → agreement (must not contradict a cue word) → limits (only `total` or `paid`; `cash`/`upi` suggestions become `paid` so the assistant still asks; `credit` is dropped). One failed check rejects the whole answer.

### 10.5 Why external models

*Retrospective analysis (no recorded comparison of alternatives exists):* building speech recognition and synthesis for Telugu and Hindi needs large datasets, GPUs and months of work. Sarvam offers all three capabilities for Indian languages behind simple REST APIs with free starter credits. The team's own value is in the safety layer (grounding, confirmation, ledger rules), not in model training. The architecture documents one explicit rejection: the browser's **Web Speech API**, because in Chrome it sends audio to Google.

### 10.6 Replaceability

- Business logic depends only on the three ABCs in `providers/base.py`. A new provider (for example another STT vendor) needs one adapter class, one entry in the registry's factory dictionary, and its settings. Nothing in `assistant/`, `ledger/` or the frontend changes.
- The NLU does not depend on Sarvam's prompt format beyond `complete_json(system_prompt, user_message, json_schema)`.
- **Limits:** the provider-specific error reasons (`quota`, `auth`, …) are mapped inside each adapter; the evaluation scripts are Sarvam-specific; TTS persona settings are Sarvam-specific names.

### 10.7 Reliability of provider calls

- Each provider kind has its own `ProviderPool` of 4 threads and a bounded semaphore. A fifth concurrent call is refused at once (`busy`) and the app falls back (rules for the LLM; 503 for voice).
- The caller waits at most the deadline (`SARVAM_TIMEOUT_SECONDS` 10 s, STT 15 s, TTS 10 s). The **worker thread may outlive the caller** (slow DNS or slowly sent headers are not bounded); recorded test: a 0.5 s deadline returned in 0.51 s while the thread ran 8.5 s. Shutdown waits for busy workers.
- Responses are size-limited (1 MB for LLM/STT, 4 MB for TTS).
- No retries or backoff.

### 10.8 Evaluation results (Recorded (docs))

| Measurement | Result |
|---|---|
| LLM evaluation, 60 te/hi/en utterances: application (rules + checked LLM) | 55/60 fully and exactly understood, 0 wrong fields |
| Rules alone | 50/60, 2 wrong fields |
| Model alone (raw, before checks) | intent 93%, customer name 100%, amount roles 83%, all exact 78%; 4 invented amounts (all rejected by grounding) |
| LLM latency (first full run) | median 0.6 s, max 2.1 s |

### 10.9 Live voice evidence (Recorded (docs), 30 Nov 2026, synthetic data, ZDR confirmation pending)

- Sarvam 105B: structured answer for "Demo Customer 350 ka saaman, 150 cash" in 0.46 s; inside the app, "Demo Customer 350 150" led to "Was ₹150 paid in cash or by UPI?".
- Bulbul v4 Flash: valid MP3 for en/hi/te personas (and `pooja_te_conversation`).
- Saaras v4 on synthetic Bulbul speech: Hindi and Telugu word for word; English with amounts as words; language detected with p ≥ 0.999.
- End to end on a temporary DB: speech → transcript → preview → 0 rows before confirm → confirm → balance ₹200 → spoken reply → ₹100 repayment → balance ₹100.
- The checks above were run by Claude on 30 Nov (session log, 19:42–19:47 IST).
- Browser demo (Chrome, real mic and speaker), **performed and reported by the developers** from their own screenshots (prompt #70): English sale and repayment end to end; Hindi and Telugu balance lookups with spoken replies. Claude did not observe it.
- **Not yet evaluated:** the full synthetic fixture (`voice_eval.json`), native-speaker pronunciation review, noisy shop conditions, accent coverage, mobile devices.

### 10.10 Limitations

1. No word-level confidence from Saaras; review before send is mandatory by design.
2. Reviewed transcripts are stored as ordinary typed messages (`source: "text"`); the voice origin is not recorded (documented gap).
3. Transliteration proposals are rule-based and imperfect (for example "Reddi" for "Reddy"); the shopkeeper must confirm.
4. Hindi/Telugu UI strings and spoken wording need native-speaker review.
5. Privacy: with Sarvam on, unclear message text, recordings and spoken reply text leave the machine; Sarvam's workspace retention must be set (documented: indefinite by default until an owner sets it; 0 days available).

---

## 11. Bugs, errors and the debugging journey

**Sources:** session prompts (review findings and manual-test reports), commit messages, code comments, regression tests, and one reproduction run in this audit. Intermediate test failures during P0–2E (about 25 episodes) are recorded in the main session log, with the failing test names, but are not reconstructed in this document; most are expectation updates after intended changes or deliberate checks that a test can fail. "Found in" below names the record entry where each bug was first raised.

| # | Title | Type | Milestone | Status | Commit |
|---|---|---|---|---|---|
| 1 | Confirmation design violated its own CHECK constraint | Design defect | 2A (plan) | Fixed before coding | `5aa7587` |
| 2 | Migration FK check ran after commit | Bug (data safety) | 2U | Fixed | `58591c9` |
| 3 | Hidden udhaar value in Walk-in sale form | Bug (frontend) | 2U | Fixed | `58591c9` |
| 4 | Unexpected Sarvam transport errors caused HTTP 500 | Bug | 2D | Fixed | `6e4099c` |
| 5 | LLM timeout did not bound the wait | Bug | 2D | Fixed | `6e4099c` |
| 6 | Semaphore slot leaked on cancellation | Bug (concurrency) | 2D | Fixed | `6e4099c` |
| 7 | LLM could decide udhaar | Safety enhancement | 2D | Fixed | `6e4099c` |
| 8 | Remainder answer ignored the stated amount | Bug | 2D | Fixed | `6e4099c` |
| 9 | Stale comments and outdated accuracy figure | Documentation | 2D | Fixed | `6e4099c` |
| 10 | Client disconnect during upload logged an ERROR traceback | Bug | 2E-1 | Fixed | `d9d5104` |
| 11 | Surname answer "Customer" not understood | Bug | 2C behaviour, found in manual test | Fixed | `55eb24a` |
| 12 | Natural daily-summary phrasings misrouted | Bug | 2C behaviour, found in manual test | Fixed | `55eb24a` |
| 13 | Amount in "cash or UPI?" answer ignored | Bug | 2U | **Open** (reproduced 8 Dec 2026) | none |
| 14 | Project report errors (fonts, pricing, claims) | Documentation | Report | Fixed | `9054c18` |
| 15 | "dues" not recognised as a payment word | Bug (lexicon) | 2D evaluation | Fixed | `6e4099c` |
| 16 | Surname fix not yet in the running container | Deployment step | post-2E | Resolved by the developers' rebuild | n/a |
| 17 | Stale "Bulbul v3" comment and dead "planned provider" branch | Technical debt (found in this audit) | 2E | Open | none |

### BUG 1: Confirmation design violated its own CHECK constraint

- **Feature:** chat confirmation (pending actions → ledger).
- **What the user would have experienced:** confirming a sale fails with a database error, or concurrent confirmations behave unpredictably.
- **Expected:** one confirm = exactly one ledger row, atomically.
- **What the plan did:** set `pending_actions.status='confirmed'` *before* `transaction_id` was assigned, while the planned CHECK required `confirmed ⇔ transaction_id IS NOT NULL`. SQLite checks after every statement, so the intermediate state is illegal.
- **Root cause:** the order of writes was designed without considering when constraints are evaluated.
- **How it was found:** the developers reviewed the plan (session prompt #13, 29 Nov 04:48 IST).
- **Files:** `assistant/pending.py`, `alembic/versions/0004_assistant_conversations.py`.
- **Fix:** insert and flush the ledger row first, then one conditional UPDATE sets status and `transaction_id` together (`WHERE status='pending' AND expires_at > now`), all in one transaction; zero rows updated → roll back and retry.
- **Why it works:** the constraint is never violated between statements; the conditional update makes concurrent confirms race-safe; the shared idempotency key makes the ledger insert unique.
- **Tested:** `test_assistant_confirmation.py` (concurrent confirmations produce one row; replay returns the original).
- **Lesson (retrospective analysis):** review designs against the database's real rules, not just the happy path.

### BUG 2: Migration foreign-key check ran after the migration was committed

- **Feature:** migration `0005_upi_payments` (rebuilds `transactions`).
- **User experience (potential):** a database with an orphaned reference would end up migrated *and* reported broken, with no way back.
- **Expected:** an integrity problem stops the migration and leaves the database exactly as it was.
- **Root cause:** `PRAGMA foreign_key_check` ran in `alembic/env.py` after all migrations; on SQLite Alembic commits each migration separately, so the check came too late to roll back.
- **Investigation:** independent pre-commit review reproduced it (review reply to prompt #24, "PASS WITH CONCERNS"; fix approved in prompt #25).
- **Files:** `alembic/env.py`, `alembic/versions/0005_upi_payments.py`, `CLAUDE.md`, `docs/architecture.md`.
- **Fix:** 0005 runs `foreign_key_check` itself as the last step of upgrade and downgrade, inside its own transaction; `env.py`'s final check now only reports, and its comments say so.
- **Tested:** `test_upgrade_with_an_orphaned_reference_rolls_back_completely` and `test_downgrade_with_an_orphaned_reference_rolls_back_completely` (throwaway DBs: version unchanged, rows, indexes and triggers intact, no `transactions_new` left). The live Docker DB (already at 0005) was explicitly not re-migrated.
- **Lesson (retrospective analysis):** know where your transaction boundaries are, especially in migration tools.

### BUG 3: Hidden udhaar value in the Walk-in sale form

- **Feature:** `RecordSaleScreen`.
- **What happened:** type an udhaar amount, then tick Walk-in: the udhaar box disappears but its old value still affected validation and could be sent as credit.
- **Expected:** a hidden field has no effect; it applies again if Walk-in is unticked.
- **Root cause:** form state kept the value and the breakdown/payload code did not consider visibility.
- **Fix:** ignore udhaar while Walk-in is selected, in the hint (`lib/breakdown.ts`) and the payload; the backend stays authoritative. `CLAUDE.md` now states that the form's hint is display-only.
- **Tested:** `Upi.test.tsx`, "ignores udhaar typed before Walk-in, and uses it again when Walk-in is unticked".
- **Lesson (retrospective analysis):** hidden is not the same as empty; derive the payload from what the user can see.

### BUG 4: Unexpected Sarvam transport errors caused HTTP 500

- **What the user experienced:** the chat failed and the typed message was lost.
- **Root cause:** `IncompleteRead`, `BadStatusLine`, unexpected `ValueError` and truncated bodies were not in the provider's caught exceptions.
- **Found by:** independent 2D review (reply to prompt #29); fix approved in prompt #30.
- **Fix:** catch transport/decoding/parsing errors at the provider boundary → `ProviderUnavailableError`; a second boundary around `llm.improve` catches any other `Exception` and keeps the rule result. `BaseException` (cancellation, shutdown) is deliberately not caught.
- **Tested:** `test_sarvam_provider.py`, `test_assistant_llm.py` (each failure type, message kept, no transaction).
- **Lesson (retrospective analysis):** an optional helper must never be able to break the core path.

### BUG 5: The LLM timeout did not really bound the wait

- **What happened:** the guard waited for its background thread, so a stuck Sarvam call could hold the chat beyond the configured deadline.
- **Fix:** a dedicated `ThreadPoolExecutor` (4 workers), `asyncio.wait_for` on the wrapped future, and a bounded semaphore so at most 4 calls are in flight; a fifth is refused at once. Later extracted to `providers/pool.py` for STT and TTS.
- **Honest documentation:** after a further review (prompt #34) the docs were corrected to say the *caller's* wait is bounded but the worker can outlive it, and shutdown waits for busy workers.
- **Tested:** slow/stuck fake transports in `test_sarvam_provider.py`.

### BUG 6: Semaphore slot leak on cancellation

- **What happened:** the slot was released in the worker's `finally`; a task cancelled while still queued never ran, so its slot was never released. After four such cancellations, the LLM would be permanently "busy".
- **Found by:** the 2D final verification (reply to prompt #31); fix approved in prompt #34.
- **Fix:** release in the future's done-callback (runs on success, error and cancellation, exactly once); the worker-finally release removed; `BoundedSemaphore` makes an extra release raise.
- **Tested:** `test_a_call_cancelled_while_queued_returns_its_slot` (occupy all workers, queue, cancel, slot returned, no double release).
- **Lesson (retrospective analysis):** resources must be released on *every* exit path, including "never started".

### BUG 7: The LLM could decide udhaar

- **Risk:** the model could label an amount `credit`, creating customer debt from a guess.
- **Fix:** `MODEL_ROLES = ("total", "paid")`; credit roles from the model are dropped; in a sale the model helped read, the unpaid rest is *asked* ("Is it udhaar, or was it paid in cash or by UPI?").
- **Type:** safety enhancement found in review.

### BUG 8: Remainder answer ignored the stated amount

- **Example:** sale ₹500, ₹200 cash known, remainder ₹300. Reply "cash 100" produced cash ₹500; "100 udhaar" produced udhaar ₹300.
- **Found by:** the final 2D review (reply to prompt #36); fix approved in prompt #38.
- **Root cause:** the remainder answer parser read only the method/credit word, not the amount.
- **Fix:** in `dialogue.py`, any amount in the reply must equal the remainder; otherwise the question is asked again with the sale unchanged.
- **Tested:** `test_a_remainder_reply_with_a_different_amount_is_asked_again` (parametrized "cash 100", "100 udhaar", "UPI 200", "udhaar 500") and `test_remainder_answers`.

### BUG 9: Stale comments and an outdated evaluation figure

Comments in `rules.py` / `roles.py` still said the model could supply credit; docs said 56/60. Corrected to "total and paid only" and 55/60 (one message now gets the remainder question, as intended), with model-alone metrics clearly separated from application accuracy.

### BUG 10: Client disconnect during upload logged an ERROR traceback

- **What happened:** a phone losing signal mid-upload made Starlette raise `ClientDisconnect` inside `read_audio`, logged as an unhandled error.
- **Fix:** catch `ClientDisconnect` only around the body read and return 400 `AUDIO_INCOMPLETE` without logging; nothing reaches Sarvam.
- **Found by:** the final 2E-1 review (reply to prompt #44), one of six Low findings in a "ready to accept" verdict; fix approved in prompt #46. **Tested:** disconnect regression test in `test_voice_api.py` (no provider call, no DB change, no ERROR log).

### BUG 11: Registration surname "Customer" not understood

- **What the user experienced (manual test, 30 Nov):** "Add a new customer named Demo Customer." → "What is Demo's surname?" → reply "Customer" → "Sorry, I didn't understand that." Same for "The surname is Customer."
- **Expected:** the surname fills the pending registration; nothing saved until explicit yes.
- **Investigation:** the whole flow was traced through the real chat API on a temporary database: same conversation, pending registration found with `awaiting: "surname"`, reply routed to `_registration_answer` — so **not** a session or state problem.
- **Root cause:** `name_run` (in `nlu/requests.py`) uses `is_name_word`, which rejects every word of the app's own vocabulary; "customer" is a registration keyword, so no name was found.
- **Fix (`55eb24a`):** new `surname_answer()` accepts a short plain reply (1–2 words, after filler words) as the surname **only** while the surname question is open, and never if the reply has an amount, phone number, payment, question or yes/no word.
- **Tested:** `test_assistant_registration.py` (+121 lines), `ChatScreen2C.test.tsx` (+28 lines). Manually verified in the running app **by the developers**, after they rebuilt the backend (reported in prompt #66; not observed by Claude).
- **Lesson (retrospective analysis):** a vocabulary that is "reserved" for intent detection can collide with real data (names).

### BUG 12: Natural daily-summary phrasings misrouted

- **What happened:** "Show me today's daily summary." gave generic help; "Give me today's summary." was read as a customer named "Give"; a long combined question asked for a customer name. Only "How much did I sell today?" worked.
- **Root cause:** missing lexicon words: "daily" not a summary word, "give" not a question word, so they were taken as names.
- **Fix (`55eb24a`):** added `daily` to `summary_words` and `give` to `question_words` in `lexicon.py`.
- **Verified in this audit (run):** `understand()` now returns a summary `QueryRequest` for all four phrasings, including the long combined one.
- **Lesson (retrospective analysis):** rule-based NLU needs testing with *natural* phrasings, not just the documented examples.

### BUG 13 (OPEN): Amount in the "cash or UPI?" answer is ignored

- **What happens:** "Ravi bought goods worth 500, paid 200" → "Was ₹200 paid in cash or by UPI?" → reply "cash 100" → preview shows **cash ₹200**, udhaar ₹300 (evidence: `your answer: "paid 200; cash 100"`).
- **Expected:** like Bug 8, an amount that differs from ₹200 should cause the question to be asked again.
- **Root cause (verified in code):** in `dialogue.py`, the `awaiting == "method"` branch reads only `said_method(parsed)` and never compares `parsed.money` with the held amount; the remainder branch has that check.
- **Scope (suspected, not reproduced):** the same branch also handles the method answer for repayments (`dialogue.py`, `if self.is_payment`), so a repayment answered with a different amount is probably affected too.
- **History:** reported as a known follow-up in the 2D cleanup report (29 Nov) and intentionally left out of scope.
- **Reproduced:** 8 Dec 2026 by a throwaway probe test against a temporary database (not added to the repository).
- **Mitigation today:** the preview shows the mismatch in the evidence text and nothing is saved without an explicit yes.
- **Suggested fix:** apply the same rule as the remainder branch (see Chapter 17).

### BUG 14: Project-report errors

The first report PDF (the untracked `DukaanSaathi_Project_Documentation_and_Demo_Runbook.pdf`; how it was produced is not in any Claude Code record) showed ₹, Hindi and Telugu as black squares (font without those glyphs), quoted Bulbul pricing as ₹1 per 1,000 characters (the recorded price is ₹2.00), overstated shop isolation, cited a non-existent `pyproject.toml`, and had outdated Git and voice-validation status. Regenerated with "Nirmala UI" and corrected text in `9054c18`.

### BUG 15: "dues" not a payment word

Found by the 2D evaluation; added to the lexicon (Recorded (docs): "The evaluation also led to one lexicon fix").

### BUG 16: Surname fix not yet in the running container (deployment step)

After the surname fix, all tests passed, but Claude noted it had not checked the fix in the running app because the backend image copies the code at build time (Recorded (session): "the backend container needs a rebuild first"). The developers then rebuilt the backend (`docker compose up -d --build backend`) and reported the fix working (prompt #66). No record shows the running app failing after the fix; this is a deployment step rather than a bug. **Lesson (retrospective analysis):** tests run the working tree; Docker runs the image you last built.

### BUG 17: Small debt found during this audit

`providers/registry.py` still comments `SarvamTextToSpeech` as "Bulbul v3", and `PLANNED_PROVIDERS = {"sarvam"}` is now unreachable for all three kinds. Harmless, but misleading.

---

## 12. Testing and quality assurance

### 12.1 Results of this audit (Verified (run), 8 December 2026, Windows, local venv / node_modules)

| Check | Command | Result |
|---|---|---|
| Backend tests | `.\.venv\Scripts\python.exe -m pytest` | **1,170 passed**, 0 failed, 0 skipped (894.8 s) |
| Frontend tests | `npx vitest run` | **181 passed** in 15 files |
| Frontend lint | `npx oxlint` | exit 0 |
| Frontend typecheck | `npm run typecheck` (`tsc -b`) | exit 0 |
| Production build | `npm run build` (`tsc -b && vite build`) | exit 0; JS bundle 362.56 kB (102.08 kB gzip), CSS 23.69 kB |

These match the counts recorded at commit `55eb24a` (backend 1,170, frontend 181). Counts recorded in the session log from the last full run before each commit:

| Commit | Backend | Frontend |
|---|---|---|
| `832d338` P0 | 13 | none recorded (lint and build only) |
| `e134e79` P1 | 205 | 61 |
| `5aa7587` 2A | 348 | 68 |
| `e3c6868` 2B | 516 | 74 |
| `cdf8b31` 2C | 666 | 88 |
| `58591c9` 2U | 767 | 102 |
| `6e4099c` 2D | not found: 825 was recorded before the review fixes and 857 after the first ones; no full run after the last fixes is in the log | 103 |
| `d9d5104` 2E-1 | 982 | 103 |
| `043f857` 2E-2…5 | 1,119 | 180 |
| `55eb24a` | 1,170 (1,161 after the surname fix, before the summary fix) | 181 |

### 12.2 Frameworks and structure

- **Backend:** pytest; `tests/conftest.py` builds each app with `make_settings` and a temporary SQLite file (the real `.env` is ignored); `tests/api.py` request helpers; `tests/assistant_helpers.py` (`Chat` driver, `business_snapshot`); a `clock` fixture (`FakeClock`) controls time. 38 test files, 560 test functions; parametrization yields 1,170 tests.
- **Frontend:** Vitest + Testing Library + jsdom; `mockApi` records every request (so tests can assert nothing was saved before confirmation); `fakeMedia.ts` fakes the microphone and MediaRecorder.
- **No live calls:** providers are tested with canned HTTP responses; the chat with a fake LLM.

### 12.3 What is tested (by area)

| Area | Files (test functions) |
|---|---|
| Health, config, providers, migrations | `test_system_api` (4), `test_config_and_db` (7), `test_providers` (4), `test_migrations` (1), `test_migration_0005` (10) |
| Customers and identity | `test_customers` (15), `test_customer_identity` (30), `test_identification` (13), `test_normalize` (8), `test_transliterate` (5), `test_shop_isolation` (7) |
| Ledger and reports | `test_sales` (15), `test_repayments` (11), `test_ledger` (16), `test_upi_ledger` (18), `test_reports` (11), `test_concurrency` (1) |
| Assistant | `test_assistant_conversation` (21), `_confirmation` (11), `_state` (9), `_schema` (7), `_nlu` (27), `_nlu_multilingual` (17), `_multilingual` (18), `_repayments` (12), `_queries` (30), `_aliases` (22), `_registration` (33), `_requests_nlu` (14), `_upi` (16), `_llm` (32) |
| Providers and voice | `test_sarvam_provider` (18), `test_sarvam_speech_provider` (16), `test_sarvam_tts_provider` (17), `test_voice_api` (24), `test_voice_speech_api` (16), `test_speech_text` (18), `test_voice_eval` (6) |
| Frontend | `ChatScreen` (10), `ChatScreen2C` (15), `PendingActionCard` (1), `CustomerDetails` (4), `CustomerFinder` (8), `CustomerLedgerScreen` (1), `RegisterCustomerScreen` (8), `DashboardScreen` (3), `RecordRepaymentScreen` (3), `RecordSaleScreen` (8), `Upi` (13), `SpokenReplies` (22), `VoiceInput` (25), `App` (3), `money` (table-driven) |

### 12.4 Notable edge and failure cases covered

Concurrent messages and confirmations; stale and arbitrary card selections; another shop's data; namesakes; overpayment; reversal of a repaid sale; walk-in credit; migration rollback with orphaned references; LLM timeouts, malformed JSON, invented amounts, disagreements, busy pool, cancelled queued calls; audio type/size/signature errors, disconnects, rate limits; TTS for another shop's turn, a user turn, or browser-supplied text; microphone denial, insecure context, 28 s limit, unmount cleanup; autoplay blocked; previews never spoken.

### 12.5 Gaps

- No end-to-end browser tests (Playwright etc.); the browser flow was verified manually.
- No automated test for Bug 13's scenario (the open bug).
- No load or soak tests; SQLite concurrency is tested only at small scale.
- Live provider quality is measured by manual scripts, not CI.
- No CI pipeline in the repository (no `.github/workflows`); tests run only when someone runs them.
- The backend suite's run time depends on the machine's state: two runs on 8 December took 895 s and 110 s.

### 12.6 Production build

The build writes to `frontend/dist/`, which Git ignores; no tracked file changed (`git status` before and after shows only the two pre-existing untracked files).

## 13. Security and reliability

### 13.1 What is in place

| Area | Implementation |
|---|---|
| API key management | `SARVAM_API_KEY` only in the Git-ignored `.env` (or the environment); `.env.example` has a placeholder that the app treats as "no key"; sent only in the `api-subscription-key` header; never logged, returned or included in errors (stated in code docstrings and tested by provider tests). This audit listed only variable *names*. |
| Environment variables | Every setting has a safe default; unknown/keyless providers fall back to mock with a reason in `/api/capabilities`. |
| Input validation | Pydantic `extra="forbid"`, `StrictInt` paise, `StrictBool` confirmations, length limits (text 500, names 100, notes 200), regex idempotency keys, mobile validation; business rules in services; DB CHECKs and triggers. |
| Audio handling | Media-type allowlist, 2 MiB max (refused from the declared length and while streaming), 1 KiB min, container signature check; in memory only; never stored or logged; DB lock released before reading. |
| Speech output | Only a stored assistant turn of the requesting shop; browser text refused; `Cache-Control: no-store`. |
| Data integrity | Append-only ledger, idempotency, atomic confirmation, optimistic conversation writes, FK enforcement, `BEGIN IMMEDIATE`. |
| Confirmation safeguards | Preview + explicit yes; previews never spoken; transcripts never auto-sent; LLM output grounded and limited. |
| External failures | Bounded waits, bounded concurrency, fallback to rules or a clear 503; typed input always works. |
| Credit guard | Per-shop in-memory rate limits for STT (20/min) and TTS (30/min). |

### 13.2 Security gaps (honest list)

1. **No authentication or authorization.** Anyone who can reach port 8000 can read and write any shop's data by sending `X-Shop-Id`. Documented as demo-only.
2. **Ports 8000 and 5173 are published** on all host interfaces by Docker Compose; on a shared Wi-Fi network, others could reach the API.
3. **No HTTPS**; microphone access works only on `localhost`.
4. **Rate limits are per process and per `X-Shop-Id`** (client-controlled), reset on restart.
5. **Personal data at rest is unencrypted** (customer names, mobile numbers in SQLite).
6. **Third-party data flow:** with Sarvam on, recordings, unclear message text and spoken reply text go to Sarvam. Zero-data-retention confirmation from Sarvam was still pending on 30 Nov (Recorded (docs)).
7. **CORS** allows any method and header for configured origins (acceptable for a local demo).
8. **No audit log** of who did what (there is no "who").
9. **No backup or restore tooling** beyond the documented advice to back up before a rebuild migration.

### 13.3 Reliability risks

- SQLite with `BEGIN IMMEDIATE` serializes all writes; fine for one shop, a bottleneck at scale.
- Provider worker threads can outlive requests; shutdown can wait on a stuck call.
- No retries/backoff for Sarvam; a brief outage means fallback for that request.
- No monitoring, metrics or structured logs; `/api/health` is the only signal.
- Conversations and turns grow without cleanup.

---

## 14. Engineering decisions and trade-offs

Each decision below lists what the records show. Where no alternatives were recorded, the "options" and "disadvantages" are marked as *retrospective analysis*.

| Decision | Problem | Options (recorded?) | Chosen | Advantages | Disadvantages / limits | Later |
|---|---|---|---|---|---|---|
| React + TS + Vite + Tailwind | A responsive UI built fast by two people | Not recorded | This stack (P0) | Typed API mirrors, good test tooling, fast builds | Bundle 362 kB; no offline/PWA | PWA, code splitting |
| FastAPI + Pydantic | Strict validation of money inputs, async voice endpoints | Not recorded | FastAPI | Schemas = validation + OpenAPI docs; dependency injection | Sync DB with async voice parts mixed carefully | Keep |
| SQLite | Zero-setup local DB for a demo | Not recorded | SQLite in WAL + `BEGIN IMMEDIATE` | No server; easy backup; strong constraints | Single writer; CHECK changes need rebuilds (0005) | PostgreSQL for multi-shop hosting |
| Docker Compose | Same run on any laptop | Not recorded | Two containers + named volume | One command; data survives rebuilds | Must rebuild to see code changes (Bug 16) | Dev compose with reload |
| External speech/LLM (Sarvam) | Indian-language STT/TTS/LLM | Web Speech API rejected (sends audio to Google) — recorded | Sarvam behind interfaces | Quality for te/hi; one vendor, one key | Cost, privacy, vendor dependence | Second provider via the same interfaces |
| Explicit confirmation | Mis-heard or mis-parsed amounts would corrupt the ledger | Recorded as a non-negotiable rule | Preview + yes; idempotent commit | No silent wrong entries | One extra tap per entry | Keep |
| Pending actions table | Confirmation must survive concurrency and expire | Plan corrected in review (Bug 1) | DB table with statuses + constraints | Atomic, idempotent, auditable | More schema and code | Keep |
| Rules first, LLM second | LLM may invent amounts | Recorded (2D requirements) | Rules authority; LLM fills gaps only after checks | 0 wrong fields in evaluation; works with no key | Lexicon maintenance; unusual phrasings fail (Bug 12) | Grow lexicon from real logs |
| Separate frontend/backend | Money rules must not depend on the browser | Implied by rules | REST API; backend authoritative | Any client can reuse the API | Two deployables | Keep |
| UPI declared, not verified | No bank integration in scope | Recorded (2U) | Record method; say "not verified" everywhere | Honest; simple | Cannot detect a false claim | Payment-provider webhooks |
| Integer paise | Floating-point rounding | Recorded rule | `StrictInt`, `BigInteger`, string parsing in UI | Exact sums | Conversions needed at edges | Keep |
| Append-only ledger | History must not be edited | Recorded rule | Triggers + reversal rows | Full audit trail | Corrections need reversals | Keep |
| Canonical Latin names + aliases | Same person typed in three scripts | Recorded (P1 corrections) | Latin canonical + verified aliases | Exact matching across scripts | Shopkeeper must confirm transliteration | Better transliteration |
| Hash router, no state library | Small app, few screens | Not recorded | 35-line router, hooks | No dependencies | Not scalable to many screens | Adopt a router if screens grow |

> **Callout: why "the LLM proposes, the backend decides" matters.** In the evaluation the model alone invented 4 amounts out of 60 messages. Every one was rejected by grounding, and the application made 0 wrong-field errors. That single rule is the main reason the prototype can be trusted with money.

---

## 15. Current feature inventory

| Feature | Frontend | Backend | DB | External | Status | Tests | Limitations |
|---|---|---|---|---|---|---|---|
| Health and capabilities | `SystemStatusPanel` | `api/system.py` | alembic_version | none | Fully implemented | yes | — |
| Language selection (Auto/te/hi/en) | `LanguageSelector` | `nlu/language.py` | conversations.language | none | Fully implemented | yes | Native-speaker review pending |
| Customer registration (form) | `RegisterCustomerScreen` | customers service | customers, aliases | none | Fully implemented | yes | Transliteration imperfect |
| Customer registration (chat) | `ProposalCard` | `dialogue.py` | customers, aliases | optional LLM no | Fully implemented | yes | — |
| Progressive identification | `CustomerFinder`, `ChoiceCards` | `identify_customer` | customers, aliases | none | Fully implemented | yes | — |
| Aliases | `CustomerDetails`, chat | customers service | customer_aliases | none | Fully implemented | yes | — |
| Customer update | `CustomerDetails` | `PATCH /customers/{id}` | customers | none | Fully implemented | yes | No way to deactivate a customer: `is_active` exists but no endpoint sets it to false |
| Sales (cash/UPI/udhaar, walk-in) | `RecordSaleScreen`, chat | ledger | transactions | none | Fully implemented | yes | Bug 13 in chat method answer |
| Repayments (cash/UPI) | `RecordRepaymentScreen`, chat | ledger | transactions | none | Fully implemented | yes | No advance payments |
| Reversals | `TransactionRow` | ledger | transactions | none | Fully implemented (forms) | yes | Not available by chat ("undo") |
| Transaction history | `HistoryScreen`, customer ledger | ledger | transactions | none | Fully implemented | yes | — |
| Daily summary | `DashboardScreen`, chat | reports | transactions | none | Fully implemented | yes | Today only in UI; API accepts a date |
| Outstanding list | `DashboardScreen` | reports | transactions | none | Fully implemented | yes | — |
| Chat in en/hi/te | `ChatScreen` | assistant | conversations, turns, pending | none | Fully implemented | yes | Rule coverage of phrasings |
| LLM-assisted extraction | (transparent) | `nlu/llm.py`, `sarvam.py` | none | Sarvam 105B | Fully implemented; mocked by default | yes (fake) | Live quality from 60-message eval only |
| Voice input (STT) | `VoiceControls`, hooks | voice | none | Saaras v4 | Implemented; demonstrated live | yes (fake) | Full live evaluation not run |
| Spoken replies (TTS) | `SpeechControls`, playback hook | voice | turns (read) | Bulbul v4 Flash | Implemented; demonstrated live | yes (fake) | Pronunciation not rated |
| Multi-shop | none (always shop 1) | `X-Shop-Id`, `/shops` | shops | none | Partially implemented | yes (isolation) | No auth; no UI |
| Authentication | — | — | — | — | Not implemented | — | — |
| Expenses, inventory, suppliers, insights | — | — | — | — | Planned (Round 3) | — | — |
| Weekly/monthly reports, exports | — | — | — | — | Planned | — | — |

---

## 16. Lessons learned

*This chapter is retrospective analysis written for this document. It is not a record of what the team discussed at the time.*

**1. What we initially got wrong, and the reviews caught.** The first confirmation design broke its own constraint (Bug 1); the first timeout did not bound anything (Bug 5); the first slot release leaked (Bug 6). In each case the code "worked" in the happy path. *Lesson:* ask "what happens if this is interrupted, repeated, or runs twice at once?"

**2. Valuable architecture decisions.** Rules-first NLU, the append-only ledger, database constraints as a second line of defence, the provider interfaces and mock-by-default. These let the team add LLM and voice late without touching the ledger.

**3. Decisions that created technical debt.** `dialogue.py` is 1,338 lines with many branches (the method/remainder inconsistency in Bug 13 lives there); four milestones share one commit; lexicon growth is manual; SQLite limits future hosting.

**4. Debugging.** Bug 11 looked like a session/state problem but was a vocabulary collision. The fix came from tracing the real flow on a temporary database rather than guessing. Bug 16 taught the difference between the working tree and the running container.

**5. Testing.** Snapshot tests ("nothing was saved before confirmation") and concurrency tests caught classes of bugs that example tests would miss. But 1,170 green tests did not catch Bugs 11–13: they only test phrasings someone thought of. Manual testing with natural speech is still essential.

**6. Before Round 3, understand:** how `Turn` in `dialogue.py` moves between steps; how `pending.confirm` keeps one transaction; how `ProviderPool` bounds waits; how migration 0005 rebuilt a table safely.

**7. Not blindly accepting AI-generated code.** What worked in this project: plan first; independent review as a separate step; approve fixes explicitly; forbid scope creep; demand that numbers (test counts, accuracy) are re-measured, not repeated (the 56/60 → 55/60 correction and the ₹1 → ₹2 pricing correction are examples).

**8. Reviewing before merging.** Read the diff file by file; check that every new rule has a test; check docs claims against code (Bug 9, Bug 14); run the full suites; rebuild the container and try it in the browser.

**9. Asking better engineering questions.** "Which constraint is checked when?", "What does the user see if this provider hangs?", "Can a value the user cannot see still change the result?" (Bug 3), "Is the amount in this answer checked?" (Bugs 8 and 13).

**10. Debugging independently.** Reproduce with the smallest input through the real API (`tests/assistant_helpers.Chat` on a temp DB); read `nlu` output for the message (`understand(text)`); check the conversation `state` JSON; check `/api/capabilities` for provider fallbacks; check `git status` and whether the container was rebuilt.

---

## 17. Round 3 readiness and next steps

Nothing here is implemented. Complexity: S (hours), M (a day), L (several days).

### A. Preserve (do not break)

Explicit confirmation and atomic pending actions; append-only ledger and triggers; integer paise; rules-first NLU with grounding; mock-by-default providers; transcript review before send; previews never spoken; "cash collected" wording and UPI-not-verified notes; the full test suites.

### B. Bugs that must be fixed (mandatory)

| Item | Why | Affects | Files | Complexity / risk | Acceptance criteria | How to test |
|---|---|---|---|---|---|---|
| **B1. Bug 13:** check amounts in the "cash or UPI?" answer | A stated amount is silently replaced | Chat sales and repayments | `assistant/dialogue.py` (method branch), tests | S / low | "cash 100" for a ₹200 question → asked again, amounts unchanged; "cash 200" and "cash" still work; repayments too | Parametrized tests mirroring `test_a_remainder_reply_with_a_different_amount_is_asked_again`, en/hi/te |
| **B2.** Remove stale registry comment and unreachable `PLANNED_PROVIDERS` branch | Misleading for maintainers | none at runtime | `providers/registry.py` | S / none | Comments match behaviour | Existing provider tests |

### C. Technical debt

| Item | Why | Files | Complexity | Acceptance | Test |
|---|---|---|---|---|---|
| C1. Split `dialogue.py` by concern (sale, repayment, query, registration, alias) | 1,338 lines; hard to review | `assistant/dialogue.py` | L / medium risk | No behaviour change | Full suite unchanged |
| C2. Record voice origin of messages (`input_mode`) | Documented gap | `assistant/schemas.py`, `service.py`, `ChatScreen.tsx` | S | Voice turns stored with `source: "voice"` | API + UI tests |
| C3. Add CI (GitHub Actions) for tests, lint, typecheck, build | Tests run only by hand | `.github/workflows/` | S | Every push runs checks | Green pipeline |
| C4. Speed up the backend suite | ~15 min locally | `tests/conftest.py` | M | < 5 min | Timing |

### D. Incomplete features

Reversal ("undo") from the chat; a shop selector in the UI (or removal of multi-shop until auth exists); daily summary for a chosen date in the UI; customer deactivation (the `is_active` column exists and is respected by queries, but nothing can set it to false); full live voice evaluation (`evaluate_voice.py`) after the retention gate.

### E. Improvements worth considering (optional)

Learn new lexicon words from logged (consented, synthetic) failures; show the LLM's role in the preview more visibly; offline-friendly PWA; CSV export of the ledger.

### F. Scalability

PostgreSQL behind the same SQLAlchemy models (Alembic migrations need a review because 0005 is SQLite-specific); a proper job model or async HTTP client for providers; retention/cleanup of conversations.

### G. Security (mandatory before any real shop data)

| Item | Acceptance criteria |
|---|---|
| G1. Authentication and per-shop authorization replacing trust in `X-Shop-Id` | A user can only see and change their own shop; tests for cross-shop access return 403/404 |
| G2. HTTPS and not publishing 8000 on all interfaces | API reachable only via the frontend/proxy over TLS |
| G3. Sarvam data-retention confirmation (ZDR) recorded | Written confirmation stored with the team |
| G4. Backups | Documented, tested restore |

### H. Voice and multilingual

Native-speaker review of hi/te strings and spoken text; noisy-shop and accent evaluation; mobile device checklist; code-mixed phrasing set for the rules.

### I. Testing

Browser end-to-end tests (one voice-less happy path per language); a regression corpus of natural phrasings (Bugs 11–13 style); load test of concurrent confirmations on the chosen database.

### J. Deployment readiness

Today: local Docker demo only. Needed: TLS, auth, secrets management, logging/monitoring, backups, a non-root container user (both Dockerfiles currently run as root), resource limits.

**Round 3 order recommended by this audit:** B1 → C3 → G1/G2 → new modules (`expenses`, `inventory`, `suppliers`, `insights`) as new packages under `backend/app/modules/`, each with its own migration, as `CLAUDE.md` requires.

## 18. Hackathon judge technical Q&A

Format: **Short answer** (for a live pitch) · **Simply** · **Technically** · **Limitation**.

### Problem and product

**Q1. What problem does DukaanSaathi solve?**
Short: Shopkeepers keep udhaar in notebooks; we let them record and query it by voice in Telugu, Hindi or English. · Simply: talk to your ledger. · Technically: voice/typed input → rule-based NLU with checked LLM help → exact customer identification → preview → explicit confirm → append-only ledger. · Limitation: tested with synthetic data only.

**Q2. Who is the user?**
Short: Kirana owners who prefer speaking their language to filling forms. · Simply: the person at the counter. · Technically: UI in en/hi/te, language auto-detection, assistant replies from per-language templates. · Limitation: no field study with real shopkeepers yet.

**Q3. How is this different from Khatabook-style apps?**
Short: You speak naturally, in three languages, and it never saves a money record without your yes. · Simply: conversation instead of forms, safety instead of guesses. · Technically: grounded extraction, namesake blocking, idempotent atomic confirmation. · Limitation: fewer features (no reminders, payments or exports).

**Q4. Why voice-first and not voice-only?**
Short: Typing always works, so a noisy shop or a missing key never stops business. · Technically: the app starts with mock providers; the mic appears only if STT is available. · Limitation: voice UX on phones not tested.

### Architecture

**Q5. Describe the architecture in one breath.**
Short: React frontend, FastAPI backend, SQLite, Sarvam for speech and language, Docker Compose. · Technically: domain packages (customers, ledger, reports, assistant, voice), provider interfaces with mock defaults, bounded thread pools per provider. · Limitation: single-process, single-database deployment.

**Q6. Where is the business logic?**
Short: Only in the backend. · Simply: the browser shows, the server decides. · Technically: `ledger/service.py` is the only writer of money rows; the UI's breakdown hint is display-only. · Limitation: none in principle.

**Q7. How do you swap Sarvam for another provider?**
Short: Write one adapter class and register it. · Technically: `providers/base.py` ABCs; `registry.py` factory dicts; `STT_PROVIDER`/`TTS_PROVIDER`/`LLM_PROVIDER` env vars. · Limitation: evaluation scripts and persona names are Sarvam-specific.

**Q8. What happens if Sarvam is down?**
Short: Typing still works; the rules handle the chat; voice shows a clear message. · Technically: deadline-bounded waits, a 4-slot pool per provider, fallback to rules, 503 `VOICE_UNAVAILABLE` with a reason. · Limitation: no retries.

### Frontend

**Q9. Why React and TypeScript?**
Short: Typed mirrors of every API response and good testing tools. · Limitation (retrospective): no recorded comparison with alternatives.

**Q10. How do you prevent the UI from saving a wrong amount?**
Short: The UI never decides; it shows the server's preview and sends an explicit confirm with an idempotency key. · Technically: `mockApi` tests assert no write request before confirmation.

**Q11. How does recording work in the browser?**
Short: MediaRecorder, max 28 seconds, uploaded as raw audio. · Technically: first supported of webm/ogg/mp4/aac; tracks stopped on every exit; secure context required. · Limitation: needs HTTPS outside localhost.

### Backend and API

**Q12. Why FastAPI?**
Short: Pydantic validation and automatic OpenAPI docs fit strict money inputs. · Technically: `StrictInt` paise rejects `200.0` and `"200"`.

**Q13. How many endpoints?**
Short: 30 under `/api`. · Technically: system 2, shops 2, customers 9 (incl. customer ledger), ledger 8, reports 2, assistant 5, voice 2. · Limitation: `/shops` and single-transaction GET have no UI caller.

**Q14. How are errors returned?**
Short: A stable code the UI translates. · Technically: `{"error": {code, message, details}}` from `DomainError`.

**Q15. What does idempotency mean here?**
Short: Pressing Save twice saves once. · Technically: UNIQUE (`shop_id`, `idempotency_key`); replay returns the original with `replayed: true`; reusing a key for a different body is 409.

### Database and integrity

**Q16. Why SQLite?**
Short: Zero setup for a laptop demo, with real constraints and transactions. · Limitation: one writer at a time; PostgreSQL needed for hosting many shops.

**Q17. Can a ledger entry be edited or deleted?**
Short: No — database triggers forbid it; corrections are reversal rows. · Technically: `trg_transactions_no_update`, `trg_transactions_no_delete`; UNIQUE `reverses_id`.

**Q18. How is a balance computed?**
Short: Sum of the customer's balance deltas, every time. · Technically: sale +credit, repayment −amount, reversal negates. Never stored, never computed in the browser.

**Q19. What if two people confirm the same sale at the same moment?**
Short: Exactly one row is saved. · Technically: `BEGIN IMMEDIATE`, conditional UPDATE on `status='pending'`, UNIQUE `transaction_id`; tested with 10 concurrent confirmations.

**Q20. Why integer paise?**
Short: Floats can't represent money exactly. · Technically: `BigInteger` columns, `StrictInt`, Decimal for LLM values, string parsing in the UI.

### AI and LLM

**Q21. Does the LLM write to your database?**
Short: Never. It only proposes JSON; the backend validates and the shopkeeper confirms. · Technically: no tools, `complete_json` returns data only.

**Q22. How do you stop hallucinated amounts?**
Short: Every amount must appear in what the shopkeeper said. · Technically: grounding against `numbers.py` (200 = ₹200 = "do sau"); one invented amount rejects the whole answer. · Evidence: 4 invented amounts in 60 messages, all rejected.

**Q23. When is the LLM called?**
Short: Only when the rules can't fully read a sale or payment — 12 of 60 in our evaluation. · Limitation: messages sent to Sarvam include names and amounts.

**Q24. What accuracy do you have?**
Short: 55/60 fully correct with zero wrong fields on our 60-message test set; rules alone 50/60. · Limitation: small, team-written set; model-alone accuracy (intent 93%, roles 83%) is not the app's accuracy.

**Q25. Can the LLM decide if something is credit?**
Short: No. Only total or paid; cash, UPI and udhaar need the shopkeeper's words or an answer.

### Speech

**Q26. Which STT and why?**
Short: Sarvam Saaras v4, built for Indian languages. · Limitation: no word-level confidence, so the transcript is always reviewed.

**Q27. Is a voice command executed directly?**
Short: No. The transcript goes into the text box; the shopkeeper edits and taps Send, then still confirms the preview.

**Q28. Which TTS and why?**
Short: Sarvam Bulbul v4 Flash with one persona per language. · Limitation: pronunciation not yet rated by native speakers; ₹2.00 per 1,000 characters (recorded price).

**Q29. Can the browser make the server say anything?**
Short: No — it sends only a turn id; the server builds the spoken text from its own stored reply, for that shop only.

**Q30. Do you read previews aloud?**
Short: No. Only replies that leave no pending action, and only if the shopkeeper switched spoken replies on (off by default).

### Multilingual

**Q31. How do you handle Telugu/Hindi text processing?**
Short: Our own tokenizer keeps vowel signs inside words; lexicons per language; number words including साढ़े and ఐదొందలు. · Limitation: lexicon coverage grows by hand.

**Q32. How do you match "రమేష్" to "Ramesh"?**
Short: Canonical names are stored in English letters; Telugu/Hindi spellings are verified aliases. Similar-sounding names are only suggestions.

**Q33. Two customers named Ramesh Kumar?**
Short: We ask surname, then mobile, then show cards; sales and payments additionally require confirming the code and mobile.

**Q34. Code-mixed sentences?**
Short: Lexicons are merged, so "Ramesh ne 500 ka saaman liya, 200 cash" works. · Limitation: broad code-mixing not systematically evaluated.

### Security, scale, reliability

**Q35. Is it secure?**
Short: It is a prototype: money integrity is strong, but there is no login; `X-Shop-Id` is not authentication. We say so in the API docs.

**Q36. What about privacy?**
Short: Audio and transcripts are never stored; the key never leaves the backend; with Sarvam on, data goes to Sarvam — retention must be set to 0 days and ZDR confirmation was pending.

**Q37. How would you scale?**
Short: PostgreSQL, authentication, per-shop authorization, async provider calls, monitoring. · Limitation: none of this is built.

**Q38. How do you know it works?**
Short: 1,170 backend and 181 frontend automated tests pass (re-run 8 Dec 2026), plus a live browser demo in three languages. · Limitation: no end-to-end browser tests; one known open bug.

**Q39. Tell us about a bug you found.**
Short: "Customer" as a surname wasn't understood because it's also an app keyword; we traced the real flow and added a narrowly scoped surname-answer rule with tests.

**Q40. Any known open bug?**
Short: Yes — if you answer "cash or UPI?" with a different amount, the amount is ignored; the preview shows it and nothing saves without yes. Fix planned first in Round 3.

### Deployment, impact, future

**Q41. How do you run it?**
Short: `docker compose up -d --build`, open localhost:5173; works with no keys.

**Q42. Is it deployed publicly?**
Short: No. Local Docker only; no HTTPS.

**Q43. Business impact?**
Short: Fewer missed udhaar entries and a daily view of collections, in the shopkeeper's own language. · Limitation: not measured with real shops.

**Q44. What's next?**
Short: Fix the open bug, add CI and authentication, then Round 3 modules: expenses, inventory, suppliers, insights.

**Q45. Why should we trust an AI-built codebase?**
Short: Every milestone went through plan review, independent code review and full test runs; reviewers found and fixed real defects (13 recorded), and this audit re-ran everything.

### Hard follow-ups

- *"If UPI isn't verified, what stops a fake entry?"* Nothing technical; it is the shopkeeper's own record, labelled "declared, not verified".
- *"Your 60 test sentences were written by you — isn't that biased?"* Yes; a representative external set is future work.
- *"What if the shopkeeper says yes by mistake?"* Reverse it with a reason; the original stays visible.
- *"Why not let the LLM do everything?"* Measured: alone it invented amounts; with checks, zero wrong fields.

---

## 19. Glossary

| Term | Meaning |
|---|---|
| Alias | A verified alternative spelling of a customer's name (e.g. రమేష్ for Ramesh) |
| Alembic | Tool that applies numbered database schema changes (migrations) |
| API | The set of URLs the frontend calls on the backend; like a waiter between dining room and kitchen |
| Append-only | Rows are only added, never changed or deleted |
| ABC (abstract base class) | A Python "contract" class that adapters must implement |
| `BEGIN IMMEDIATE` | SQLite command that takes the write lock at the start of a transaction |
| Canonical name | The official Latin-script name stored for a customer |
| CHECK constraint | A database rule a row must satisfy |
| Code-mixing | Mixing languages in one sentence |
| CORS | Browser rule about which websites may call an API |
| Grounding | Requiring each extracted amount to appear in the original text |
| Idempotency key | A unique id that makes repeating a request safe |
| Kirana | A neighbourhood grocery shop in India |
| LLM | Large language model (here Sarvam 105B) |
| Mock provider | A stand-in that reports "unavailable", used when no key is set |
| Namesake | Another active customer with the same full name |
| NLU | Natural-language understanding: turning text into structured data |
| Optimistic concurrency | Write only if the version you read is still current |
| Paise | 1/100 of a rupee; all money is stored as whole paise |
| Pending action | A previewed sale/payment waiting for explicit confirmation |
| Persona | A Bulbul v4 voice, e.g. `kavitha_te_conversation` |
| Provider pool | A small fixed set of threads for external calls, with a slot limit |
| Reversal | A new ledger row that cancels an earlier one |
| STT / TTS | Speech-to-text / text-to-speech |
| Transliteration | Writing a word in another script by sound (not translation) |
| Udhaar | Credit; the amount a customer owes |
| UPI | India's instant payment system; here declared by the shopkeeper, never verified |
| WAL | SQLite's write-ahead logging mode |
| ZDR | Zero data retention at the provider |

---

## Appendix A. Source file index

| Path | Lines | Purpose |
|---|---|---|
| `backend/app/main.py` | 83 | App factory |
| `backend/app/core/config.py` | 95 | Settings |
| `backend/app/core/db.py` | 93 | Engine, pragmas, `BEGIN IMMEDIATE`, sessions |
| `backend/app/modules/assistant/dialogue.py` | 1,338 | Conversation step machine |
| `backend/app/modules/assistant/service.py` | 287 | Turn transactions, conditional state writes |
| `backend/app/modules/assistant/pending.py` | 190 | Atomic confirmation |
| `backend/app/modules/assistant/nlu/grounding.py` | 389 | Evidence, questions, consistency |
| `backend/app/modules/assistant/nlu/lexicon.py` | 453 | Word lists in three languages |
| `backend/app/modules/assistant/nlu/llm.py` | 254 | Checked LLM extraction |
| `backend/app/modules/ledger/service.py` | 536 | Only writer of money rows |
| `backend/app/modules/customers/service.py` | 489 | Registration, identification, aliases |
| `backend/app/modules/reports/service.py` | 202 | Daily summary, outstanding |
| `backend/app/modules/voice/service.py` | 189 | Upload checks, transcribe, speak |
| `backend/app/modules/voice/speech_text.py` | 194 | Spoken text builder |
| `backend/app/providers/pool.py` | 61 | Bounded provider thread pool |
| `backend/app/providers/sarvam*.py` | 179 / 154 / 182 | LLM / STT / TTS adapters |
| `backend/alembic/versions/0001`–`0005` | | Migrations |
| `frontend/src/features/assistant/ChatScreen.tsx` | 395 | Chat UI |
| `frontend/src/features/ledger/RecordSaleScreen.tsx` | 366 | Sale form |
| `frontend/src/features/voice/useVoiceRecorder.ts` | 217 | Recording |
| `frontend/src/features/voice/useVoicePlayback.ts` | 190 | Playback |
| `frontend/src/api/client.ts` | 236 | HTTP client |
| `frontend/src/i18n/strings.ts` | 958 | UI strings |

Backend application + migrations + scripts + frontend source: about 19,600 lines; backend tests about 8,900 lines.

## Appendix B. Error codes (from the backend source)

Ledger: `SALE_TOTAL_NOT_POSITIVE`, `CASH_EXCEEDS_TOTAL`, `UPI_EXCEEDS_TOTAL`, `PAID_EXCEEDS_TOTAL`, `CREDIT_EXCEEDS_TOTAL`, `CREDIT_MISMATCH`, `AMOUNTS_DONT_ADD_UP`, `CREDIT_REQUIRES_CUSTOMER`, `REPAYMENT_NOT_POSITIVE`, `NO_OUTSTANDING_BALANCE`, `REPAYMENT_EXCEEDS_BALANCE`, `INVALID_PAYMENT_METHOD`, `REVERSAL_REASON_REQUIRED`, `ALREADY_REVERSED`, `CANNOT_REVERSE_REVERSAL`, `REVERSAL_WOULD_CREATE_ADVANCE`, `TRANSACTION_NOT_FOUND`, `TRANSACTION_CONFLICT`, `IDEMPOTENCY_KEY_REUSED`, `AMOUNT_NEGATIVE`.
Customers: `NAME_REQUIRED`, `NAME_TOO_LONG`, `NAME_INVALID_CHARACTERS`, `CANONICAL_NAME_NOT_LATIN`, `TRANSLITERATION_NOT_CONFIRMED`, `INVALID_MOBILE`, `MOBILE_ALREADY_REGISTERED`, `MOBILE_REQUIRED_FOR_DUPLICATE_NAME`, `SAME_NAME_CUSTOMER_WITHOUT_MOBILE` (warning), `CUSTOMER_NOT_FOUND`, `CUSTOMER_INACTIVE`, `CUSTOMER_VERIFICATION_REQUIRED`, `ALIAS_ALREADY_EXISTS`, `ALIAS_MATCHES_CANONICAL`, `ALIAS_NOT_FOUND`.
Shops: `SHOP_NOT_FOUND`, `SHOP_NAME_REQUIRED`.
Assistant: `CONVERSATION_NOT_FOUND`, `CONVERSATION_CHANGED`, `SELECTION_NOT_OFFERED`, `SELECTION_STALE`, `ACTION_NOT_FOUND`, `ACTION_EXPIRED`, `ACTION_KIND_UNSUPPORTED`, `UNEXPLAINED_AMOUNT`.
Voice: `AUDIO_FORMAT_UNSUPPORTED`, `AUDIO_TOO_LARGE`, `AUDIO_INCOMPLETE`, `AUDIO_EMPTY`, `AUDIO_MALFORMED`, `AUDIO_REJECTED`, `NOTHING_HEARD`, `VOICE_RATE_LIMITED`, `VOICE_UNAVAILABLE`, `TURN_NOT_FOUND`, `TURN_NOT_SPEAKABLE`, `NOTHING_TO_SPEAK`.

## Appendix C. Commands

```powershell
# Backend tests
cd backend; .\.venv\Scripts\python.exe -m pytest
# Backend dev server
cd backend; .\.venv\Scripts\alembic.exe upgrade head; .\.venv\Scripts\uvicorn.exe app.main:create_app --factory --reload
# Frontend
cd frontend; npm run dev
cd frontend; npm test; npm run lint; npm run build
# Full stack
docker compose up -d --build   # then http://localhost:5173
```

## Appendix D. Historical information that could not be recovered

- The root cause of each intermediate test failure during P0–2E: the failures are recorded in the session log but were not reconstructed (see Chapter 11).
- The options considered for React, FastAPI, SQLite and Docker (no recorded comparison).
- GitHub pull requests or releases (none referenced; GitHub itself not queried).
- How the untracked runbook PDF (the earlier, uncorrected report) was produced, and its full contents (not reviewed here).
- The full backend test count at the moment `6e4099c` was committed.
- In which session step the daily-summary phrasing fix (Bug 12) was made.
- The live Docker database state (not opened in this audit).

## Appendix E. How this document was produced

1. Repository, docs and four Claude Code session logs were read (user prompts extracted with a script; secrets not printed).
2. Tests were run: backend 1,170 passed; frontend 181 passed; lint, typecheck and production build exit 0.
3. Bug 13 was reproduced with a throwaway test placed outside the repository against a temporary database.
4. The Markdown was converted to HTML (markdown-it), diagrams rendered with Mermaid, and the PDF printed with headless Chrome using the "Nirmala UI" font for ₹, Devanagari and Telugu. Rendered pages were inspected.
