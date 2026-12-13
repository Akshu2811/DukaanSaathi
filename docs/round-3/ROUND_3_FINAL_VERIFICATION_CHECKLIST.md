# DukaanSaathi Round 3: final verification checklist

The single source of truth for outstanding Round 3 verification, integration, manual testing and
release work. Created 2026-12-11 (Day 2, Phase 2). Update it after every phase (Business Brain,
Sunday frontend integration, final release).

Sources checked for this version: `docs/round-3/DukaanSaathi_Round_3_Progress.md`,
`docs/architecture.md`, the QA Evidence Report and execution log
(`../DukaanSaathi-QA-2026-12-11/QA_Evidence_Report.md`, `execution_log.md`, left unchanged), the
Guided Voice reports (progress log, "Day 2, Phase 1" and its three corrections), the Module 1–4
reports, the technical question bank, `backend/app/core/config.py` and `auth/throttle.py`.

## Status legend

| Status | Meaning |
|---|---|
| Pending | Not yet checked in the way the item requires. |
| In Progress | Being worked on now. |
| Blocked | Cannot be done until a named dependency is resolved. |
| Partially Verified | Some evidence exists (usually automated tests, or a partial manual check), but the required manual, browser, device or native-language check has not been done. |
| Verified | Checked in the way the item requires, with the evidence named. |
| Deferred | A planned feature or fix that is deliberately out of scope for Round 3 so far; not a passed check. |

Rules: implemented code is not "Verified"; a passing unit test never replaces a required browser,
device or native-language check; planned features (P) and defects (D) are kept apart in the Type
column; no evidence is invented. "Owner" is left as "—" where it was never assigned. "Teammate"
is the frontend teammate working on Sunday 13 December 2026.

## Day 2 phase status (as of 2026-12-11, end of session)

