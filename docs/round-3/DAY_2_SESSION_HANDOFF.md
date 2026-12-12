# DukaanSaathi Round 3: Day 2 session handoff

Written 2026-12-11 at the end of a long Claude Code session, so that a fresh session can continue
without the conversation history. Facts here were checked against the repository on 2026-12-11.
Where something was not checked, it says so. **Read this file, then `CLAUDE.md`, then
`docs/round-3/ROUND_3_FINAL_VERIFICATION_CHECKLIST.md` (the single source of truth for open work).**

**Update 2026-12-13 (newest): frontend handoff assessment done.** See `docs/round-3/FRONTEND_HANDOFF.md`
and `docs/round-3/API_REFERENCE.md`. No application code changed; checklist now 85 items (Pending 35,
Partially Verified 29, Verified 14, Deferred 4, Blocked 2, In Progress 1). Next: the user's decisions G1 and
D1 to D5, then the final Git review and push, which the teammate needs before starting.

**Earlier on 2026-12-13.** SmartStock backend **approved by the user 2026-12-12** (SS-04). Calculation logic verified by independent recalculation and browser testing on a temporary shop; sale confirmation and reversal verified; the copy of Test Kirana correctly reports insufficient history. Still pending: real-shop sales (SS-02) and a SmartStock screen, which does not exist yet (SS-03). Error
handling fixed (FIN-13, FIN-14, UI-08 / D-08): one error shape, no submitted value repeated, id and date
limits; see `docs/architecture.md`, "Error replies and input limits". backend **3087 passed in 502.53s**, 0 failed, 0 skipped (2999 + 88 new); frontend **223 passed (23 files)** (216 + 7 new), lint / tsc / build exit 0. Checklist: 81 items
(Pending 32, Partially Verified 29, Verified 13, Deferred 4, Blocked 2, In Progress 1). Nothing committed.

**Update 2026-12-12 (superseded where the update above differs).** Baseline on 12 December (HEAD `9054c18`, branch `main`, nothing committed): backend **2999 passed in 359.94s**, 0 failed, 0 skipped; frontend **216 passed (22 files)**, lint / tsc / build exit 0. Local
database unchanged, Alembic head `0013_shop_name_keys`. SmartStock was checked in the browser on an
isolated test shop and on a copy of Test Kirana: 12 products, 0 mismatches with an independent
recomputation; evidence `docs/round-3/smartstock-check-2026-12-12/`. **SmartStock is still not approved (SS-04).** Next backend gap found:
oversized ids and extreme dates answer a bare 500 (FIN-13), errors have three shapes (UI-08 / D-08) and a
malformed login request gets its password repeated (FIN-14). Not fixed: the fix needs the user's approval.
The checklist has 81 items. No application code changed.

**End-of-day checkpoint (2026-12-11, read-only; nothing implemented after it).** State at the end of
Friday 11 December 2026:
- Day 2 phases: 1 (D-01) and 2 (Guided Voice) **completed and approved** (the user's checkpoint
  instruction: "Phases 1–3: completed/approved"); 3 (Shop-specific Memory) **completed and approved**
  ("Approve Memory"); 4 (SmartStock) **implemented, automated tests passed, NOT approved** (SS-04
  pending); 5 (Business Brain) **completed and approved**; 6 (final verification) **in progress**.
- Repository: branch `main`, HEAD `9054c183ce9af5e8861f117f5562e60ca2e39d00`, nothing committed;
  `git status`: 72 modified tracked files, 82 untracked entries (directories counted once; 168
  untracked files with `--untracked-files=all`).
- Local database `backend/data/dukaansaathi.db`: Alembic `0013_shop_name_keys` (head; 13 migration
  files). The Docker volume's database was not checked (ENV-01).
- Latest results (current code, no code change since): backend **2999 passed in 321.44s**, 0 failed,
  0 skipped; frontend **216 passed (22 files)**, lint / tsc exit 0, build successful.
- Checklist: 79 items: Pending 35, Partially Verified 27, Verified 10, Deferred 4, Blocked 2, In
  Progress 1. Tomorrow's plan: section 10.

