# DukaanSaathi: Historical Accuracy and Evidence Verification Audit

**Subject:** `docs/round-2/DukaanSaathi_Round_2_Complete_Technical_Documentation.md` and its PDF (68 pages), written on 8 December 2026.
**Follow-up:** the corrections in §11 were applied on 9 December 2026 (see §11).
**Audit date:** 8 December 2026.
**Repository state audited:** `main` at `9054c183ce9af5e8861f117f5562e60ca2e39d00`, with no tracked changes.
**What this audit changed:** it created this one file and nothing else. The documentation under review, the application code, the database and the Git history were not modified.

Times are given in IST (UTC+05:30) unless they are marked UTC. Session logs store UTC; Git shows IST.

---

## 1. Executive summary

**Result: ACCEPT WITH CORRECTIONS.**

The technical content of the documentation holds up. The checked claims about the architecture, APIs, database, NLU rules, provider safeguards and test results all match the source code and fresh test runs. The 30 endpoints, 7 tables, CHECK constraints, triggers, pool limits, LLM role restriction, upload limits and the open Bug 13 all match the code. Today's re-run gives the same test counts the documentation reports: 1,170 backend and 181 frontend tests passed.

The main Claude Code session log turned out to be a richer record than the documentation assumed. It contains every Git commit command and its output, every push, about 25 intermediate test-failure episodes, and the full text of each review. Against that record, the documentation has a set of specific historical errors and over-statements:

1. **Push history is said to be "only partly recoverable". It is fully recoverable.** The remote was empty at 09:36 IST on 30 Nov. The first nine commits all reached GitHub in one push at 15:38 IST on 30 Nov.
2. **`9054c18` was amended before it was pushed.** It was first committed as `fa4fcee`. The documentation doesn't mention this.
3. **Debugging history for P0–2C is said to be "not recoverable".** The intermediate test failures are in the record. This audit summarises them in §5.3; they were not reconstructed in full.
4. **Bug 16 is overstated.** No record shows the running app failing after the surname fix. The record only says the fix had not yet been checked in the container, because the backend image needed a rebuild.
5. **Bug 11's manual re-check is credited to Claude and to the wrong prompt.** It was done and reported by the developers (prompt #66), after they rebuilt the backend themselves.
6. **Several smaller errors:**
   - The documentation says 2E-1 got a "PASS WITH CONCERNS" verdict. It got "ready to accept".
   - The session end is given as 1 December. The last event was 30 Nov at 22:40 IST.
   - It counts 92 "user prompts". Only 45 were written by the developers.
   - It says there are about 650 test functions. There are 560.
   - It gives 825 as the 2D test count. That count was taken before the review fixes.
   - It says the backend suite takes about 15 minutes. Today's run took 110 s.
   - It says 2C started in a separate session. That session ran only 19 seconds.
   - It cites the prompt where each bug was approved for fixing, not where the bug was found.

No feature is described as implemented when it isn't. No API, table or test result was invented. Every error is in the historical narrative, and each can be fixed with a targeted edit. All corrections are listed in §11.

---

## 2. Evidence sources inspected

| # | Source | Access | How it was used |
|---|---|---|---|
| E1 | Git repository: `git log`, `git show --name-status`, `--stat`, `-S` pickaxe, author and committer dates, commit bodies | Full | Commits, files changed, dates, when strings first appeared |
| E2 | Current source code at `9054c18` (backend, frontend, migrations, Dockerfiles, `.env.example`) | Full | Line-level checks of technical claims |
| E3 | Repository documents: `CLAUDE.md`, `README.md`, `docs/architecture.md`, `docs/providers.md`, `docs/voice-evaluation.md` | Full | Recorded decisions, prices and evaluation results |
| E4 | Claude Code session `15c90b9a-f2ad-433e-bc38-0e48b565db9a` (main; 28 Nov 13:46:58 UTC to 30 Nov 17:10:28 UTC; 67 MB JSONL) | Full | Prompts, Claude's replies, tool commands and their outputs (commits, pushes, test runs, reviews) |
| E5 | Session `27703111-d349-41c4-a373-136c6c7d5219` (28 Nov, 5 entries) | Full | The original brief, interrupted twice |
| E6 | Session `544d5c0d-8fea-4f22-8021-7926e0c84f74` (29 Nov, 2 entries) | Full | The 2C brief, interrupted after 19 s |
| E7 | Session `a46ef8c3-…` (this audit and the documentation task) | Full | My own earlier test runs and the Bug 13 probe |
| E8 | Fresh test runs for this audit (8 Dec 2026) | Run | See §8 |
| E9 | Project memory note `phase-gated-verified-work.md` | Full | Working-process rule |

**Inaccessible or not inspected:**
- GitHub's web side: pull requests, releases, Actions and server-side push logs. The `gh` CLI was not used.
- Outputs of background tasks (`tasks/*.output`) from the earlier sessions.
- Sidechain (subagent) transcripts, beyond what the main session quotes.
- The live Docker database.
- The contents of the untracked runbook PDF.
- Any conversation that happened outside Claude Code, such as conversations between the two developers, or tools used to write the prompts.

**A limit of my method.** My event extraction cut each tool output at 2,500 characters. Suite totals were therefore re-checked against the raw JSONL with an untruncated scan (§8). Even so, the full backend count at the moment `6e4099c` was committed is not in the main log; it may be in a background-task output file that I couldn't read.

---

## 3. Evidence traceability table

Categories: GIT, SOURCE CODE (which includes repository documents and configuration), DEVELOPMENT RECORD (DEV), TEST EVIDENCE (TEST), INFERENCE, UNVERIFIED.