| # | Phase | State | Evidence | Still open |
|---|---|---|---|---|
| 1 | D-01 payment-method safety correction | Implemented; automated tests passed; browser verified (Payment form, payments #8 and #9); **completed and approved by the user 2026-12-11** (the user's end-of-day checkpoint instruction, 2026-12-11: "Phases 1–3: completed/approved.") | FIN-01; progress log "Day 2, Phase 1: QA defect D-01" | LANG-01 (its hi / te message) |
| 2 | Guided Voice (D-03, D-09, expense corrections, three-way clarification) | Implemented; automated tests passed; partial English browser check (two-way wording only); **completed and approved by the user 2026-12-11** (GV-13) | GV-06 to GV-13; progress log "Day 2, Phase 1" + 3 corrections | GV-01 to GV-05 (manual checks; approval is not verification) |
| 3 | Shop-specific Memory | Implemented 2026-12-11 (plan approved 2026-12-11); automated tests passed; English browser check passed (MEM-02 partial); **approved by the user 2026-12-11** (MEM-05) | MEM-01, MEM-02; progress log "Day 2: Shop-specific Memory MVP"; `docs/round-3/browser-check-2026-12-11/` | MEM-02 (sale-in-progress case), MEM-03, MEM-04, MEM-06 |
| 4 | SmartStock intelligence | Backend implemented; automated tests passed; figures recomputed independently; **approved by the user 2026-12-12** (SS-04) | SS-01, SS-02; `docs/round-3/smartstock-check-2026-12-12/` | SS-02 (real-shop sales), SS-03 (no screen yet) |
| 5 | Business Brain backend | Implemented; automated tests passed; **approved by the user 2026-12-11** | BB-01; progress log "Day 2, Phase 3" | BB-02 to BB-04, BB-06; BB-05 deferred |
| 6 | Final regression, documentation and verification | In progress: automated suites green and docs current; no final browser / device / Docker regression | ENV-06; latest suites in the handoff | ENV-01 to ENV-05, ENV-07, ENV-08, ENV-11 |

Not all six phases are complete: phase 3 is approved but still has manual checks open (MEM-02 to MEM-04), and phase 6 is open.

## Verification levels by area

Yes = done with evidence; Partial = some of it; No = not done; N/A = does not apply.

| Area | Implemented | Automated tests passed | Browser verified | Real-device verified | Native-language reviewed |
|---|---|---|---|---|---|
| Round 2 core (customers, sales, repayments, reports, chat) | Yes | Yes | Partial (QA run, Chrome) | No | No |
| Modules 1–3 (products, stock, purchases, expenses, finances) | Yes | Yes | Partial (QA run; no product screen, D-04) | No | No |
| Module 4 (sign-in, sessions, isolation, audit) | Yes | Yes | Partial (AUTH-02/04/07/09 verified) | No | No |
| D-01 payment method | Yes | Yes | Yes (Payment form) | No | No |
| Guided Voice | Yes | Yes | Partial (English, earlier wording) | No | No |
| Shop-specific Memory | Yes (API + chat; no UI) | Yes | No | No | No |
| SmartStock | Yes (API only) | Yes | Partial (isolated test shop, 2026-12-12) | No | N/A (English explanations only) |
| Business Brain | Yes (API + chat) | Yes | No | No | No |
| Voice (Saaras STT, Bulbul TTS) | Yes | Yes (canned HTTP) | Partial (endpoint 200; audibility blocked) | No | No |
| Docker / LAN / production config | Partial (files exist) | N/A | N/A | No | N/A |
| Sunday UI (products, SmartStock, Business Brain) | No | No | No | No | No |

"Pending", "Blocked" and "Deferred" for each item are in the Status column of the tables below.

## 1. Guided Voice

| ID | Description | Type | Status | Verification method | Evidence / reference | Owner | Dependencies | Notes |
|---|---|---|---|---|---|---|---|---|
| GV-01 | Browser check of the final three-way clarification wording (sale, repayment or expense), English | Check | Pending | Browser, typed chat | Progress log "Clarification wording correction" (automated only) | — | Running dev servers | The only browser check used the first two-way wording |
| GV-02 | Native-speaker review of the Guided Voice Hindi and Telugu replies and words | Check | Pending | Native speaker | Progress log "Day 2, Phase 1" limitations | — | A native speaker | Covers clarification, correction hint, D-09 words |
| GV-03 | Hindi browser check of the clarification and expense flows | Check | Pending | Browser | — | — | GV-01 | |
| GV-04 | Telugu browser check of the clarification and expense flows | Check | Pending | Browser | — | — | GV-01 | |
| GV-05 | Microphone / STT flow for the corrected phrases (D-03, D-09, "spent 200 on transport") | Check | Pending | Real microphone, Saaras | — | — | Sarvam key, ZDR-01 | Fixes act on the transcript; STT of these phrases untested |
| GV-06 | The original amount is kept through the clarification | Check | Partially Verified | Automated + browser | `test_an_unclear_answer_is_asked_again_and_the_details_are_kept`, `test_a_sale_from_the_question_needs_its_details_and_saves_once`; browser 2026-12-11 (two-way wording): "expense" asked "Was the ₹200 paid in cash or by UPI?" | — | GV-01 | Sale and repayment paths automated only |
| GV-07 | The sale, repayment and expense answers continue the right flow | Check | Partially Verified | Automated + browser | `test_answering_sale_…`, `test_answering_repayment_…`, `test_answering_expense_…` (en / hi / te) | — | GV-01 | |
| GV-08 | Unclear-answer retry limit (three questions, then start over) | Check | Partially Verified | Automated + browser | `test_after_two_unclear_answers_the_question_is_dropped` | — | GV-01 | |
| GV-09 | Cancellation at every stage and explicit confirmation | Check | Partially Verified | Automated + browser | `test_cancel_at_any_stage_saves_nothing` (7 stages × 3 languages); browser 2026-12-11: "cancel" → "Cancelled. Nothing was saved." | — | GV-01 | |
| GV-10 | No financial write without confirmation in Guided Voice flows | Check | Partially Verified | Automated + database counts | All Guided Voice chat tests assert rows; browser 2026-12-11: transactions 9 / expenses 1 before and after | — | — | |
| GV-11 | D-03 fix ("Paid 200 for transport" is asked about) | Defect fix | Partially Verified | Automated + browser | 146 Guided Voice tests; browser (two-way wording) | — | GV-01 | QA CHAT-12 failed before the fix |
| GV-12 | D-09 fix (Telugu "ఎలక్ట్రిసిటీ బిల్" = electricity) | Defect fix | Partially Verified | Automated + spoken Telugu | `test_d09_*` tests | — | GV-05 | QA VOICE-06 found it; not re-spoken |
| GV-13 | Formal approval of Guided Voice and its two Module 3 rule changes (category words start an expense when the shop paid; expense previews accept corrections) | Governance | Verified | User approval | Phase 2 (Guided Voice, including these rule changes) recorded as approved from the user's end-of-day checkpoint instruction, 2026-12-11: "Phases 1–3: completed/approved." Rule changes: progress log "Intended rule changes (please review)" | User | — | Approval only: GV-01 to GV-05 stay open |

## 2. Authentication and security

| ID | Description | Type | Status | Verification method | Evidence / reference | Owner | Dependencies | Notes |
|---|---|---|---|---|---|---|---|---|
| AUTH-01 | Five failed logins lock the username for 15 minutes (`auth_lockout_minutes = 15`) | Check | Partially Verified | Automated + browser | `tests/test_auth.py`, `auth/throttle.py`; QA §5: not tested (approval covered one wrong attempt) | — | Approval for 5 wrong attempts | |
| AUTH-02 | Wrong password: generic error, one failure counted, audited | Check | Verified | Browser | QA AUTH-04 (Pass) | — | — | |
| AUTH-03 | A second shop's owner signs in and sees none of the first shop's data | Check | Partially Verified | Browser, two owners | QA AUTH-07 (API 403 `SHOP_ACCESS_DENIED`); `test_shop_isolation.py`, `test_authorization.py` | — | An owner for shop 1 | QA §5: no second owner to sign in as |
| AUTH-04 | A different `X-Shop-Id` is refused | Check | Verified | Browser fetch | QA AUTH-07 (Pass) | — | — | |
| AUTH-05 | Concurrent logins: at most 4 password checks, 64 waiting, then 503 `LOGIN_BUSY` | Check | Partially Verified | Automated; load test | `tests/test_login_gate.py` | — | — | QA §5: covered by automated tests only |
| AUTH-06 | Production cookie security and HTTPS (`APP_ENV=production` refuses without `AUTH_COOKIE_SECURE=true` and https origins) | Check | Partially Verified | Automated + deployment | `test_config_and_db.py` | — | ENV-03 | No deployment exists |
| AUTH-07 | Sign out revokes the session | Check | Verified | Browser + DB | QA AUTH-08 (screenshot 040, 0 active sessions) | — | — | |
| AUTH-08 | Session ends after 12 hours (`auth_session_hours = 12`) | Check | Partially Verified | Automated + browser | `tests/test_auth.py` (clock fixture) | — | — | Not waited out in a browser |
| AUTH-09 | Session survives a page reload; cookie is HttpOnly | Check | Verified | Browser | QA SES-01, AUTH-06 | — | — | |
| AUTH-10 | Shop creation by script and duplicate shop-name protection (0013) | Check | Partially Verified | Automated + script | `test_migration_0013.py`, manage_users tests; shop 2 "Test Kirana" created by the owner with the script | — | — | Duplicate-name refusal not tried by hand |

## 3. Financial and inventory integrity

| ID | Description | Type | Status | Verification method | Evidence / reference | Owner | Dependencies | Notes |
|---|---|---|---|---|---|---|---|---|
| FIN-01 | D-01: payment method required everywhere | Defect fix | Verified | Automated + browser | Progress log "Manual browser check of the Payment form: PASSED on 2026-12-11"; payments #8 / #9 in Test Kirana | — | — | Native review of its hi/te message is LANG-01 |
| FIN-02 | Sale reversal (append-only) | Check | Verified | Browser | QA REV-01 | — | — | |
| FIN-03 | Purchase reversal takes the stock back out | Check | Partially Verified | Automated + browser | `test_purchases.py`; QA §5: not tested | — | — | |
| FIN-04 | Expense reversal | Check | Partially Verified | Automated + browser | `test_expenses.py`; QA §5: not tested | — | — | |
| FIN-05 | Unpaid and UPI purchases | Check | Partially Verified | Automated + browser | `test_purchases.py`; QA PUR-02 (partial cash) passed; QA §5: unpaid / UPI not tested | — | — | |
| FIN-06 | Stock adjustments, movement history and `STOCK_INSUFFICIENT` | Check | Partially Verified | Automated + browser | `test_inventory.py`, `test_sale_lines.py`; QA §5: not tested | — | UI-01 for a screen | |
| FIN-07 | Supplier payments made after the original purchase | Planned feature | Deferred | — | Architecture: "later supplier payments are not tracked"; progress log Module 2 / 3 "out of scope" | — | A design decision | Not a defect; not built |
| FIN-08 | Supplier outstanding (as recorded at purchase time) and its reporting | Check | Partially Verified | Automated + browser | `owed_to_suppliers_paise` in `/api/reports/finances` (as recorded at purchase time); QA FIN-01, PUR-02 (₹380 unpaid) | — | FIN-07 | Only the amount unpaid at purchase time exists |
| FIN-09 | Duplicate confirmation and idempotency | Check | Partially Verified | Automated + browser | QA SALE-07, API-04, CHAT-10, PUR-02 (confirm ×2), VOICE-03/04; automated for expenses and reversals | — | — | Expense double confirm not tried by hand |
| FIN-10 | Repayment above the balance is refused | Check | Verified | Browser | QA PAY-02 | — | — | |
| FIN-11 | No unintended change to historical financial records | Check | Partially Verified | Automated (append-only triggers) + DB review | `test_migrations.py`, `test_migration_0006.py` … `test_migration_0013.py`; QA end-state table | — | ENV-07 | Re-check counts at release |
| FIN-12 | Module 3 frontend test anomaly (one run: 1 failed, name lost) | Defect (investigation) | Pending | Investigation | Progress log "Module 3 frontend anomaly (carried forward): still unresolved" | — | — | UNRESOLVED; likely a per-test timeout under load, not proven |
| FIN-13 | Out-of-range input answered a plain-text 500: oversized ids, extreme dates, broken Unicode, NaN, and numbers of more than 20 digits or names over 100 characters in the chat | Defect fix | Partially Verified | Automated + API | Fixed 2026-12-12/13: `core/limits.py`, `core/errors.py`, `_identify_request`; `tests/test_error_responses.py` (75 of 88 fail on the old code, all pass now); every-route probe: no 500 left | — | — | Not tried by hand on signed-in screens |
| FIN-14 | A malformed login request got its password repeated in the 422 reply (FastAPI `input`) | Defect fix | Verified | Automated + API | Fixed 2026-12-12/13: errors copy only `loc`, `type`, `msg`; 11 malformed logins tested; live check on the dev servers 2026-12-13 | — | — | Applies to every route |
| FIN-15 | The chat accepted quantities of 0 or above 1,000,000 units for products without stock tracking; repeated huge sales made Business Brain answer 500 | Defect fix | Partially Verified | Automated | Fixed 2026-12-13: `require_quantity_in_range` in `plan_lines` (preview and confirmation); `tests/test_chat_quantity_limit.py` (38 tests, 30 fail without the check) | — | — | Not tried in a browser; new Hindi / Telugu replies need LANG-01 |

## 4. SmartStock and later phases

| ID | Description | Type | Status | Verification method | Evidence / reference | Owner | Dependencies | Notes |
|---|---|---|---|---|---|---|---|---|
| SS-01 | SmartStock API (`/api/smartstock/overview`, `/api/smartstock/products/{id}`) | Planned feature | Partially Verified | Automated | `tests/test_smartstock.py` 36 passed (incl. reversed / pending / partly reversed cases; mutation check); full backend 2770 passed in 262.33s (2026-12-11); progress log "Day 2, Phase 2" | — | SS-02 | Automated only; no manual or browser check |
| SS-02 | SmartStock figures checked against a real shop's recorded data in a browser or API client | Check | Partially Verified | Manual API / browser | 2026-12-12 (`docs/round-3/smartstock-check-2026-12-12/`): isolated test shop in the browser, 10 products, 0 mismatches with an independent recomputation, sale and reversal done on screen; copy of Test Kirana, 2 products, 0 mismatches (not in a browser) | — | Products with sale lines | Open: a real shop's own sales. Test Kirana has no sale lines and 2 days of stock history |
| SS-04 | Formal approval of SmartStock | Governance | Verified | User approval | Approved by the user 2026-12-12 for the **backend implementation**, on the evidence in `docs/round-3/smartstock-check-2026-12-12/` | User | — | Calculation logic verified by independent recalculation and browser testing on a temporary shop; sale confirmation and reversal verified; the copy of Test Kirana correctly reports insufficient history. Still pending: real-shop sales (SS-02) and a SmartStock screen, which does not exist yet (SS-03) |
| SS-03 | SmartStock in the Sunday UI | Planned feature | Pending | Browser | — | Teammate | UI-02 | |
| PL-01 | Monthly Profit & Loss ("My Business Performance": `GET /api/business-performance/monthly`, dashboard section) | Planned feature | Partially Verified | Automated + browser | `tests/test_business_performance.py` 29 passed, `test_seed_demo.py` extended; full backend 3194 tests, exit 0 (2026-12-13); frontend 271 passed (28 files), lint / build clean; browser check 2026-12-13 on a throwaway database seeded by `scripts/seed_demo.py` (desktop and 375 px, month switching, loss month explained) | — | PL-03 | English only; not checked on a real shop's data |
| PL-02 | Native-speaker review of the Hindi, Telugu and Kannada "My Business Performance" strings | Check | Pending | Native review | `frontend/src/i18n/strings.ts`, `kn.ts` (`perf`) | Native speakers | PL-01 | |
| PL-03 | Approval of the costing method (weighted average cost of stock on hand; profit hidden when any cost is unknown) and whether Business Brain's profit refusal should follow it | Governance | Pending | User approval | `docs/architecture.md` "Monthly Profit & Loss" | User | PL-01 | Business Brain still says profit is not calculated |
| BB-01 | Business Brain backend (`/api/business-brain/summary`, `/best-sellers`, chat questions en / hi / te) | Planned feature | Partially Verified | Automated | Implemented; `tests/test_business_brain.py` 66 passed; full backend 2836 passed in 380.43s (0:06:20), 0 failed, 0 skipped (2026-12-11); progress log "Day 2, Phase 3". Changed 2026-12-11: chat answers send no `result` (the frozen frontend's card threw on it); `test_business_brain.py` 67 + `test_chat_result_types.py` 15 passed; full backend 2999 passed in 321.44s | — | BB-02, BB-03, BB-04 | Implemented + automated tests passed; no manual, browser, voice or native check |
| BB-02 | Business Brain figures checked against a real shop's data (API client or browser) | Check | Partially Verified | Manual API / browser | Browser 2026-12-11 (`docs/round-3/browser-check-2026-12-11/`, typed English, Test Kirana): week sales (₹1,250; cash ₹450, UPI ₹200, udhaar ₹600), expenses (₹500), customers owe (₹380, 2 customers) and the profit refusal all equal `GET /api/business-brain/summary?period=week`; answers are plain text with no broken card; unsupported period explained | — | BB-01 | Checked on Test Kirana's QA data, not a real shop's |
| BB-03 | Native-speaker review of the Business Brain Hindi and Telugu replies and question words | Check | Pending | Native speaker | `locales/hi.py`, `te.py` (`brain_*`), `nlu/lexicon.py` Business Brain words | — | A native speaker | Native-language review pending |
| BB-04 | Spoken Business Brain questions (Saaras) and spoken answers (Bulbul) | Check | Pending | Real microphone + speaker | — | — | ZDR-01, Sarvam key | Uses the existing voice path; not tried by voice |
| BB-05 | Profit figure (needs an approved cost-of-goods method and costed opening stock) | Planned feature | Deferred | Decision + automated | `profit.available` is always false with reasons (`test_profit_is_never_guessed_from_purchases`, `test_profit_lists_what_is_missing`) | User | Costing decision | Deliberately not calculated |
| BB-06 | "How much did I sell yesterday?" still gets today's Round 2 summary | Known issue | Pending | User decision | Progress log "Day 2, Phase 3" known issues | User | — | Round 2 behaviour kept; changing it needs approval |
| MEM-01 | Shop-specific Memory MVP (product aliases learned in the chat on a yes, "What do you remember?", forget on a yes, `GET /api/memory`) | Planned feature | Partially Verified | Automated | Implemented 2026-12-11; `tests/test_memory.py` 147 passed; full backend 2983 passed in 315.74s (0:05:15), 0 failed, 0 skipped; after the Business Brain card fix 2999 passed in 321.44s (2026-12-11, completion pass: product names may not be another product's alias, chat memory list sends no result card); progress log "Day 2: Shop-specific Memory MVP" | — | MEM-02 to MEM-05 | Implemented + automated tests passed; no browser, voice or native check |
| MEM-02 | Browser check of the memory chat (teach, "What do you remember?", forget; typed yes / no; a sale in progress kept), English | Check | Partially Verified | Browser, typed chat | Browser 2026-12-11 (`docs/round-3/browser-check-2026-12-11/`, typed English, Test Kirana): list, teach + yes (saved, audit #27), no (nothing saved), refusals for another product's name / alias and a command word, alias used in stock / sale / purchase previews (cancelled, no financial row), forget + yes (audit #28 `product.alias_removed`), alias gone afterwards, `GET /api/memory` own shop only and 403 for shop 1. All passed. Not done in the browser: a memory question during an open sale; another shop's aliases with real data (shop 1 has none and no account) | — | Running dev servers | Remaining: sale-in-progress case in the browser |
| MEM-03 | Native-speaker review of the memory Hindi and Telugu replies and words (matlab / मतलब, అంటే, भूल जाओ, మర్చిపో, याद / గుర్తు) | Check | Pending | Native speaker | `locales/hi.py`, `te.py` (`MEMORY_*`, `memory_*`, `forget*`), `nlu/lexicon.py` memory words | — | A native speaker | Part of LANG-01 |
| MEM-04 | Spoken memory phrases through Saaras ("noodles means Maggi", "forget noodles") and a spoken yes | Check | Pending | Real microphone | — | — | ZDR-01, Sarvam key | Acts on the transcript; STT of these phrases untested |
| MEM-05 | Formal approval of the Shop-specific Memory MVP | Governance | Verified | User approval | The user answered "Approve Memory" on 2026-12-11, after the final report and the browser check (`docs/round-3/browser-check-2026-12-11/`) | User | — | Approval only: MEM-02 (partial), MEM-03 and MEM-04 stay open; approval is not manual verification |
| MEM-06 | Memory in the Sunday UI (a memory list from `GET /api/memory`; optional Yes / No card for memory proposals) | Planned feature | Pending | Browser | — | Teammate | UI-01 | Backend ready; frontend unchanged on purpose |

## 5. Frontend and usability

| ID | Description | Type | Status | Verification method | Evidence / reference | Owner | Dependencies | Notes |
|---|---|---|---|---|---|---|---|---|
| UI-01 | Product management UI (D-04) | Planned feature | Pending | Browser | QA D-04, PROD-01 | Teammate (Sunday) | — | Products are API-only today |
| UI-02 | SmartStock UI integration | Planned feature | Pending | Browser | — | Teammate (Sunday) | SS-01 | |
| UI-03 | Business Brain UI integration | Planned feature | Pending | Browser | API in `docs/architecture.md` "Day 2, Phase 3" | Teammate (Sunday) | BB-01 | Backend built 2026-12-11; was Blocked on it |
| UI-04 | D-02: composer and mic below the fold on a phone | Defect | Pending | Real phone | QA D-02, MOB-03 | — | ENV-02 | Not fixed |
| UI-05 | D-05: canonical names keep typed casing | Defect | Pending | Browser | QA D-05, CUS-05 | — | — | Not fixed |
| UI-06 | D-06: Walk-in checkbox name "on"; 21 px links | Defect | Pending | Accessibility tree | QA D-06, A11Y-01, MOB-04 | — | — | Not fixed |
| UI-07 | D-07: customer chips stay English in hi / te | Defect | Pending | Browser | QA D-07 | — | — | Not fixed |
| UI-08 | D-08: schema errors used FastAPI's `{"detail": …}` | Defect fix | Verified | API | Fixed 2026-12-12/13: every error is `{"error": {code, message, details}}`, API docs included; `tests/test_error_responses.py`; live check 2026-12-13 | — | — | Architecture: "Error replies and input limits" |
| UI-09 | D-09: Telugu expense-category wording in replies | Check | Pending | Native speaker + browser | QA D-09; GV-12 | — | GV-02 | Recognition fixed (GV-12); wording unreviewed |
| UI-10 | Real-device microphone: permission denied, 28 s limit | Check | Pending | Real device | QA §5 | — | ENV-02 | |
| UI-11 | Voice playback and interruption | Check | Pending | Real device | QA §5 | — | — | |
| UI-12 | TTS audibility | Check | Blocked | A person listening | QA §5 (only HTTP 200 seen) | — | A listener on a device | |
| UI-13 | Mobile-first responsive behaviour on a real phone | Check | Blocked | Real phone | QA MOB-01 (resize refused); MOB-02 (390 px iframe: no overflow) | — | ENV-02 | |
| UI-14 | Browser checks of the Module 1–3 screens and chat cards (stock card, Purchases, Expenses, "Money in and out", purchase and expense cards) | Check | Partially Verified | Browser | QA PUR-01/02, EXP-01/02, CHAT-11/13, VOICE-05 | — | — | Stock card and some cards not separately recorded |
| UI-15 | Chat alias learning and chat customer registration | Check | Partially Verified | Automated + browser | `test_assistant_aliases.py`, `test_assistant_registration.py`; QA §5: not tested | — | — | |
| UI-16 | Frontend handoff: verified API reference, readiness, risks, build order | Documentation | Verified | Code + API calls on a throwaway database | `API_REFERENCE.md`, `FRONTEND_HANDOFF.md` (2026-12-13): 67 endpoints from the live schema, 65 example bodies parsed, every link checked | — | ENV-08 (the teammate needs the pushed code) | Read-only assessment |
| UI-17 | 32 error codes have no Hindi or Telugu message (English is shown); the recent lists in Purchases and Expenses and the product picker in Purchases show nothing when loading fails | Defect | Pending | Browser | Code comparison 2026-12-13; `FRONTEND_HANDOFF.md` section 4 | Teammate | — | Found by the handoff assessment |
| UI-18 | Undo buttons for purchases and expenses (the API exists) | Planned feature | Pending | Browser | `FRONTEND_HANDOFF.md` section 7 | Teammate | — | |
| UI-19 | The products of a saved sale cannot be read back through the API, and the undo preview does not mention returning stock | Planned feature | Pending | User decision | `FRONTEND_HANDOFF.md` G1, G2; checked on a throwaway database 2026-12-13 | User | — | Limits a sale details page; blocks nothing else |
| LANG-01 | Native-speaker review of all Hindi and Telugu UI strings and replies (Modules 1–4, D-01 message, `LOGIN_BUSY`, Guided Voice) | Check | Pending | Native speaker | Progress log combined checklist | — | A native speaker | |

## 6. Environment and release

| ID | Description | Type | Status | Verification method | Evidence / reference | Owner | Dependencies | Notes |
|---|---|---|---|---|---|---|---|---|
| ENV-01 | Docker: back up the volume's database, apply 0006–0013, create the owner with the script, test | Check | Pending | Docker | Progress log Module 4 combined checklist; M4-1 (Dockerfile copies the script, Docker not run) | — | — | |
| ENV-02 | Phone over the LAN through the Vite proxy (sign in, save a sale) | Check | Pending | Real phone | Progress log Module 4 checklist | — | — | |
| ENV-03 | Production / deployment configuration | Check | Pending | Deployment | QA §5 | — | — | Never call the app production-secure |
| ENV-04 | Cross-browser checks (only Chrome so far) | Check | Pending | Browsers | QA §5 | — | — | |
| ENV-05 | Final end-to-end regression after the Sunday frontend integration | Check | Pending | Browser + suites | — | — | UI-01, UI-02, UI-03 | |
| ENV-06 | Documentation and PDF consistency | Check | In Progress | Doc checker + PDF render | Checker run each phase | — | — | Run again at release |
| ENV-07 | Final Git status review | Check | Pending | `git status`, diff review | — | — | ENV-05 | |
| ENV-11 | Demo readiness: demo script, demo data in a non-production shop, rehearsal of the voice and chat flows | Check | Pending | Rehearsal | — | User + teammate | ENV-05 | Never use Test Kirana's QA records as fake evidence |
| ENV-08 | Sunday-only final integration, commit and push (13 December 2026) | Release | Pending | Git | Approved decision: no commits until Sunday | User | ENV-05, ENV-07 | |
| ENV-09 | CI and browser end-to-end tests (L9) | Planned feature | Deferred | — | Progress log bug table L9 | — | — | |
| ENV-10 | Containers run as root; ports on all interfaces (L10) | Planned fix | Deferred | — | Progress log bug table L10 | — | — | |
| ZDR-01 | Sarvam written ZDR confirmation | Check | Verified | Written confirmation | Progress log "Module 4: final verification and Sarvam ZDR": RECEIVED, effective 9 December 2026 | User | — | Covers the listed models only; never claim app-wide ZDR |

## Business Brain at a glance (Day 2, Phase 3)

| Category | Items |
|---|---|
| Implemented | BB-01 (API and chat) |
| Automated tests passed | BB-01: 66 tests; full backend 2836 passed in 380.43s (0:06:20), 0 failed, 0 skipped |
| Partially verified | BB-01 (automated only); BB-02 (browser, Test Kirana data, 2026-12-11) |
| Manual / browser verification pending | BB-02 (a real shop's data), BB-04, UI-03 |
| Native-language review pending | BB-03 (also part of LANG-01) |
| Blocked or deferred | BB-05 (Deferred: profit needs a costing decision); BB-06 (Pending a decision) |

## Counts by status (this version)

| Status | Count |
|---|---|
| Pending | 37 |
| In Progress | 1 |
| Blocked | 2 |
| Partially Verified | 31 |
| Verified | 14 |
| Deferred | 4 |
| **Total** | **89** |

Counts are generated from the Status column of the tables above (one row per item). Supplier
payments after purchase are FIN-07 (Deferred); FIN-08 covers only the outstanding figure that exists.

## Discrepancies with older documents

1. The progress log's "Combined manual verification checklist (Modules 1–3 / 1–4)" lists the
   Sarvam ZDR confirmation as PENDING. It was received on 10 December 2026 (effective 9 December);
   the progress log itself marks those rows as history. Here: ZDR-01 Verified.
2. The QA Evidence Report lists D-01, D-03 and D-09 as open defects. D-01 was fixed and
   browser-verified; D-03 and D-09 were fixed with automated evidence and a partial English browser
   check only (FIN-01, GV-11, GV-12). The QA report is unchanged as the historical record.
3. "Supplier payments made after the original purchase" and "supplier payment reporting" were
   listed as checks to run, but no such feature exists: Modules 2 and 3 record them as out of scope.
   Here they are a Deferred planned feature (FIN-07), not a failed check.
4. The QA report lists sign-out as tested (AUTH-08, Pass); older progress-log checklists still list
   "sign out" among the browser checks to do. Here: AUTH-07 Verified; lockout and 12-hour expiry
   remain partially verified.
5. `README.md` still describes some Round 3 features as planned (Module 4 limitation); not yet
   updated.
6. The Day 2 plan in the progress log describes SmartStock as using "recorded sale lines"; the
   implementation counts the stock movements those sale lines made (same source, see the
   SmartStock section of `docs/architecture.md`).
7. UI-03 (Business Brain UI) was Blocked on the backend; the backend now exists, so it is Pending.

## Change history

| Date | Phase | Change |
|---|---|---|
| 2026-12-11 | Day 2, Phase 2 | Created from the sources listed at the top; SmartStock rows added after its implementation and test run. |
| 2026-12-11 | Day 2, Phase 2 | SS-01 evidence filled in after the full run (backend 2766 passed, frontend 216 passed, lint / tsc / build clean). Counts unchanged. |
| 2026-12-11 | SmartStock verification | Four reversed-sale regression cases added; Maggi stockout date recalculated (31 Dec 2026, correct). SS-01 stays Partially Verified (automated only); SS-02 / SS-03 stay Pending. Backend 2770 passed. Counts unchanged. |
| 2026-12-11 | Day 2, Phase 3 | Business Brain: BB-01 Partially Verified (implemented, automated tests passed); BB-02 to BB-04 and BB-06 added as Pending, BB-05 as Deferred; UI-03 Blocked → Pending. Counts: 72 items. |
| 2026-12-11 | Day 2, Phase 3 | Business Brain approved by the user. No status changed: approval is not manual verification (BB-01 stays Partially Verified; BB-02 to BB-04 Pending). Counts unchanged (72). |
| 2026-12-11 | Day 2 handoff | Coverage audited against the QA report sections 1, 4–7, Modules 3–4, D-01 and Day 2 phases: added SS-04 (SmartStock approval not recorded) and ENV-11 (demo readiness); MEM-01 marked NOT STARTED; added the Day 2 phase status and the verification-levels table. Counts: 74 items. |
| 2026-12-11 | Day 2, Shop-specific Memory | MEM-01 Pending → Partially Verified (implemented, automated tests passed; awaiting review); added MEM-02 to MEM-06 as Pending (browser, native review, voice, approval, Sunday UI). Phase table and verification levels updated. Counts: 79 items (Pending 39, Partially Verified 25). |
| 2026-12-11 | Day 2, Shop-specific Memory | User correction: conflicting product aliases (another product's name or alias, command words) are rejected, not warned about. MEM-01 evidence updated (113 tests; full backend 2949 passed). Counts unchanged (79). |
| 2026-12-11 | Day 2, Shop-specific Memory | User decision "Reject in API too": `POST /api/products/{id}/aliases` refuses conflicting aliases (409 `ALIAS_TAKEN` / `ALIAS_IS_PRODUCT_NAME`, 422 `ALIAS_RESERVED_WORD`). MEM-01 evidence updated (136 tests; full backend 2972 passed). Counts unchanged (79). |
| 2026-12-11 | Day 2, Shop-specific Memory (completion pass) | Product create / rename refuse another product's alias (409 `PRODUCT_NAME_IS_ALIAS`; inactive products reserve too); the chat memory list sends no `result` (the frozen frontend would draw it as a summary card). Whole Memory diff reviewed. MEM-01 evidence updated (147 tests; full backend 2983 passed). Manual checks still Pending. Counts unchanged (79). |
| 2026-12-11 | Business Brain chat card fix | Business Brain chat answers send no `result` (the frozen frontend's result card threw on `business_brain`, confirmed by a throwaway render test). New `tests/test_chat_result_types.py`. BB-01 and MEM-01 evidence updated (full backend 2999 passed). Browser checks still Pending. Counts unchanged (79). |
| 2026-12-11 | Browser check: Memory and Business Brain | MEM-02 and BB-02 Pending → Partially Verified (evidence `docs/round-3/browser-check-2026-12-11/`). All scenarios passed; A12 (other shop) partial; no defects; 5 observations recorded. Pending 39 → 37, Partially Verified 25 → 27; total 79. Memory and Business Brain not approved (MEM-05 pending). |
| 2026-12-11 | Shop-specific Memory approved | The user answered "Approve Memory". MEM-05 Pending → Verified (approval recorded). Phase 3 marked approved; MEM-02 (partial), MEM-03, MEM-04, MEM-06 still open. Pending 37 → 36, Verified 8 → 9; total 79. |
| 2026-12-11 | End-of-day checkpoint | The user recorded phases 1–3 as completed / approved: D-01 approval recorded in the phase table, GV-13 Pending → Verified (approval only). SmartStock stays not approved (SS-04 Pending). Business Brain approved (unchanged). Phase 6 in progress. Pending 36 → 35, Verified 9 → 10; total 79. No code, data or configuration changed. |
| 2026-12-12 | Baseline and SmartStock check | Baseline re-run: backend **2999 passed in 359.94s**, 0 failed, 0 skipped; frontend **216 passed (22 files)**, lint / tsc / build exit 0. SS-02 Pending → Partially Verified. SmartStock still not approved (SS-04). Added defects FIN-13 and FIN-14 (backend probe). Pending 35 → 36, Partially Verified 27 → 28; total 81. No application code changed. |
| 2026-12-13 | SmartStock approval and error handling | SS-04 Pending → Verified (backend approved 2026-12-12; SS-02 and SS-03 stay open). FIN-13 Pending → Partially Verified; FIN-14 and UI-08 (D-08) Pending → Verified. Pending 36 → 32, Partially Verified 28 → 29, Verified 10 → 13; total 81. backend **3087 passed in 502.53s**, 0 failed, 0 skipped (2999 + 88 new); frontend **223 passed (23 files)** (216 + 7 new), lint / tsc / build exit 0. |
| 2026-12-13 | Frontend handoff assessment | Added UI-16 (Verified) and UI-17 to UI-19 (Pending). Pending 32 → 35, Verified 13 → 14; total 85. No application code changed. Backend suite run again with a recorder: 3087 passed. |
| 2026-12-13 | Chat quantity limit | Added FIN-15 (Partially Verified). Partially Verified 29 → 30; total 86. backend **3125 passed in 408.26s**, 0 failed (3087 + 38 new); frontend **223 passed (23 files)**. No frontend file changed. |
| 2026-12-13 | Monthly Profit & Loss | Added PL-01 (Partially Verified: automated + browser on seeded demo data), PL-02 and PL-03 (Pending). Pending 35 → 37, Partially Verified 30 → 31; total 89. Backend 3194 tests, exit 0; frontend 271 passed (28 files), lint / build clean. |