**Update (2026-12-11, later the same day): Shop-specific Memory MVP implemented** from the approved
plan `docs/round-3/PHASE_3_MEMORY_PLAN.md`, with the user's correction that conflicting product aliases
are rejected (not warned about), in the chat and in the alias API. **Approved by the user 2026-12-11** (MEM-05). No table, no migration, no frontend change;
new `backend/app/modules/memory/` (`GET /api/memory`) and `backend/tests/test_memory.py`. The product
alias API now refuses conflicting aliases (409 `ALIAS_TAKEN` / `ALIAS_IS_PRODUCT_NAME`, 422
`ALIAS_RESERVED_WORD`), and product create / rename refuse another product's alias (409
`PRODUCT_NAME_IS_ALIAS`). The chat memory list is reply text only (no `result`, which the frozen
frontend would draw as a summary card). Full backend now **2983 passed in 315.74s**; the sections below
are updated where marked. Business Brain chat answers sent `result.type = "business_brain"`, which the
frozen frontend's result card threw on (confirmed by a throwaway render test); fixed at the user's request:
they now reply in text with no `result` (`tests/test_chat_result_types.py` guards it). Full backend after
that fix: **2999 passed in 321.44s**. **Browser check done 2026-12-11** (signed in as testowner1,
typed English): every Memory and Business Brain scenario passed, Round 2 chat cards and a cancelled
credit-sale preview still work; no defects; the other-shop case is only partly checked (shop 1 has no
data). Evidence and exact steps: `docs/round-3/browser-check-2026-12-11/` (report + 32 screenshots).
MEM-02 and BB-02 are now Partially Verified. The user then approved Memory ("Approve Memory", MEM-05 Verified). Details: architecture,
"Day 2: Shop-specific Memory MVP"; progress log section of the same name; checklist MEM-01 to MEM-06.

## 1. What DukaanSaathi is and how it is built

A voice-first business assistant for kirana shop owners (Telugu, Hindi, English). Two people share
one laptop. Product rules: `docs/architecture.md`; layout and hard rules: `CLAUDE.md` (also
`AGENTS.md`); Sarvam support matrix: `docs/providers.md`.

- Backend: FastAPI app factory `app.main:create_app`, SQLAlchemy, Alembic migrations 0001–0013,
  SQLite (`backend/data/dukaansaathi.db`), Python 3.13 venv in `backend/.venv`.
- Frontend: Vite + React 19 + TypeScript + Tailwind 4 in `frontend/`.
- Providers: Sarvam (`sarvam-105b` LLM, `saaras:v4` STT, `bulbul:v4-flash` TTS) or mocks; the app
  starts with no keys. Sarvam's written ZDR confirmation covers only those three models; never
  claim DukaanSaathi itself has zero data retention.
- Business modules (`backend/app/modules/`): `customers`, `ledger` (the only writer of financial
  rows), `reports`, `assistant` (chat), `voice`, `products`, `inventory`, `purchases`, `sales`,
  `expenses`, `audit`, `auth`, `shops`, `smartstock` (Day 2), `business_brain` (Day 2).

## 2. Git state (checked 2026-12-11, end of day)