Confidence: High means directly observed. Medium means observed indirectly or partly. Low means inferred.

| # | Documentation claim | Source category | Exact evidence | Reference | Confidence | Status |
|---|---|---|---|---|---|---|
| 1 | 11 commits, linear, on `main` only, no tags | GIT | `git log` lists 11 commits; no merges; no tags | E1 | High | Verified |
| 2 | Commit dates (IST) in Ch. 3.2 / 4.3 | GIT, DEV | Author dates match; session commit commands at matching UTC times (e.g. `832d338` at 28 Nov 14:36:48 UTC) | E1, E4 | High | Verified (`9054c18` see #5) |
| 3 | Per-commit file counts (A/M/D) and line totals | GIT | `git show --name-status` and `--stat`, recomputed | E1 | High | Verified |
| 4 | Every commit carries a `Co-Authored-By: Claude Opus 5.5` trailer | GIT | Trailer count = 1 in each commit body | E1 | High | Verified |
| 5 | `9054c18` committed 30 Nov 22:34 | GIT, DEV | Author 22:34:19, committer 22:39:59. First committed as `fa4fcee` at 17:04:20 UTC, amended about 17:09:58 UTC, pushed 17:10:11 UTC | E1, E4 | High | **Incomplete**: the amend isn't mentioned |
| 6 | "When each commit first reached GitHub is only partly recoverable" | DEV | `git ls-remote` returned `refs: []` at 30 Nov 04:06:21 UTC. `git remote add origin` + `git push -u origin main` ran at 10:08:32 UTC; a follow-up check showed `remote main: 043f857…`, "remote commits: 9" | E4 | High | **Contradicted**: fully recoverable |
| 7 | `55eb24a` and `9054c18` pushed on 30 Nov | DEV | Push output `043f857..55eb24a main -> main` (16:30:05 UTC); `55eb24a..9054c18 main -> main` (17:10:11 UTC) | E4 | High | Verified |
| 8 | All commits are on `origin/main` now | GIT | `git ls-remote origin` = `9054c18…` (documentation task); ancestry | E1, E7 | High | Verified |
| 9 | Main session ran 28 Nov 19:16 IST "to 1 December 2026" | DEV | First entry 13:46:58 UTC (19:16 IST); last entry 30 Nov 17:10:28 UTC (22:40 IST). The file's mtime (2 Dec) is not session activity | E4 | High | **Incorrect end date** |
| 10 | "92 user prompts in the main session" | DEV | 92 user-role entries: 45 written by the developers, 26 task notifications, 17 images, 4 continuation or resume notices | E4 | High | **Misleading count** |
| 11 | Original brief, the "Change decisions first" correction, architecture approval with adjustments | DEV, SOURCE | Prompts #1–#3 (13:46–13:58 UTC); the adjustments appear in `docs/architecture.md` and `CLAUDE.md` | E4, E3 | High | Verified |
| 12 | First session `27703111` interrupted twice | DEV | Two "[Request interrupted by user]" entries (13:54, 13:58 UTC) | E5 | High | Verified |
| 13 | 2C "started in a separate session (`544d5c0d`), was interrupted, and continued in the main session after a context compaction" | DEV | `544d5c0d` ran 08:45:49–08:46:08 UTC, read-only commands only. Main session got the same brief (#19) at 08:46 UTC and a continuation summary (#20) at 08:48 UTC; all 2C implementation is in the main session | E6, E4 | High | **Overstated**: the side session did no work |
| 14 | P0 = `832d338`; P1 = `e134e79`; 2A = `5aa7587`; 2B = `e3c6868`; 2C = `cdf8b31`; 2U = `58591c9`; 2D = `6e4099c`; 2E-1 = `d9d5104`; 2E-2…2E-5 + TTS upgrade + README = `043f857` | GIT, DEV | Each commit was made right after the matching milestone prompt; staged-file counts in the tool output match (e.g. "staged: 28" for 2C, as prompt #22 requested) | E1, E4 | High | Verified |
| 15 | 2E-2…2E-5 committed together | DEV | Prompt #57: "The 2E-2 through 2E-5 changes are uncommitted"; next commit `043f857` (10:08:27 UTC) | E4, E1 | High | Verified |
| 16 | Bulbul v3 → v4 Flash upgrade; prompt quoted ₹1/1,000 chars; repo records ₹2.00 "re-checked 2026-11-30" | DEV, SOURCE | Prompt #57 text; `docs/providers.md:132-133` | E4, E3 | High | Verified (the current Sarvam price was not re-checked) |
| 17 | "PASS WITH CONCERNS" verdicts for 2U, 2D and 2E-1 | DEV | 2U review 13:48:49 UTC and 2D review 15:18:33 UTC say PASS WITH CONCERNS; 2D final verification 15:38:10 UTC also PASS WITH CONCERNS; **2E-1 review (22:42:07 UTC): "ready to accept", 0 Critical/High/Medium, 6 Low** | E4 | High | **Partly incorrect** (2E-1) |
| 18 | P0 and P1–2C debugging history "not recoverable … intermediate test failures are not kept" | DEV | Intermediate failures are in E4 from 28 Nov 15:11 UTC onward (see §5.3) | E4 | High | **Contradicted** |
| 19 | P1 "corrections" were requirement changes, not bug fixes | DEV | Prompt #9 lists new rules (Latin canonical names, aliases, mandatory surname, etc.) | E4 | High | Verified |
| 20 | Live providers switched from mock to sarvam in `.env` (prompt #68) | DEV | 14:11:30 UTC: script changed only the three `*_PROVIDER` lines ("same 27 lines"); backend recreated 14:11:37 UTC | E4 | High | Verified (values not read) |
| 21 | Live spot checks (LLM 0.46 s; TTS MP3 per persona; STT on synthetic speech; end-to-end on a temp DB) | DEV, SOURCE | Claude-run scripts 14:12–14:17 UTC; result report 14:17:25 UTC; `docs/voice-evaluation.md` | E4, E3 | High | Verified as recorded (not re-run today) |
| 22 | Browser demonstration with real mic and speaker in en/hi/te | DEV, SOURCE | **Reported by the user** in prompt #70 from their own screenshots, with the user's "IMPORTANT QUALIFICATION"; `docs/voice-evaluation.md:24,69` "manual test by the team" | E4, E3 | Medium | Verified as user-reported; not observed by Claude |
| 23 | LLM evaluation: 55/60 app, 50/60 rules, model-alone intent 93% / roles 83%, 4 invented amounts rejected | DEV, SOURCE | 15:12:36 UTC report (first 56/60); 16:01:17 UTC review: 55/60 after remainder change; `docs/providers.md` | E4, E3 | High | Verified as recorded (not re-run) |
| 24 | 30 endpoints | SOURCE | 30 `@router.<verb>(` decorators under `backend/app` | E2 | High | Verified |
| 25 | 7 application tables | SOURCE | `__tablename__`: shops, customers, customer_aliases, transactions, conversations, conversation_turns, pending_actions | E2 | High | Verified |
| 26 | Append-only ledger enforced by triggers | SOURCE | `backend/alembic/versions/0002_customers_ledger.py:128-133` | E2 | High | Verified |
| 27 | `confirmed ⇔ transaction_id IS NOT NULL` CHECK | SOURCE | `backend/alembic/versions/0004_assistant_conversations.py:77` | E2 | High | Verified |
| 28 | WAL, foreign keys, `BEGIN IMMEDIATE` | SOURCE | `backend/app/core/db.py:69,70,78` | E2 | High | Verified |
| 29 | Money is `StrictInt` paise | SOURCE | `backend/app/core/money.py:5,10-11` | E2 | High | Verified |
| 30 | LLM may only assign `total`/`paid` | SOURCE | `backend/app/modules/assistant/nlu/llm.py:45,215` | E2 | High | Verified |
| 31 | 4 workers per provider kind; bounded semaphore; slot released in the done callback; `wait_for` deadline | SOURCE | `backend/app/providers/pool.py:39,40,47,60,61`; pools at `sarvam.py:56`, `sarvam_speech.py:36`, `sarvam_tts.py:48` | E2 | High | Verified |
| 32 | Upload limits 2 MiB / 1 KiB | SOURCE | `backend/app/modules/voice/audio.py:12-13` | E2 | High | Verified |
| 33 | `ClientDisconnect` → 400 `AUDIO_INCOMPLETE` | SOURCE | `backend/app/modules/voice/service.py:15,77,81` | E2 | High | Verified |
| 34 | 28 s recording limit | SOURCE | `frontend/src/features/voice/useVoiceRecorder.ts:4` | E2 | High | Verified |
| 35 | Spoken replies OFF by default | SOURCE | `frontend/src/features/voice/useSpokenReplies.ts:11,22` | E2 | High | Verified |
| 36 | Health returns 503 "degraded" | SOURCE | `backend/app/api/system.py:86,88` | E2 | High | Verified |
| 37 | Frontend never sends `X-Shop-Id` | SOURCE | No match in `frontend/src/api/client.ts` | E2 | High | Verified |
| 38 | Dockerfiles run as root | SOURCE | No `USER` directive in either Dockerfile | E2 | High | Verified |
| 39 | `.env.example` holds only a placeholder key | SOURCE | `.env.example:29` placeholder value | E2 | High | Verified |
| 40 | Web Speech API rejected because Chrome sends audio to Google | SOURCE, DEV | `docs/architecture.md:153` ("decided in 2E"); prompts #48 and #51 forbid it. The original P0 plan (13:49 UTC) had proposed it as a fallback | E3, E4 | High | Verified (the stated reason comes from the docs, not from a recorded discussion) |
| 41 | 2E-1 extracted `providers/pool.py` from the 2D LLM code | GIT | `d9d5104`: `A providers/pool.py`, `M providers/sarvam.py` | E1 | Medium | Verified (the extraction is inferred from the diff) |
| 42 | Bug fixes 11 and 12 are in `55eb24a` | GIT, SOURCE | `git log -S surname_answer` and `-S '"daily"'` → `55eb24a`; `lexicon.py:123-130` comments; `requests.py:107` | E1, E2 | High | Verified |
| 43 | "dues" fix in 2D | GIT | `6e4099c` adds `"dues"` to repayment words (`lexicon.py:106`). The string already existed elsewhere since `e3c6868`/`cdf8b31` | E1, E4 | High | Verified |
| 44 | Bug 13 is open and its root cause is in the `awaiting == "method"` branch | SOURCE, TEST, DEV | `dialogue.py:444-452` has no `parsed.money` check (compare `:428-439`); probe reproduction in E7; known follow-up at 16:01:17 and 16:07:41 UTC on 29 Nov | E2, E7, E4 | High | Verified |
| 45 | Bug 17: stale "Bulbul v3" comment; `PLANNED_PROVIDERS` dead branch | SOURCE | `backend/app/providers/registry.py:24,32,66` | E2 | High | Verified |
| 46 | 1,170 backend / 181 frontend tests pass; lint and typecheck pass | TEST | Re-run on 8 Dec 2026 (§8) | E8 | High | Verified (reproduced) |
| 47 | 38 backend test files, "about 650 test functions" | SOURCE | 38 files; **560** `def test_` (also the sum of Ch. 12.3's own per-file numbers) | E2 | High | **Incorrect (650)** |
| 48 | Backend suite takes about 15 minutes | TEST | 8 Dec documentation run 894.8 s; this audit's run 110.38 s | E7, E8 | High | **Not reproducible**: depends on the machine's state |
| 49 | Count history "765 → 767 (2U), 825 (2D), 1,161, 1,170" | DEV | 767 at 13:55 UTC (2U pre-commit) ✓; 825 at 15:08 UTC was **before** the 2D review fixes (857 at 15:27 UTC); 1,161 at 12:53 UTC on 30 Nov ✓; 1,170 at 16:29 UTC ✓ | E4 | High | **Partly incorrect** (825) |
| 50 | "Lesson" rows, "Why it matters", "Options / disadvantages" in Ch. 14 | INFERENCE | Labelled "retrospective analysis" where no alternatives were recorded | — | — | Correctly labelled as inference |
| 51 | The untracked runbook PDF is "a separately produced document" | DEV | First seen by Claude at 30 Nov 11:27 UTC (file mtime 16:43 local); the user calls it the earlier defective report (prompt #72); its creation is in no Claude Code record | E4 | Medium | Correct but incomplete; its origin is UNVERIFIED |

---

## 4. Verified development timeline

**Five things are kept apart in this timeline:** a feature being discussed (D), implemented (I), tested (T), committed (C) and pushed (P).

**Push dates for the whole project:**
- `832d338` through `043f857`: **none of them was pushed until 30 Nov 10:08:32 UTC (15:38:32 IST)**, when all nine went up in one push. The remote was confirmed empty at 04:06:21 UTC that day.
- `55eb24a`: pushed at 16:30:05 UTC.
- `9054c18`: pushed at 17:10:11 UTC.

| Milestone | Before | D: discussed | I/T: implemented and tested (record) | Issues found (record) | C: commit | P: push |
|---|---|---|---|---|---|---|
| Architecture | Empty folder | #1 brief, #2 "Change decisions first", #3 approval with adjustments (13:46–13:58 UTC) | — | Plan corrected before code (identification order, overpayment, "cash collected", numeric grounding) | — | — |
| **P0** | Approved plan | #3 | Backend 13 passed (14:06 and 14:28 UTC); frontend lint and build passed (14:28 UTC); no frontend test count recorded | First `git commit` attempt failed: a PowerShell heredoc was taken as a pathspec (14:36:40 UTC); retried with a message file | `832d338`, 14:36:48 UTC | 30 Nov 10:08 UTC |
| **P1** (part 1) | P0 | #6 (14:47 UTC) | Backend 140→141, frontend 46 (15:00–15:31 UTC) | Frontend failures at 15:11 and 15:29 UTC fixed during the run (details below). The front-end container was rebuilt twice | not committed separately | — |
| **P1** corrections | P1 part 1 (uncommitted) | #9 (18:00 UTC) | Backend 205, frontend 61 (18:18 UTC) | Failures during the work: `test_telugu_and_hindi_names_can_be_registered`, 6 then 3 failing backend tests, 2 frontend tests (`CustomerFinder`, `RecordSaleScreen`) | `e134e79`, 18:19:51 UTC | 30 Nov |
| Phase 2 plan | P1 | #11–#14 (23:10–23:25 UTC) | — | **Bug 1** (CHECK-constraint ordering) raised by the developers in #13 | — | — |
| **2A** | P1 | #14 | Backend 348, frontend 68 (23:47–23:52 UTC) | NLU and conversation test failures during development (e.g. `test_explicit_total_and_cash_derive_credit`, `test_fully_paid`) | `5aa7587`, 00:08:58 UTC (29 Nov) | 30 Nov |
| **2B** | 2A | #17 (00:13 UTC) | Backend 515→516, frontend 74 (00:31–00:38 UTC) | Failures in out-of-scope, Hindi ambiguous-amount and payment-ambiguity tests | `e3c6868`, 00:39:09 UTC | 30 Nov |
| **2C** | 2B | #19 (08:46 UTC); side session interrupted after 19 s | Backend 666, frontend 88 (10:27–12:02 UTC) | 10:24 UTC: Telugu suffix not stripped inside a question; English questions lacked hint words (Claude's own diagnosis) | `cdf8b31`, 12:06:48 UTC, 28 files as requested in #22 | 30 Nov |
| **2U** | 2C | #23 (12:19 UTC) | Backend 765, frontend 101 (13:05 UTC) | Several test updates for new fields (e.g. `test_daily_summary_categories` "exact-dict test lacks the new fields"). Review (13:48 UTC): **Bug 2, Bug 3**; fixes approved #25 | `58591c9`, 13:58:28 UTC (backend 767, frontend 102) | 30 Nov |
| **2D** | 2U | #27–#28 (`.env` prep, key added by the user) | Backend 825, frontend 103 (15:08 UTC); 857 after fixes (15:27 UTC) | Review 15:18 UTC: **Bugs 4, 5, 7**, README privacy. Verification 15:38 UTC: **Bug 6** and timeout doc wording. Final review 16:01 UTC: **Bugs 8, 9**, and the follow-up that became **Bug 13**. The evaluation found **Bug 15** | `6e4099c`, 16:13:23 UTC (first attempt 16:13:12 failed on a heredoc) | 30 Nov |
| **2E-1** | 2D | #41–#42 (plan approved) | Backend 982, frontend 103 (22:48 UTC) | Final review 22:42 UTC "ready to accept", 6 Low findings incl. **Bug 10**; fix approved #46; the test was checked to fail without the fix (22:45 UTC) | `d9d5104`, 22:49:00 UTC | 30 Nov |
| **2E-2** | 2E-1 | #48 (Bulbul **v3**) | Backend focused suites (23:08–23:17 UTC) | Claude's reply was cut off mid-stream (#49) | not separately | — |
| **2E-3** | 2E-2 | #51 | Frontend 145 (01:02 UTC) | Deliberate "can this test fail" checks (6 and 4 failures injected on purpose, 01:01 UTC) | not separately | — |
| **2E-4** | 2E-3 | #53 | Frontend 180 (01:28 UTC) | 13 then 1 failing playback tests during development (01:25–01:27 UTC) | not separately | — |
| **2E-5** | 2E-4 | #55 | Backend focused suites 238 (01:42 UTC) | — | not separately | — |
| TTS v4 upgrade | 2E-5 | #57 (states 2E-2…5 are uncommitted; quotes ₹1) | Backend focused 141, frontend 180 (03:30 UTC) | Price disagreement (₹1 in prompt vs ₹2.00 recorded) | not separately | — |
| README + push | all of the above | #59 | Backend 1,119, frontend 180 (04:06 and 10:07 UTC) | Remote empty at 04:06 UTC | `043f857`, 10:08:27 UTC | **10:08:32 UTC, first push, 9 commits** |
| Manual test fixes | `043f857` | #64 (developers' manual test: **Bugs 11, 12**) | Backend 1,161, frontend 181 (12:53 UTC) | Surname root cause traced through the real API; not checked in the running app (rebuild needed) | not separately | — |
| Developers' re-check | — | #66: the developers report they rebuilt (`docker compose up -d --build backend`) and verified the surname fix manually | — | — | — | — |
| Live activation | — | #68 | Live spot checks run by Claude (14:12–14:17 UTC) | — | — | — |
| Release | — | #70 (states 1,161; reports the browser demo from screenshots) | Backend 1,170, frontend 181 (16:29 UTC) | Summary phrasing fix (Bug 12) and docs | `55eb24a`, 16:30:01 UTC | 16:30:05 UTC |
| Report | — | #72 (lists the earlier report's defects: **Bug 14**) | PDF rendered and inspected | — | `fa4fcee` 17:04:20 UTC → amended to `9054c18` | 17:10:11 UTC |

**Where the Bug 12 fix was made is not established.** Prompt #64 reported the daily-summary phrasings but said "natural-language variations need investigation separately". The fix is in `55eb24a` and the count went from 1,161 to 1,170 between 14:17 and 16:29 UTC. Whether it was made under prompt #68 or #70 was not established in this audit.

---

## 5. Bug and debugging history verification

### 5.1 Documented bugs 1–17

**Where each bug was found.** In the table, "Found" names the record entry where the bug was first raised. The documentation often cites the later prompt where the developers approved the fix instead; those citations are listed as corrections.

**Fix verification.** "Verified" in the fix column means the fix exists in the code today and its regression test is present. It does not mean the fix was made in the way the narrative describes.

| Bug | Original symptom (record) | Root cause established? | How diagnosed | Fix and files | How tested | Found | Documentation accuracy |
|---|---|---|---|---|---|---|---|
| 1 | Plan set `status='confirmed'` before `transaction_id` | **Yes**, stated by the developers | Design review by the developers | `pending.py`, `0004` (CHECK at line 77) | `test_assistant_confirmation.py` (present) | Prompt #13, 28 Nov 23:18 UTC (**29 Nov 04:48 IST**) | Accurate; the date mixes UTC with IST |
| 2 | FK check after the migration was committed | **Yes**; reproduced with an orphaned row ("upgrade raised but left the database at 0005") | Review response to #24 (13:48 UTC) | `0005_upi_payments.py:133`, `env.py:51,64` | Tests at `test_migration_0005.py:236,265` | Review to #24 | Accurate, but cite #24's review (not #25) |
| 3 | Hidden udhaar still affected validation and payload | Yes (review) | Review response to #24 | `lib/breakdown.ts`, `RecordSaleScreen` | `Upi.test.tsx` (present) | Review to #24 | Accurate |
| 4 | `IncompleteRead`/`BadStatusLine`/`ValueError` → HTTP 500, message lost | Yes (review "reproduced") | Review response to #29 (15:18 UTC) | `sarvam.py`, `llm.py` | Provider and LLM tests (present) | Review to #29 | Accurate, but cite #29's review (not #30) |
| 5 | Timeout guard waited for its thread | Yes (as quoted in #30) | Same review | `sarvam.py` → later `pool.py` | Stuck/slow fake transport tests | Review to #29 | Accurate |
| 6 | Slot leak when a queued call is cancelled | Yes (verification 15:38 UTC) | Probe script with occupied workers | `pool.py:47,60` | `test_a_call_cancelled_while_queued_returns_its_slot` (`test_sarvam_provider.py:283`, also in STT/TTS tests) | Verification to #31 | Accurate |
| 7 | Model could classify an amount as udhaar | Yes (review 15:18 UTC "Concern") | Review | `llm.py:45,215` | LLM tests | Review to #29; restriction approved in #30 | Accurate |
| 8 | "cash 100" → cash ₹500; "100 udhaar" → udhaar ₹300 | Yes (reproduced with a fake model) | Final review 16:01 UTC | `dialogue.py:428-439` | `test_assistant_llm.py:305` | Final review to #36 | Accurate |
| 9 | Docs said 56/60; comments said the model could supply credit | Yes | Final review 16:01 UTC | Docs and comments | — | Final review to #36 | Accurate |
| 10 | `ClientDisconnect` traceback in logs | Yes; reproduced on a real uvicorn server (5 KB of a declared 100 KB) | Final review 22:42 UTC (a **Low** finding) | `voice/service.py:77-81` | Disconnect test; checked to fail without the fix (22:45 UTC) | Review to #44 | Accurate; the "PASS WITH CONCERNS" framing elsewhere is wrong |
| 11 | "Customer" as a surname not understood | Yes; flow traced through the real API on a temp DB; `is_name_word` rejects app vocabulary | Claude's investigation (12:41–12:54 UTC) | `requests.py:107`, `dialogue.py` | Registration tests; **manual re-check by the developers (#66)** | Developers' manual test, #64 | **Correct the manual-verification source** |
| 12 | Natural summary phrasings misrouted | Yes ("daily"/"give" missing; comments at `lexicon.py:123,130`) | Not fully traced in this audit | `lexicon.py` (`55eb24a`) | Query tests; re-checked with `understand()` on 8 Dec | Developers' manual test, #64 | Accurate; when it was fixed is UNVERIFIED (§4) |
| 13 | Method answer's amount ignored | Yes (`dialogue.py:444-452`) | Code reading + probe (8 Dec) | None (open) | Probe only, not in repo | Final 2D review 16:01 UTC | Accurate |
| 14 | Earlier report: black glyphs, ₹1 pricing, overstated isolation, nonexistent `pyproject.toml`, outdated status | Glyph cause stated by Claude (17:04 UTC: ₹/Hindi/Telugu render as black squares) | Prompt #72 (the developers' list) | `docs/project-report/*` | PDF rendered and inspected (images #74–#90) | #72 | Accurate; the "early report" is the untracked runbook PDF |
| 15 | "Anil 300 by gpay for his old dues" read as a UPI sale | Yes (evaluation) | LLM evaluation (15:12 UTC) | `lexicon.py:106` (`6e4099c`) | Evaluation re-run | Evaluation | Accurate |
| 16 | "Tests passed but the running app still failed" | **No record of the running app failing after the fix.** The record says "I haven't checked it in the running app; the backend container needs a rebuild first" (12:54:16 UTC) | — | Rebuild done by the developers (#66) | Developers' manual check | — | **Overstated: rewrite or reclassify** |
| 17 | Stale comment; dead branch | Yes | This audit | None | — | Documentation task | Accurate |

### 5.2 Root causes and sequences that remain unverified

- **Bug 12:** the session step in which the summary fix was made, and whether other phrasings were tried.
- **Bug 13, inference:** the same `awaiting == "method"` branch also handles repayments (`dialogue.py:449-450`, `if self.is_payment`). A repayment answer of "cash 100" for a ₹200 payment would probably also keep ₹200. **Not reproduced.**
- **Bug 14:** who produced the earlier (runbook) PDF and with what tool. No Claude Code record of its creation exists.
- **Why the developers chose the designs Chapter 14 marks "Not recorded".** No record of alternatives exists. The chapter correctly labels these as retrospective analysis.

### 5.3 Debugging history the documentation calls unrecoverable

**What the record holds.** The main session records about 25 test-failure episodes, and each failing test's name is in the tool output. The episodes fall into three groups:

- **Test expectation updates after an intended change.** For example, at 12:29 UTC on 29 Nov Claude wrote that an exact-dict test "lacks the new fields" after UPI fields were added.
- **Logic defects found and fixed during development.** For example:
  - P1 (28 Nov 18:05 UTC): `test_telugu_and_hindi_names_can_be_registered` failed.
  - 2A (23:33–23:40 UTC): credit derivation and the `test_fully_paid` parsing tests failed.
  - 2C (29 Nov 10:24 UTC): a Telugu suffix wasn't stripped inside a question, and English questions lacked hint words.
  - 2D (15:02 UTC): `test_no_database_lock_is_held_during_extraction` failed.
- **Deliberate checks that a test can fail.** Claude broke the code on purpose to confirm the tests caught it: at 22:45 and 23:12 UTC on 29 Nov, and at 01:01 UTC on 30 Nov.

**Correction needed.** These are not user-visible bugs, and this audit did not reconstruct the root cause of each one. The documentation's statement that "intermediate test failures are not kept" is still factually wrong. It should say they are recorded but were not reconstructed.

---

## 6. Git history verification

| Check | Result |
|---|---|
| Commit list, order and parents | 11 commits, linear; matches the documentation |
| Messages | Match. Only `832d338` and `55eb24a` have explanatory bodies (10 body lines each); the rest have the trailer only. Matches the documentation's "most commit messages have no body" |
| Files and lines per commit | Match (recomputed) |
| Commit-to-feature mapping | Supported by the session record (commit made right after each milestone's approval, staged counts match). Not proven by the messages alone |
| Pushes | Recoverable (§4); the documentation's §4.4 is wrong |
| Amend | `9054c18` replaced the unpushed `fa4fcee` (new message: "Add corrected multilingual DukaanSaathi project report"). No published history was rewritten |
| Failed commit attempts | Two heredoc-pathspec failures (P0 at 14:36:40 UTC, 2D at 16:13:12 UTC), each retried at once. Harmless; not mentioned in the documentation |
| PRs, releases, tags | No tags. PRs and releases are UNVERIFIED (GitHub was not queried). Prompt #72 calls `55eb24a` "the latest GitHub release"; nothing shows whether that means a GitHub Release object or just the pushed commit |

---

## 7. Source-code verification

All rows marked SOURCE CODE in §3 were checked against the code at `9054c18`, with line numbers. In summary:

- **APIs and tables.** 30 endpoints and 7 tables, as documented. The API detail tables were verified line by line during the documentation task; this audit re-counted the decorators.
- **Integrity rules.** The append-only triggers, the confirmation CHECK, `BEGIN IMMEDIATE`, WAL, foreign keys and `StrictInt` paise are as documented.
- **Provider safety.** The LLM role restriction, the per-kind pools of 4 with a bounded semaphore and done-callback release, and the caller deadline via `wait_for` are as documented.
- **Voice.** Upload limits, `ClientDisconnect` handling, the 28 s recording cap and spoken replies OFF by default are as documented.
- **Open items.** Bug 13's code path and Bug 17's dead code are as documented.

**What current code cannot show.** It doesn't show when or why something was written. Those parts rest on GIT (`git log -S`) and DEVELOPMENT RECORD evidence, as noted in each row.

---

## 8. Test evidence verification

**Fresh runs for this audit, on 8 December 2026:**

| Check | Command | Result |
|---|---|---|
| Backend | `cd backend; .\.venv\Scripts\python.exe -m pytest -o addopts="" -q -p no:cacheprovider` | **1170 passed in 110.38s** |
| Frontend tests | `cd frontend; npm test` | **15 files, 181 passed** (23.6 s). One jsdom "scrollTo not implemented" notice, not a failure |
| Lint | `npm run lint` (oxlint) | No findings printed |
| Typecheck | `npx tsc -b` | exit 0 |
| Production build | not re-run in this audit | The documentation's build figures (362.56 kB JS) come from the documentation task's own run (E7) |

**Recorded counts at each commit**, from the full-suite runs closest before each commit in E4:

| Commit | Backend | Frontend |
|---|---|---|
| `832d338` | 13 | none recorded (lint and build only) |
| `e134e79` | 205 | 61 |
| `5aa7587` | 348 | 68 |
| `e3c6868` | 516 | 74 |
| `cdf8b31` | 666 | 88 |
| `58591c9` | 767 | 102 |
| `6e4099c` | **no full run found after the last fixes** (857 at 15:27 UTC, before Bug 6/8/9 fixes) | 103 |
| `d9d5104` | 982 | 103 |
| `043f857` | 1,119 | 180 |
| `55eb24a` | 1,170 | 181 |

The documentation's 1,170/181 figures are therefore reproduced. Its "825 (2D)" is a pre-fix figure. Any count given in a developer prompt (for example "1,161" in #66, #68 and #70) was counted as a record of a claim. It was accepted as test evidence only where a tool output in E4 shows the same number.

---

## 9. Contradictions and inaccuracies

| # | Where | Statement | Evidence | Kind |
|---|---|---|---|---|
| X1 | §4.4 | Push timing "only partly recoverable"; earlier individual pushes unknown | Remote empty at 04:06 UTC on 30 Nov; single push at 10:08:32 UTC | Incorrect |
| X2 | §3.2, §3.14, §4.3 | `9054c18` presented as a simple commit | Amended from `fa4fcee` before push | Omission |
| X3 | Ch. 11 intro, §3.4, §3.7, §3.8 | P0–2C bug history "not recoverable"; "intermediate test failures are not kept"; P0 ran in an unrecorded background task | E4 contains the P0 test runs and later failures | Incorrect |
| X4 | Bug 16 | Running app "still failed" after the fix | Record: not yet checked; rebuild needed | Unsupported (embellished) |
| X5 | Bug 11 | Manually re-verified, prompt #68 | Developers' report in #66 after their own rebuild | Wrong source |
| X6 | §3.1 | PASS WITH CONCERNS for 2E-1 | "ready to accept" | Incorrect |
| X7 | §3.1 | Session ran to 1 Dec 2026 | Last event 30 Nov 22:40 IST | Incorrect |
| X8 | §1.1 | "92 user prompts" | 45 developer-written | Misleading |
| X9 | §3.8 | 2C started in a separate session | Side session ran 19 s, read-only | Overstated |
| X10 | §12.2 vs §12.3 | "about 650 test functions" vs per-file numbers summing to 560 | 560 `def test_` | Internal contradiction |
| X11 | §12.1 | 825 listed as the 2D count | Pre-fix count | Imprecise |
| X12 | §12.5 | Suite takes ~15 min | 110 s today | Not reproducible |
| X13 | Bugs 2, 4 | Found in prompts #25, #30 | Found in the review replies to #24, #29 | Wrong reference |
| X14 | Bug 1 | "prompt #13, 28 Nov" with IST times elsewhere | 28 Nov UTC = 29 Nov IST | Time-zone mix |
| X15 | §10.9 | Browser demo listed under "Recorded (docs)" alongside Claude-run checks | The demo is user-reported (#70) | Needs a clearer label |

No contradictions were found in the technical chapters (5–9, 13, 15, 17–18) beyond those listed.

---

## 10. Unsupported and unverified claims

| Claim | Status | Why |
|---|---|---|
| Who created the runbook PDF, and how | UNVERIFIED | Not in any accessible record |
| PRs or GitHub Releases | UNVERIFIED | GitHub not queried |
| Full backend count at the `6e4099c` commit | UNVERIFIED | No full run found after the last fixes |
| When the summary-phrasing fix (Bug 12) was made | UNVERIFIED | Not established |
| Bug 13 affects repayments too | INFERENCE | Code reading only |
| Current Sarvam pricing (₹2.00) | UNVERIFIED today | Recorded as re-checked on 30 Nov; not re-checked in this audit |
| Live Sarvam quality figures | Recorded, not re-run | No live calls in this audit (by design) |
| Browser demo in three languages | User-reported | From the developers' screenshots (#70); Claude did not observe it |
| All "Lesson", "Why it matters", Ch. 14 options and disadvantages, Ch. 16–17 | INFERENCE | Retrospective analysis. Ch. 14 labels it so; Ch. 16 and the per-milestone "Lesson" rows should carry the same label |
| Production build figures | Recorded (documentation task run) | Not re-run in this audit |

---

## 11. Corrections required in the original documentation

**Status, 9 December 2026: all 19 corrections were applied** to the documentation Markdown, and the PDF was rebuilt (now 69 pages; no diagram errors; no text past the page edges). For correction 18 the operational note was added to §4.5. No technical content, code, database or Git history changed.

1. **§4.4 and the milestone "Pushed" rows.** State the following exact push facts.
   - Remote empty at 30 Nov 09:36 IST.
   - First push at 30 Nov 15:38:32 IST, containing all nine commits `832d338…043f857`.
   - `55eb24a` pushed at 22:00:05 IST.
   - `9054c18` pushed at 22:40:11 IST.
   - Before 30 Nov, no milestone existed only on GitHub; everything was local.
2. **§3.14, §4.3, §4.5.** Add that `9054c18` was first committed as `fa4fcee` ("Add DukaanSaathi project report PDF and its source") and amended, with a new message, before the push. Author date 22:34:19 IST; committer date 22:39:59 IST.
3. **Ch. 11 intro, §3.4, §3.5, §3.7, §3.8.** Replace "not recoverable … not kept" with: "intermediate test failures are recorded in the main session log, but were not reconstructed in this document." Optionally add the §5.3 summary. Remove the P0 "background task output is not kept" reason.
4. **Bug 16.** Rewrite as: "After the surname fix, Claude noted the fix had not been checked in the running app because the backend image copies the code at build time. The developers rebuilt the backend (`docker compose up -d --build backend`) and reported the fix working (prompt #66)." Reclassify it as a deployment step, or remove it as a bug.
5. **Bug 11.** "Manually re-verified … (prompt #68)" → "manually verified by the developers after they rebuilt the backend, as reported in prompt #66."
6. **§3.1.** Change "PASS WITH CONCERNS … 2U, 2D and 2E-1" to "2U, 2D (and the 2D final verification); the 2E-1 review returned 'ready to accept' with six Low findings."
7. **§3.1.** Change the session end to "30 November 2026, 22:40 IST".
8. **§1.1.** Change "92 user prompts" to "45 developer-written prompts (92 user-role entries including task notifications, images and continuation notices)".
9. **§3.8.** "2C … started in a separate session" → "the 2C brief was first sent to a separate session, which was interrupted after 19 seconds of read-only inspection; all 2C work happened in the main session."
10. **§12.2.** Change "about 650 test functions" to "560 test functions".
11. **§12.1 count history.** Replace with the per-commit table in §8. Mark 825 as the count before the review fixes, and the full count at `6e4099c` as not found.
12. **§12.5.** Remove "~15 minutes", or say that the run time varies by machine state (895 s and 110 s observed on 8 Dec).
13. **Bug references.** Bug 2: found in the review answering prompt #24. Bug 4: review answering #29. Bug 6: verification answering #31. Bug 8: final review answering #36. Bug 10: review answering #44, a Low finding.
14. **Time zones.** Give every session timestamp in IST, or mark it UTC. For example, Bug 1 was raised on 29 Nov at 04:48 IST.
15. **§10.9.** Split into "Live checks run by Claude on 30 Nov" and "Browser demonstration performed and reported by the developers (prompt #70, from screenshots)".
16. **§3.15 and Bug 14.** State that the untracked runbook PDF is the earlier report with the defects listed in Bug 14, and that its origin is not in any Claude Code record.
17. **Bug 13.** Add: "The same branch handles repayment method answers; the repayment case is suspected but not reproduced."
18. **§4.4 or §4.5.** Optionally mention the two failed `git commit` attempts (heredoc parsed as a pathspec) as an operational note.
19. **Labels.** Mark the per-milestone "Lesson" rows and Chapter 16 as *retrospective analysis*, as Chapter 14 already does.

---

## 12. Final acceptance recommendation

**ACCEPT WITH CORRECTIONS.**

**Why it can be accepted.** Every technical claim checked against the code, Git and fresh test runs is correct. The headline test results reproduce exactly. The bug catalogue matches the records: Bugs 1–15 and 17 have the symptom, root cause and fix the records show, and Bug 13 is correctly reported as open.

**Why it needs corrections.** The historical narrative has 19 specific errors and omissions (§11). The most important:
- push timing (wrongly called unrecoverable)
- the amended final commit (not mentioned)
- the debugging history wrongly said to be lost
- Bug 16's invented symptom
- Bug 11's misattributed manual check

None changes what the system does. All of them change what the documentation says happened. After corrections 1–17, the historical chapters would be supported by the records to the same standard as the technical chapters.