- Branch: `main`. HEAD: `9054c183ce9af5e8861f117f5562e60ca2e39d00` ("Add corrected multilingual
  DukaanSaathi project report"). All of Round 3 is **uncommitted**.
- 72 modified tracked files, 82 untracked entries (git lists a new directory once; 168 untracked files
  in all). The lists below are current as of the end-of-day checkpoint.
- **Restrictions (user, standing):** no `git commit`, no `git push`, no reset, no discarding
  changes, no branch switch, no destructive Git. The single commit and push happen on Sunday 13
  December 2026, with the user (checklist ENV-07, ENV-08).

Modified tracked files:

```text
.env.example
CLAUDE.md
README.md
backend/Dockerfile
backend/alembic/env.py
backend/app/core/config.py
backend/app/core/errors.py
backend/app/main.py
backend/app/modules/assistant/dialogue.py
backend/app/modules/assistant/locales/en.py
backend/app/modules/assistant/locales/hi.py
backend/app/modules/assistant/locales/te.py
backend/app/modules/assistant/models.py
backend/app/modules/assistant/nlu/lexicon.py
backend/app/modules/assistant/nlu/llm.py
backend/app/modules/assistant/nlu/numbers.py
backend/app/modules/assistant/nlu/requests.py
backend/app/modules/assistant/nlu/rules.py
backend/app/modules/assistant/pending.py
backend/app/modules/assistant/replies.py
backend/app/modules/assistant/router.py
backend/app/modules/assistant/schemas.py
backend/app/modules/assistant/service.py
backend/app/modules/customers/router.py
backend/app/modules/customers/service.py
backend/app/modules/ledger/router.py
backend/app/modules/ledger/schemas.py
backend/app/modules/ledger/service.py
backend/app/modules/reports/router.py
backend/app/modules/shops/deps.py
backend/app/modules/shops/models.py
backend/app/modules/shops/router.py
backend/app/modules/voice/limits.py
backend/tests/api.py
backend/tests/assistant_helpers.py
backend/tests/conftest.py
backend/tests/test_assistant_aliases.py
backend/tests/test_assistant_conversation.py
backend/tests/test_assistant_queries.py
backend/tests/test_assistant_registration.py
backend/tests/test_assistant_upi.py
backend/tests/test_concurrency.py
backend/tests/test_config_and_db.py
backend/tests/test_customer_identity.py
backend/tests/test_migration_0005.py
backend/tests/test_migrations.py
backend/tests/test_repayments.py
backend/tests/test_reports.py
backend/tests/test_sarvam_provider.py
backend/tests/test_shop_isolation.py
backend/tests/test_upi_ledger.py
backend/tests/test_voice_api.py
backend/tests/test_voice_speech_api.py
docs/architecture.md
docs/providers.md
docs/voice-demo-checklist.md
docs/voice-evaluation.md
frontend/src/App.test.tsx
frontend/src/App.tsx
frontend/src/api/client.ts
frontend/src/api/types.ts
frontend/src/components/BottomNav.tsx
frontend/src/features/assistant/AssistantResultCard.tsx
frontend/src/features/assistant/ChatScreen.tsx
frontend/src/features/assistant/PendingActionCard.tsx
frontend/src/features/dashboard/DashboardScreen.tsx
frontend/src/features/ledger/RecordRepaymentScreen.test.tsx
frontend/src/features/ledger/RecordRepaymentScreen.tsx
frontend/src/features/ledger/Upi.test.tsx
frontend/src/i18n/strings.ts
frontend/src/router.ts
frontend/vite.config.ts
```

Untracked paths (directories end with `/`):

```text
.claude/
AGENTS.md
backend/alembic/versions/0006_products_inventory_audit.py
backend/alembic/versions/0007_purchases_sale_lines.py
backend/alembic/versions/0008_pending_purchases.py
backend/alembic/versions/0009_expenses.py
backend/alembic/versions/0010_pending_expenses.py
backend/alembic/versions/0011_users_sessions.py
backend/alembic/versions/0012_round2_same_shop_triggers.py
backend/alembic/versions/0013_shop_name_keys.py
backend/app/core/confirmation.py
backend/app/core/idempotency.py
backend/app/core/origin.py
backend/app/core/quantity.py
backend/app/modules/assistant/brain_answers.py
backend/app/modules/assistant/expense_flow.py
backend/app/modules/assistant/nlu/brain.py
backend/app/modules/assistant/pending_expenses.py
backend/app/modules/assistant/pending_purchases.py
backend/app/modules/assistant/purchase_flow.py
backend/app/modules/assistant/sale_lines.py
backend/app/modules/assistant/stock_answers.py
backend/app/modules/audit/
backend/app/modules/auth/
backend/app/modules/business_brain/
backend/app/modules/memory/
backend/app/modules/expenses/
backend/app/modules/inventory/
backend/app/modules/products/
backend/app/modules/purchases/
backend/app/modules/reports/finances.py
backend/app/modules/sales/
backend/app/modules/smartstock/
backend/scripts/manage_users.py
backend/tests/fixtures/round2_intent_baseline.json
backend/tests/test_assistant_stock.py
backend/tests/test_auth.py
backend/tests/test_authorization.py
backend/tests/test_bug13_method_amount.py
backend/tests/test_business_brain.py
backend/tests/test_chat_expenses.py
backend/tests/test_chat_result_types.py
backend/tests/test_chat_purchase_races.py
backend/tests/test_chat_purchases.py
backend/tests/test_chat_sale_lines.py
backend/tests/test_expenses.py
backend/tests/test_finances_report.py
backend/tests/test_guided_voice.py
backend/tests/test_inventory.py
backend/tests/test_l2_chat.py
backend/tests/test_l2_l3_parsing.py
backend/tests/test_login_gate.py
backend/tests/test_memory.py
backend/tests/test_migration_0006.py
backend/tests/test_migration_0007.py
backend/tests/test_migration_0008.py
backend/tests/test_migration_0009.py
backend/tests/test_migration_0010.py
backend/tests/test_migration_0011.py
backend/tests/test_migration_0012.py
backend/tests/test_migration_0013.py
backend/tests/test_products.py
backend/tests/test_purchases.py
backend/tests/test_round2_audit.py
backend/tests/test_round2_intent_baseline.py
backend/tests/test_sale_lines.py
backend/tests/test_smartstock.py
docs/project-report/DukaanSaathi_Project_Documentation_and_Demo_Runbook.pdf
docs/round-2/
docs/round-3/
frontend/src/features/assistant/ChatScreenExpense.test.tsx
frontend/src/features/assistant/ChatScreenPurchase.test.tsx
frontend/src/features/assistant/ChatScreenStock.test.tsx
frontend/src/features/assistant/PendingActionCardLines.test.tsx
frontend/src/features/assistant/PendingExpenseCard.tsx
frontend/src/features/assistant/PendingPurchaseCard.tsx
frontend/src/features/auth/
frontend/src/features/expenses/
frontend/src/features/purchases/
frontend/src/lib/conversationStorage.ts
frontend/src/lib/expenses.ts
frontend/src/lib/quantity.ts
```

## 3. Round 3 and Day 2 status

Round 3 Modules 1–4 (products / inventory / audit, purchases and product lines on sales, expenses
and finances, authentication / sessions / isolation) are implemented; Module 1 and Module 4 were
approved by the user on 2026-12-10. Details: `docs/round-3/DukaanSaathi_Round_3_Progress.md`.

Day 2 phases (same table as in the checklist):

| # | Phase | State | Evidence (progress log section) |
|---|---|---|---|
| 1 | D-01 payment-method safety correction | Implemented; automated tests passed; browser verified (Payment form; test payments #8 cash ₹10 and #9 UPI ₹10 kept in Test Kirana); **completed and approved by the user 2026-12-11** | "Day 2, Phase 1: QA defect D-01" |
| 2 | Guided Voice (D-03, D-09, expense corrections, three-way sale / repayment / expense clarification) | Implemented; automated tests passed; partial English browser check with the earlier two-way wording; **completed and approved by the user 2026-12-11** (GV-13); GV-01 to GV-05 manual checks open | "Day 2, Phase 1: Guided Voice, D-03 and D-09" and its three corrections |
| 3 | Shop-specific Memory | Implemented (product aliases learned / forgotten in the chat on a yes, conflicts rejected, `GET /api/memory`); automated tests passed; English browser check passed; **approved by the user 2026-12-11** (MEM-05) | "Day 2: Shop-specific Memory MVP" |
| 4 | SmartStock intelligence | Implemented; automated tests passed; figures recomputed independently; **backend approved by the user 2026-12-12** (SS-04); real-shop sales and a screen still open | "Day 2, Phase 2: SmartStock …" + "Verification before approval" |
| 5 | Business Brain backend | Implemented; automated tests passed; English browser check passed (BB-02 partial); **completed and approved by the user 2026-12-11** | "Day 2, Phase 3: Business Brain backend" |
| 6 | Final regression, documentation, verification | **In progress**: suites green, docs current; no final browser / device / Docker regression yet | checklist ENV-* |

Note: the progress-log section "Day 2 plan (agreed 2026-12-11): PLANNED, nothing below is built
yet" is historical; phases 1, 2, 4 and 5 of that plan were built afterwards.

### Files changed by each Day 2 phase

- D-01 and Guided Voice: listed in the progress log under "Day 2, Phase 1: QA defect D-01" →
  "Files changed" and "Day 2, Phase 1: Guided Voice" → "Files changed" (and the correction
  sections after it).
- SmartStock: new `backend/app/modules/smartstock/` (`__init__.py`, `service.py`, `schemas.py`,
  `router.py`), `backend/tests/test_smartstock.py`, `docs/round-3/ROUND_3_FINAL_VERIFICATION_CHECKLIST.md`;
  changed `backend/app/main.py`, `backend/tests/test_authorization.py`.
- Business Brain: new `backend/app/modules/business_brain/` (`__init__.py`, `service.py`,
  `schemas.py`, `router.py`), `backend/app/modules/assistant/brain_answers.py`,
  `backend/app/modules/assistant/nlu/brain.py`, `backend/tests/test_business_brain.py`; changed
  `backend/app/main.py`, `assistant/nlu/lexicon.py` (word sets appended), `assistant/nlu/requests.py`
  (`QueryRequest.topic` / `period`, kind `brain`), `assistant/dialogue.py` (one branch),
  `assistant/locales/en.py`, `hi.py`, `te.py` (`brain_*` appended), `tests/test_authorization.py`
  (route counts 66 / 62 protected / 30 with ids).
- Docs touched in every phase: `docs/architecture.md`, the progress log, the question bank,
  `docs/round-3/source/revision_guide.html` and the PDF, the checklist, `CLAUDE.md` / `AGENTS.md`.
- This handoff: `docs/round-3/DAY_2_SESSION_HANDOFF.md` (new), checklist, progress log, question bank,
  revision guide and PDF (Business Brain marked approved).

## 4. Latest test results (exact, all run on 2026-12-11)

| Suite | Command (PowerShell, repo root) | Result |
|---|---|---|
| Backend, full | `cd backend; .\.venv\Scripts\python.exe -m pytest -p no:cacheprovider -o addopts="" -q` | **2999 passed in 321.44s (0:05:21)**, 0 failed, 0 skipped, exit 0 (after the Business Brain card fix, the last code change) |
| Shop-specific Memory | `… -m pytest tests/test_memory.py` | 147 passed |
| Business Brain | `… -m pytest tests/test_business_brain.py tests/test_chat_result_types.py` | 67 + 15 passed (2005 passed together with memory, the Round 2 baseline, Guided Voice, every assistant chat file and the spoken-reply tests, in 146.45s) |
| SmartStock | `… -m pytest tests/test_smartstock.py` | 36 passed |
| Round 2 baseline + Guided Voice + assistant chat files | `… -m pytest tests/test_round2_intent_baseline.py tests/test_guided_voice.py tests/test_assistant_*.py` | 1742 passed (1889 with `tests/test_memory.py`) |
| Frontend tests | `cd frontend; npm test` | 216 passed (22 files) |
| Frontend lint / types / build | `npm run lint; npx tsc -b; npm run build` | oxlint exit 0, tsc exit 0, build successful |

`pytest.ini` sets `addopts = -q`; use `-o addopts=""` to see the summary line. No application code
changed after these runs (the browser check, the approvals and this checkpoint changed documentation
only). The suites were not re-run at the checkpoint.

### What was checked, and how (end of 2026-12-11)

| Area | Automated tests | Browser | Not tested yet |
|---|---|---|---|
| D-01 payment method | Passed | **Verified** (Payment form, payments #8 / #9) | Hindi / Telugu message (LANG-01) |
| Guided Voice | Passed (GV-06 to GV-12) | **Partial**: English, earlier two-way wording only | Three-way wording (GV-01), Hindi / Telugu (GV-03, GV-04), microphone (GV-05), native review (GV-02) |
| Shop-specific Memory | Passed (147) | **Partial** (MEM-02): 13 scenarios passed in English, typed; other-shop case only as a 403 | Sale-in-progress case in the browser; native review (MEM-03); voice (MEM-04); Sunday UI (MEM-06) |
| SmartStock | Passed (36) + independent recomputation | **Partial**: isolated test shop, 2026-12-12 | SS-02 real-shop sales; SS-03 UI |
| Business Brain | Passed (67 + 15 result-type guard) | **Partial** (BB-02): week sales, expenses, outstanding, profit refusal equal the API on Test Kirana's QA data | A real shop's data; native review (BB-03); voice (BB-04) |
| Round 2 chat (summary, balance, history, sale preview) | Passed (baseline 922 cases) | **Passed** 2026-12-11 (spot check, cancelled preview) | — |
| Modules 1–3 screens and chat cards | Passed | **Partial** (UI-14, QA run) | Remaining UI-14 cards |
| Docker / phone / other browsers | — | Not tested | ENV-01, ENV-02, ENV-04 |
| Module 3 frontend anomaly | Not reproduced in later runs (216 passed each time) | — | FIN-12 investigation |

Browser evidence: `docs/round-3/browser-check-2026-12-11/` (report + 32 screenshots) and the QA report
(`../DukaanSaathi-QA-2026-12-11/`). History: 2734 before SmartStock,
2766 after it, 2770 after its verification, 2836 after Business Brain, 2983 after Shop-specific Memory, 2999 after the Business Brain card fix.

## 5. Documentation status

- Up to date: `docs/architecture.md` (SmartStock, Business Brain sections with formulas and
  example responses; Shop-specific Memory), progress log, question bank (sections 42 to 44), revision
  guide HTML and PDF (23 pages; section 31 SmartStock, 32 Business Brain, 33 Memory), the checklist, `CLAUDE.md`,
  `AGENTS.md`.
- PDF build: `powershell -ExecutionPolicy Bypass -File docs/round-3/source/build_guide.ps1`.
- There is no documentation checker in the repository. At the checkpoint a read-only check was run from
  the session's scratch folder (checklist counts, test numbers, approval wording, migration head, PDF
  newer than its HTML, `CLAUDE.md` = `AGENTS.md`); results in the progress log's checkpoint note.
- `README.md` still describes some Round 3 features as planned (checklist discrepancy 5).

## 6. Known bugs and limitations (open)

- QA defects not fixed: D-02 (mic below the fold on phones), D-04 (no product screen), D-05 (name
  casing), D-06 (checkbox name / small links), D-07 (customer chips English in hi / te). D-08
  (schema error format) fixed 2026-12-12. D-03 and D-09 fixed with automated evidence only.
- Module 3 frontend test anomaly: one run, 1 failed test with its name lost. **UNRESOLVED**, never
  reproduced (FIN-12).
- SmartStock: only sales with product lines count; past 30-day rate assumed to continue; days out
  of stock still averaged; explanations English only.
- Business Brain: profit never calculated (BB-05, needs a costing decision); best sellers depend on
  sale lines; only "today" and "this week" in the chat; "How much did I sell yesterday?" still gets
  today's Round 2 summary (BB-06); Hindi / Telugu wording unreviewed.
- Security limits (documented, never call the app production-secure): local HTTP, in-memory
  lockout, no MFA, no global login rate limit, containers as root (L10), no CI (L9).
- Supplier payments after a purchase: not a feature (FIN-07, Deferred).

## 7. Pending verification

The complete list, with status, method, evidence and dependencies, is
`docs/round-3/ROUND_3_FINAL_VERIFICATION_CHECKLIST.md` (79 items). Do not copy it elsewhere; update
it there after every phase. Approval is never manual verification: only a real browser, device,
Docker or native-speaker check moves an item to Verified.

Status counts (79 items): Pending 35, Partially Verified 27, Verified 10, Deferred 4, Blocked 2, In
Progress 1.

Main groups still open: browser checks (GV-01, GV-03, GV-04, SS-02, UI-14; MEM-02 and BB-02
partial), real device and voice (GV-05, BB-04, MEM-04, UI-04, UI-10, UI-11, ENV-02; UI-12 / UI-13
blocked), native-language review (GV-02, BB-03, MEM-03, UI-09, LANG-01), Docker / deployment
(ENV-01, ENV-03, ENV-04), Sunday UI (UI-01 to UI-03, UI-05 to UI-08, SS-03, MEM-06), final regression
and Git (ENV-05, ENV-07, ENV-08, ENV-11; ENV-06 in progress), approval (SS-04 only), decision BB-06
(BB-05 deferred), FIN-12 anomaly. Approved: Module 1, Module 4, D-01, Guided Voice (GV-13), Memory
(MEM-05), Business Brain.

## 8. Local data and test shops (no passwords or secrets here)

- Local database: `backend/data/dukaansaathi.db` (migrated to 0013). Backups in `backend/data/`:
  `dukaansaathi-backup-before-0006.db`, `dukaansaathi-backup-before-0013.db`,
  `docker-dukaansaathi-backup-before-0005.db`, `docker-snapshot-before-0005.json`.
- Shop 1 "My Shop": no business records (QA report section 7).
- Shop 2 "Test Kirana", owner username `testowner1` (the user typed the password; it is not
  recorded anywhere and must never be). Contains the QA records listed in the QA report section 7
  plus test payments #8 and #9 from the D-01 browser check. **Do not alter these records.**
- `.env` (not committed) uses Sarvam providers; never print the key. `backend/scripts/evaluate_llm.py` and
  `evaluate_voice.py` make live Sarvam calls: run them only with the user's go-ahead
  (`evaluate_voice.py` also needs `--confirm-retention`).
- Automated tests never touch this database: they use temporary SQLite files (`tests/conftest.py`).
- QA evidence (do not modify): `../DukaanSaathi-QA-2026-12-11/QA_Evidence_Report.md`,
  `execution_log.md`, `screenshots/`.

## 9. User-approved decisions to keep

- Hard rules in `CLAUDE.md` (LLM only proposes; ledger writes only after confirmation, idempotent;
  integer paise; append-only with reversal rows; exact customer identification; cash or UPI never
  assumed (D-01); "cash collected", never "cash in hand"; no profit figure from purchases).
- Round 3 decisions (progress log "Approved decisions (2026-12-10)"): STOCK_INSUFFICIENT for tracked
  products; quantities in integer thousandths; purchases paid / partial / unpaid without supplier
  accounts; scrypt passwords; separate `pending_purchases` / `pending_expenses` tables, never change
  Round 2 `pending_actions`; login always required; lockout counts only failures; login gate 4 / 64 /
  503 `LOGIN_BUSY`; Sarvam model allowlist.
- Day 2: D-01, Guided Voice, Shop-specific Memory and Business Brain approved (2026-12-11); SmartStock
  backend approved (2026-12-12). Conflicting product aliases are rejected in the chat and the API, and product names may not
  be another product's alias (inactive products included). Profit stays uncalculated until a costing
  method is approved. Frontend / dashboard work is reserved for the teammate on Sunday.

## 10. Tomorrow (Saturday 12 December 2026): prioritised for a 3–4 hour window

Before anything: read this file and the checklist; no implementation unless the user asks. Keep the
standing restrictions (no commit / push / reset / branch switch; QA files and Test Kirana's existing
records untouched; the user types every password).

| # | Time | Task | Items | Needs |
|---|---|---|---|---|
| 1 | 15 min | **Baseline**: start the dev servers; re-run the full backend (background, ~5.5 min) and `npm test; npm run lint; npx tsc -b; npm run build`; confirm 2999 / 216 | ENV-06 | — |
| 2 | 45 min | **SmartStock check, then approval**: compare `/api/smartstock/overview` and one product's detail with Test Kirana's stock and sale lines in the browser; then ask the user to approve SmartStock | SS-02, SS-04 | User signs in; user decision |
| 3 | 60 min | **Browser pass** (typed): Guided Voice three-way wording in English, Hindi and Telugu; the Memory sale-in-progress case; the remaining Module 1–3 cards | GV-01, GV-03, GV-04, MEM-02, UI-14 | User signs in; financial writes only with explicit approval |
| 4 | 30 min | **FIN-12**: run the frontend suite repeatedly (for example 10 times, plus the Module 3 test files alone) and record every result; never call it a false alarm without evidence | FIN-12 | — |
| 5 | 45 min | **Docker**: back up the volume's database first, apply 0006–0013, create the owner with `scripts/manage_users.py`, sign in, one read-only check | ENV-01 | User approval before any migration; user types the password |
| 6 | 15–30 min, if time | **Device / voice**: microphone phrases and spoken replies (Saaras / Bulbul), phone over the LAN | GV-05, BB-04, MEM-04, ENV-02 | User's microphone / phone; Sarvam key |
| 7 | 10 min | **Native review handover**: send the Hindi / Telugu strings list to the reviewer | GV-02, BB-03, MEM-03, LANG-01, UI-09 | A native speaker |
| 8 | 10 min | **Decisions to ask**: BB-06 ("yesterday" question); BB-05 stays deferred unless a costing method is chosen; observations O3 (purchase flow re-asks amounts) and O5 (UPI sales label) from the browser report | BB-06, BB-05 | User decision |
| 9 | 10 min | **Close the day**: update the checklist, this handoff and the progress log with exact results | ENV-06 | — |

**First task tomorrow:** step 1 (baseline re-run), then step 2: verify SmartStock in the browser and
ask for its approval (SS-04, the only open phase approval).

Sunday 13 December (with the teammate), not tomorrow: frontend integration (section 11: UI-01 to
UI-03, SS-03, MEM-06, UI-05 to UI-08), then the final end-to-end regression (ENV-05), Git review
(ENV-07), the single commit and push (ENV-08) and the demo rehearsal (ENV-11).

## 11. Sunday frontend integration (teammate)

- UI-01 Product management screen (D-04): list / create / edit products, thresholds, opening stock,
  using the existing endpoints: `GET/POST /api/products`, `GET/PATCH /api/products/{id}`,
  `GET /api/products/{id}/movements`, `GET /api/products/low-stock`, `POST /api/products/{id}/aliases`,
  `POST /api/inventory/adjustments` (+ `/preview`), movement reversal under `/api/inventory/movements/{id}/reversal`.
- UI-02 / SS-03 SmartStock: `GET /api/smartstock/overview` and `/api/smartstock/products/{id}`
  (fields and examples in `docs/architecture.md`, "Day 2, Phase 2: SmartStock").
- UI-03 Business Brain: `GET /api/business-brain/summary?period=day|week` and `/best-sellers`
  (`docs/architecture.md`, "Day 2, Phase 3: Business Brain"). Show profit as "cannot be calculated"
  with the returned reasons; never compute money in the UI.
- Rules for the UI: show backend figures as they are; integer paise; no default payment method; all
  strings in `frontend/src/i18n/strings.ts` (Hindi / Telugu need native review); every new screen
  needs Vitest tests; run `npm test; npm run lint; npx tsc -b; npm run build`.
- MEM-06 Memory: `GET /api/memory` (session shop's product and customer aliases); memory proposals are
  confirmed by a typed "yes" today, an optional Yes / No card is UI work.
- Chat result cards: `AssistantResultCard.tsx` draws any unknown `result.type` as the daily summary and
  throws, so Business Brain and the memory list send no `result` today. To add a card, add the frontend
  branch first, then send the result; `backend/tests/test_chat_result_types.py` enforces this.
