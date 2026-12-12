# DukaanSaathi Round 3: progress log

This log records what is implemented and verified in Round 3, one module at a time. Planned
work is listed as planned. The Round 2 documents in `docs/round-2/` and `docs/project-report/`
are historical records and stay unchanged.

Learning material built from this log and `docs/architecture.md`:
[`DukaanSaathi_Round_3_Technical_Revision_Guide.pdf`](DukaanSaathi_Round_3_Technical_Revision_Guide.pdf)
(source and build script in [`source/`](source/)) and
[`DukaanSaathi_Round_3_Technical_Question_Bank.md`](DukaanSaathi_Round_3_Technical_Question_Bank.md).

## Approved decisions (2026-12-10)

1. Insufficient stock blocks sales of stock-tracked products (`STOCK_INSUFFICIENT`). Products
   that do not track stock can always be sold. *(Module 2. Module 1 already blocks stock
   adjustments that would go below zero.)*
2. Quantities are integer thousandths, with a whole-number check for products sold as whole
   units. *(Implemented in Module 1.)*
3. Purchases can be paid, partly paid or unpaid, with paid and outstanding amounts recorded.
   Full supplier-payable management stays out of scope. *(Module 2.)*
4. Passwords are hashed with standard-library `hashlib.scrypt`, using a unique salt per password
   and constant-time verification. *(Module 4.)*
5. Bug 13 is fixed at the start of Module 2, before the sales workflow changes.

Development stays local. Nothing is committed or pushed until the final push on Sunday 13 December 2026.

## Module 1: product and inventory foundation (implemented 2026-12-10, approved)

### What was built

- **Shared core:** `app/core/quantity.py` (integer thousandths), `confirmation.py` (the
  `confirmed` + `idempotency_key` schema, now also used by the ledger, unchanged) and
  `idempotency.py` (replay detection, write-conflict handling).
- **Audit log** (`app/modules/audit/`): the append-only `audit_events` table. Each row is written
  in the same transaction as the change and holds only the fields that changed. Read it with
  `GET /api/audit-events`.
- **Products** (`app/modules/products/`): a catalogue for each shop.
  - Names and SKUs are unique per shop. Names ignore case and punctuation.
  - Each product has a unit and a whole-unit flag, optional prices in paise, stock tracking on or
    off, a low-stock threshold, and is deactivated rather than deleted.
  - Confirmed aliases cover Telugu, Hindi and local names.
  - Search covers the name, SKU and aliases. There is also a low-stock list.
- **Inventory** (`app/modules/inventory/`): append-only stock movements (opening stock,
  adjustments by change or by count, and reversals). Stock is always the sum of a product's
  movements.
  - Each change has a preview first, then a confirmed and idempotent commit.
  - Tracked stock never goes below zero. Every change is audited.
  - Each product has a movement history with a running stock figure.
- **Migration `0006_products_inventory_audit`** adds four tables and leaves existing tables
  unchanged. It installs append-only and same-shop triggers. Its downgrade refuses to run while
  those tables have data.
- **Assistant:** read-only stock questions in English, Hindi and Telugu, for one product
  ("How many Maggi packets are left?", "Maggi kitne bache hain?", "మ్యాగీ ఎన్ని మిగిలాయి?"), for
  all stock ("Show stock") and for low stock ("Which products are running low?"). Fixes **L4**:
  "Which" is no longer read as a customer name.
  - Products match exactly by name or confirmed alias. Similar names are offered as suggestions
    and are never chosen automatically.
  - Answers change no business data. Like every chat message, the question and the reply are
    stored as conversation turns.
  - Asking a stock question in the middle of a sale or a waiting preview leaves that sale or
    preview untouched.
- **Frontend:** the chat shows stock and low-stock answers as a result card
  (`AssistantResultCard.tsx`, `src/lib/quantity.ts`), with strings in en/hi/te.

### API added

| Method | Path | Notes |
|---|---|---|
| GET, POST | `/api/products` | `?q=`, `?include_inactive=` |
| GET | `/api/products/low-stock` | out of stock first |
| GET, PATCH | `/api/products/{id}` | `UNIT_LOCKED` once movements exist |
| POST, DELETE | `/api/products/{id}/aliases[/{alias_id}]` | confirmed, exact match |
| GET | `/api/products/{id}/movements` | newest first, running stock |
| POST | `/api/inventory/adjustments/preview` | saves nothing |
| POST | `/api/inventory/adjustments` | 201 new, 200 replay |
| POST | `/api/inventory/movements/{id}/reversal[/preview]` | opening/adjustment only, once |
| GET | `/api/audit-events` | `entity_type`, `entity_id`, `before_id`, `limit` |

All routes are scoped by `X-Shop-Id`. This header is demo-level shop selection, not
authentication. Authentication is Module 4.

### Tests actually run (2026-12-10)

| Suite | Before Module 1 | After Module 1 |
|---|---|---|
| Backend `pytest` | 1170 passed in 125.51s | **1279 passed in 117.22s** (0 failed, 0 skipped) |
| Frontend `npm test` | 15 files, 181 passed | **16 files, 187 passed** |
| Frontend `npm run lint` (oxlint) | exit 0 | exit 0 |
| Frontend `npm run build` | — | built, exit 0 |

New backend tests (109):

| File | Tests | Covers |
|---|---|---|
| `test_products.py` | 36 | validation, uniqueness, updates, aliases, audit, low stock, shop isolation |
| `test_inventory.py` | 32 | previews save nothing, replay and key reuse, concurrency, reversals, append-only, same-shop triggers, isolation |
| `test_migration_0006.py` | 3 | upgrade from a populated 0005 database preserves every row, plus both downgrade cases |
| `test_assistant_stock.py` | 38 | en/hi/te understanding, answers, suggestions, no writes, open tasks kept, isolation |

Three tests in `test_migration_0005.py` were pinned to revision `0005_upi_payments` instead of
`head`. They were written when 0005 was the head revision and are meant to test 0005. One more
test there now upgrades to head before starting the app. Nothing these tests check was relaxed.

Migration checks on a scratch database: upgrade to head, `alembic check` (no drift), downgrade to
0005 and upgrade again all succeeded.

### What "done" means here

- **Implemented:** the code exists in the working tree (not committed; final push on 13 December).
- **Automated-tested:** covered by the backend or frontend tests listed above, which pass.
- **Verified by running:** also exercised against a real temporary database outside the test
  suite: an API walk-through (product, opening stock, count, low stock, history, alias, unit
  lock, audit), the chat answering stock questions in English, Hindi and Telugu, and the
  migration upgrade, `alembic check`, downgrade and re-upgrade.
- **Not yet verified:** the stock card in a real browser, the Docker deployment with 0006, and
  native-speaker review of the Hindi and Telugu text.

### Bug status after Module 1

Issues L1–L11 come from the Day 1 assessment; Bug 13 and Bug 17 come from the Round 2 audit.
Parser behaviour for L2–L4 was re-checked on 2026-12-10 after Module 1.

| # | Issue | Status | Evidence |
|---|---|---|---|
| L4 | "Which products are running low?" read "Which" as a customer name | **Fixed in Module 1** | `test_which_is_no_longer_read_as_a_customer_name`; the message is now a `low_stock` question |
| L1 / Bug 13 | Amount in the "cash or UPI?" answer is ignored | Open, planned for the start of Module 2 | Root cause in `dialogue.py` (`awaiting == "method"` branch); the preview still blocks a wrong save |
| L2 | "Record 500 as electricity expense" and "I purchased 20 rice bags for 1000" are read as sales | Open, planned for Modules 2 and 3 | Re-checked 2026-12-10: intent `sale` |
| L3 | In "I sold 3 Maggi packets for 15 each", 3 is read as money | Open, planned for Module 2 | Re-checked 2026-12-10: amounts ₹3 and ₹15 |
| L5 | `GET /api/shops` lists every shop; `POST /api/shops` is open | Open, planned for Module 4 | — |
| L6 | The database does not check that a row's customer belongs to the same shop | Open for Round 2 tables, planned for Module 4. The new product alias and stock tables have same-shop triggers | `test_database_refuses_a_movement_for_another_shops_product` |
| L7 | Ledger dates are always server time | Open, planned for Module 2 (purchase date) | — |
| L8 | `dialogue.py` is large | Contained: stock answers live in `stock_answers.py` | — |
| L9 | No CI or browser end-to-end tests | Deferred | — |
| L10 | Containers run as root; ports on all interfaces | Deferred | — |
| L11 | `AGENTS.md` is an untracked copy of `CLAUDE.md` | Kept in step by hand for Module 1 | — |
| Bug 17 | Stale "Bulbul v3" comment and unreachable `PLANNED_PROVIDERS` in `registry.py` | Open, harmless | — |

Problems found and fixed while building Module 1 (none reached the working app):

- The first full backend run had two failures in `test_migration_0005.py`, caused by the tests
  assuming `head` was 0005 (fixed in the tests, as described above).
- Telugu "తక్కువగా" (low, with the adverb suffix) and Hindi "sa" in "kaun sa saman" were not
  recognised at first; "Parle-G" was split into "Parle". Fixed in the lexicon and in
  `_stock_request` before the tests were written; each case is now a test.
- Two new tests had wrong expectations (reply capitalisation "Chawal"; a frontend pattern that
  matched the product name "Matchbox"). The tests were corrected, not the code.

### Known limitations and notes

- Round 2 operations (customer edits, sales, repayments, reversals) are not audited yet. This is
  planned for Module 4.
- Product aliases can be added through the API but not learned in the chat yet.
- There is no products or stock screen in the UI yet. Products are managed through the API, and
  the chat answers stock questions. A small products screen is proposed for Module 2 or 3.
- The Hindi and Telugu reply templates and UI strings need a native speaker's review.
- Before rebuilding Docker, **back up the Docker volume's database**. The container runs
  `alembic upgrade head` on start, so 0006 will apply automatically. The local database was
  backed up to `backend/data/dukaansaathi-backup-before-0006.db` (git-ignored).
- Zero Data Retention: written confirmation of which Sarvam endpoints and workspace settings it
  covers is still pending. Do not assume it covers the whole application. *(Superseded on 10 December
  2026: the written confirmation was RECEIVED, effective 9 December 2026; see "Module 4: final
  verification and Sarvam ZDR" below. Later "PENDING" rows for it are history.)*

### Demo scenarios (Module 1)

1. Create "Maggi" (packet, low-stock threshold 5) and "Rice" (kg). Preview opening stock of 12
   packets, confirm it, then count 4 packets: Maggi now shows as low.
2. In the chat, ask "How many Maggi packets are left?", "Which products are running low?" and
   "मैगी कितने बचे हैं?" after adding a confirmed Hindi alias.
3. Retry the same confirmation with the same key: stock changes once and the response says
   `replayed: true`.
4. Try to remove more than is in stock: `STOCK_WOULD_GO_NEGATIVE`, and nothing changes.
5. Show `/api/audit-events` for the product and its stock movements.

## Module 2: Bug 13, L2, L3, purchases and product lines on sales (implemented 2026-12-10, awaiting review)

Scope approved on 2026-12-10, with five safeguards: Round 2 sale behaviour (including
"Ramesh 500") preserved and checked against the existing implementation; ambiguous financial
messages asked about, never made into sales; purchases recognised only from explicit purchase
language; expenses answered as unsupported, saving nothing; preview, explicit confirmation and
idempotency kept for every purchase and sale.

### Root causes and fixes

| Bug | Root cause (found before fixing) | Fix |
|---|---|---|
| Bug 13 (L1) | In `dialogue.py`, the `awaiting == "method"` branch read only the word cash/UPI and ignored any amount in the answer, so "UPI 300" to "Was ₹500 paid by cash or UPI?" applied UPI to ₹500. Reproduced in 6 cases: en/hi/te, sale and repayment (repayment had only been suspected). | An amount in the answer must equal the amount asked about. Otherwise the question is asked again (the normal retry limit applies) and nothing changes. |
| L2 | `rules.parse` ended with `elif sale_cue or money_mentions: intent = "sale"`, and the lexicon had no purchase or expense words, so every message with money became a sale. | New intents `purchase`, `expense` and `ambiguous`, decided before the Round 2 rules and only from explicit words (first-person buying, restock words, supplier words, expense words). Mixed signals are `ambiguous` and asked about. With no such words, the Round 2 logic runs unchanged. |
| L3 | `numbers.find_numbers` read a number as a quantity only when a unit word came immediately after it ("3 packets"), and bulk units (sacks, tins, బస్తాలు, बोरी…) were missing, so "3 Maggi packets" made 3 money. | A unit may follow up to two product words ("3 Maggi packets"), bulk units were added, and an amount followed by "each"/"per"/"प्रति"/"చొప్పున" is a unit price: it never becomes a quantity or the sale total, and the chat asks for the total. |

### Intent semantics: what changed and what did not

Changed (each is intended and tested):

- Explicit purchase language ("I bought 24 Maggi packets from Sharma Traders", "restocked rice
  2000", "मैंने … खरीदा", "నేను … కొన్నాను") is a purchase, not a sale. At the Module 2 review the
  chat only pointed to the Purchases screen and saved nothing; since the approved chat purchases
  (below) it starts a chat purchase that saves only on an explicit yes.
- Expense language ("Record 500 as electricity expense", "किराया 5000 दिया", "అద్దె 5000
  కట్టాను") gets "not available yet, nothing saved".
- Mixed signals ("I bought 20 bags and sold 5 to Ramesh for 100", "paid supplier 500") get a
  question, never a sale.
- "Which products are running low?" no longer reads "Which" as a name (L4, Module 1); this is
  the one recorded difference from the Round 2 baseline.
- "Ravi 200 rice packets" is no longer a sale of ₹200: 200 is a quantity, as "Ravi 2 kg rice"
  already was in Round 2.
- An amount followed by "each" or "per" is never taken as the total.

Unchanged: the general fallback to a sale stays. "Ramesh 500" is still a sale whose total the
assistant asks about. "bought", "purchased" and "खरीदा" without a first-person or supplier word
are still a customer buying (a sale), as in Round 2.

Evidence: `tests/fixtures/round2_intent_baseline.json` records 914 phrases (384 of them sales)
with the intent, name, walk-in flag and amounts produced by the committed Round 2 parser (HEAD
`9054c18`). `test_round2_intent_baseline.py` checks every phrase against today's parser; the only
allowed difference is the L4 "Which" change above.

### What was built

- `purchases/` (new): `purchases` and `purchase_lines` (append-only). A purchase has a supplier
  (free text), a date (default today in the business timezone, never in the future: L7 for
  purchases), a total equal to its lines, the amount paid now with its method (cash or UPI,
  never assumed), a payment status derived from the amounts (paid, partial, unpaid) and the
  outstanding amount. Stock-tracked lines add `purchase` stock movements. A reversal row negates
  the amounts and takes the goods back out of stock; it is refused if that would make stock
  negative. Supplier accounts and later supplier payments are out of scope.
- `sales/` (new): `sale_lines` (append-only) attach products to a ledger sale. The ledger's
  `transactions` table is unchanged. Lines must add up to the sale total; a stock-tracked
  product cannot be sold beyond its stock (`STOCK_INSUFFICIENT`); untracked products sell
  freely. Reversing the sale in the ledger adds reversal movements that put the stock back.
- `inventory/lines.py` (new): the shared line checks and movement writes used by both.
- Ledger: `lines` is optional on `POST /api/ledger/sales/preview` and `/api/ledger/sales`. Left
  out, the request and the response are exactly Round 2's (the `lines` / `sale_lines` keys are
  omitted, not sent as null). An idempotent replay compares the lines too.
- Migration `0007_purchases_sale_lines`: adds the three tables, append-only and same-shop
  triggers and a CHECK that the payment status matches the amounts. Existing tables and rows
  are untouched. The downgrade refuses while any of the new tables has rows.
- Chat: a sale names a product line only when it has exactly one quantity and its other words
  exactly match one active product (name or confirmed alias). Anything else stays a Round 2
  sale with no line. The preview shows the item and the stock after; saving still needs a yes.
- Frontend: a Purchases screen (`#/purchases`, new bottom-nav item) with preview, confirm,
  idempotency key, no default payment method, and recent purchases. The chat's sale card shows
  product lines. New strings in en/hi/te (hi/te need native review).

### API added

| Method and path | Purpose |
|---|---|
| `POST /api/purchases/preview` | Validate a purchase and show totals, status, outstanding and stock after; writes nothing |
| `POST /api/purchases` | Save a confirmed purchase (`confirmed: true`, `idempotency_key`); replay returns 200 |
| `GET /api/purchases`, `GET /api/purchases/{id}` | List (newest first) and read, this shop only |
| `POST /api/purchases/{id}/reversal/preview`, `POST /api/purchases/{id}/reversal` | Reverse a purchase with a reason; idempotent |
| `POST /api/ledger/sales/preview`, `POST /api/ledger/sales` | Now accept optional `lines` |

New error codes: `STOCK_INSUFFICIENT`, `SALE_LINES_TOTAL_MISMATCH`, `LINES_REQUIRED`,
`TOO_MANY_LINES`, `DUPLICATE_PRODUCT_LINE`, `PURCHASE_TOTAL_MISMATCH`,
`PURCHASE_PAID_EXCEEDS_TOTAL`, `PAYMENT_METHOD_REQUIRED`, `PAYMENT_METHOD_WITHOUT_PAYMENT`,
`PURCHASE_DATE_IN_FUTURE`, `PURCHASE_NOT_FOUND`.

### Tests actually run (2026-12-10)

Backend full suite (`.\.venv\Scripts\python.exe -m pytest`): **2,336 passed in 152.54s, 0 failed, 0 skipped (2,329 at the first clean full run; 7 tests were added after it for unit prices)**

New backend test files:

| File | Tests | Covers |
|---|---|---|
| `test_bug13_method_amount.py` | 17 | Wrong amount in the method answer, en/hi/te, sale and repayment; asked again, nothing saved; a corrected answer still needs yes; retry limit |
| `test_l2_l3_parsing.py` | 46 | Purchase, expense and ambiguous detection (en/hi/te); purchases never inferred from products and amounts; quantities; unit prices |
| `test_round2_intent_baseline.py` | 922 | The 914-phrase Round 2 baseline, plus established sales staying sales |
| `test_l2_chat.py` | 12 | Expense and ambiguous replies save nothing; an entry in progress is kept; "Ramesh 500" keeps its Round 2 flow and needs a yes |
| `test_purchases.py` | 26 | Preview saves nothing; paid / partial / unpaid; confirmation required; replay and key reuse; validation; shop scoping; audit; reversal; append-only and same-shop triggers |
| `test_sale_lines.py` | 14 | Round 2 sale unchanged; stock out; credit rules kept; `STOCK_INSUFFICIENT`; untracked products; replay with lines; reversal restores stock |
| `test_migration_0007.py` | 4 | Upgrade of a populated 0006 database keeps every row; downgrade refused with data; status CHECK |
| `test_chat_sale_lines.py` | 16 | Product line only on an exact match; not enough stock refused; purchases never saved by chat (en/hi/te); unit prices asked about |

Frontend (`npm test`): **194 passed, 18 files (187 and 16 files after Module 1)**. `npm run lint`: clean. `npm run build`: OK.

### Bug status after Module 2

| # | Issue | Status | Evidence |
|---|---|---|---|
| L1 / Bug 13 | Amount in the "cash or UPI?" answer is ignored | **Fixed in Module 2** | `test_bug13_method_amount.py` (17) |
| L2 | Expenses and purchases are read as sales | **Fixed in Module 2** (expenses get "not available yet"; recording them is Module 3) | `test_l2_l3_parsing.py`, `test_l2_chat.py`, `test_chat_sale_lines.py` |
| L3 | In "I sold 3 Maggi packets for 15 each", 3 is read as money | **Fixed in Module 2** (3 is a quantity; "15 each" makes the chat ask for the total) | `test_l2_l3_parsing.py`, `test_a_unit_price_is_never_taken_as_the_total` |
| L4 | "Which" read as a customer name | Fixed in Module 1 | — |
| L5 | Shop listing and creation are open | Open, planned for Module 4 | — |
| L6 | No same-shop database check on Round 2 tables | Open for Round 2 tables, planned for Module 4. Purchase and sale lines have same-shop triggers | `test_purchase_line_must_match_its_purchase_shop` |
| L7 | Ledger dates are always server time | **Partly fixed**: purchases take a date (never in the future). Ledger sales still use server time | `test_backdated_purchase_is_allowed`, `PURCHASE_DATE_IN_FUTURE` test |
| L8 | `dialogue.py` is large | Contained: chat product lines live in `assistant/sale_lines.py` | — |
| L9–L11, Bug 17 | As after Module 1 | Unchanged | — |

### Known limitations and notes

- At the Module 2 review, purchases could not be recorded through the chat: the Round 2
  `pending_actions` table allows only sales and repayments. This was resolved afterwards without
  touching that table (see "Chat purchases" below).
- The chat never multiplies a unit price by a quantity; it asks for the total.
- A chat sale gets at most one product line. Several products in one sentence stay a Round 2
  sale without lines (the API and a future form can send several lines).
- There is still no product or stock management screen; products are managed through the API.
- Supplier accounts, later supplier payments and purchase reports are out of scope.
- Hindi and Telugu replies, UI strings and new lexicon words need a native speaker's review.
- Before rebuilding Docker, **back up the Docker volume's database**: migrations 0006 and 0007
  apply automatically on start.

### Demo scenarios (Module 2)

1. On the Purchases screen, buy 10 kg rice for ₹500, pay ₹200 cash: the preview shows "Part
   paid", ₹300 still to pay and the stock after. Confirm; the stock rises by 10 kg.
2. In the chat: "cash sale of 2 kg rice for 120" shows the item and stock after; "yes" saves it
   and stock falls by 2 kg. "cash sale of 12 kg rice for 700" with 10 kg in stock is refused.
3. "Ramesh 500" asks for the total, exactly as in Round 2.
4. "Record 500 as electricity expense", "I bought 24 Maggi packets from Sharma Traders" and
   "paid supplier 500": three different replies, nothing saved.
5. Bug 13: "Ravi Teja bought goods for 500, paid 200", then "UPI 300": asked again, nothing
   applied to the wrong amount.

## Chat purchases: separate `pending_purchases` table (implemented 2026-12-10, awaiting review)

Approved on 2026-12-10 as "Option B" of the architectural assessment: a separate, additive table
for purchase previews, reusing the conversation and confirmation workflow. The Round 2
`pending_actions` table was not rebuilt or modified.

### Why not the existing table

`pending_actions` has `CHECK (kind IN ('sale', 'repayment'))` and `CHECK` "confirmed <=>
`transaction_id` IS NOT NULL" with a foreign key to the ledger's `transactions`. A purchase is a
row in `purchases`, not a ledger transaction. SQLite (3.49.1 here) cannot alter or drop a CHECK
without rebuilding the table, so the only ways to use it were a rebuild of a working Round 2 table
or misusing its columns. Both were rejected.

### What was built

- Migration `0008_pending_purchases` (additive): the `pending_purchases` table with its status
  CHECK, "confirmed <=> `purchase_id` IS NOT NULL" CHECK, unique `purchase_id`, unique
  `(shop_id, idempotency_key)`, a partial unique index for one pending row per conversation, a
  trigger refusing a pending purchase while the conversation has a pending sale or repayment, and
  a same-shop trigger. Nothing else is touched. The downgrade refuses while the table has rows.
- `assistant/pending_purchases.py`: create, confirm, cancel, expire and supersede. Confirmation
  follows Round 2's `pending.confirm` exactly: replay if confirmed, report if no longer pending,
  expire if past its time, then `purchases.record_purchase(commit=False)` with the action's
  idempotency key and one conditional UPDATE that sets `confirmed` and `purchase_id` together.
  Conflicts retry the turn; a validation error marks the action failed.
- `assistant/purchase_flow.py`: the chat purchase. Explicit purchase language starts it. It asks,
  one at a time, for the product (exact name or confirmed alias; never guessed), the quantity, the
  total (a unit price is never the total), the amount paid now ("nothing" = unpaid; more than the
  total is asked again) and cash or UPI when something was paid (never assumed; an amount in that
  answer must be the one asked about). The preview comes from `purchases.plan_purchase`.
- One open preview per conversation across both tables: a purchase replaces an open sale or
  repayment preview and the other way round, in the same turn transaction. "Cancel" and "no"
  cancel whichever is open. The state has `pending_purchase_id` next to `pending_action_id`.
- API: `POST /api/assistant/purchase-actions/{id}/confirm` and `/cancel`. Response fields
  `conversation.pending_purchase` and `purchase_result` are left out when empty, so Round 2
  responses are unchanged. The Round 2 endpoints refuse purchase ids (404) and the purchase
  endpoints refuse sale ids.
- Frontend: `PendingPurchaseCard.tsx` in the chat (supplier, item, stock after, total, paid now,
  method, still to pay; UPI shown as declared). One new UI string, `checkPurchase` (hi/te need
  native review). A reply that leaves a purchase preview is never spoken.
- Replies in en/hi/te (`CHECK_PURCHASE`, the purchase questions, `purchase_saved`,
  `CONFIRM_REASK_PURCHASE`; hi/te need native review). `PURCHASE_CHAT_NOT_SUPPORTED` was removed.

Intended behaviour change: a purchase message while a sale is being collected or waiting for yes
now replaces that sale (as a new sale request already did in Round 2). At the Module 2 review it
kept the sale, because the chat could not record purchases. Two Module 2 tests in
`test_chat_sale_lines.py` that pinned the old reply were rewritten for the approved behaviour.

### Tests actually run (2026-12-10)

Backend full suite (`.\.venv\Scripts\python.exe -m pytest`): **2,369 passed in 145.88s, 0 failed, 0 skipped** (before the race tests below; after them: **2,379 passed in 203.88s, 0 failed, 0 skipped**)

| File | Tests | Covers |
|---|---|---|
| `test_chat_purchases.py` (new) | 29 | en/hi/te flows saved only after yes; missing details asked one at a time; unknown product never guessed; method never assumed; paid > total; unit price; product + amount is not a purchase; retry limit; button then typed yes; typed no and cancel button; a saved purchase cannot be cancelled; expiry (typed and button); failure at confirmation; lost race retried; 10 concurrent confirmations save one purchase; concurrent typed yes and button; purchase replaces sale, sale replaces purchase, purchase replaces repayment, purchase during a sale question, new purchase replaces purchase; questions keep the preview; the database trigger refuses two open previews; separate id spaces; Round 2 responses have no purchase fields; another shop cannot confirm; audit and idempotency key |
| `test_migration_0008.py` (new) | 5 | A populated 0007 database keeps every row and the exact `pending_actions` schema; a sale preview waiting during the upgrade is confirmed after it; empty downgrade; downgrade refused with rows; CHECK, unique index and same-shop trigger |
| `test_chat_sale_lines.py` (changed) | 15 | The purchase-message tests now expect a chat purchase to start (nothing saved) instead of the old refusal |

`tests/assistant_helpers.py`: `business_snapshot` now also compares `purchases`,
`purchase_lines`, `sale_lines` and `pending_purchases`, so every read-only chat test also proves
those tables did not change.

Round 2 regression evidence (unchanged files, all passing in the full run):
`test_assistant_confirmation.py` (11), `test_assistant_conversation.py` (21),
`test_assistant_state.py` (9), `test_assistant_repayments.py` (12), `test_assistant_upi.py` (16),
`test_assistant_schema.py` (7), `test_migration_0005.py` (10), the 914-phrase Round 2 baseline,
`test_bug13_method_amount.py` (17) and `test_l2_chat.py` (12).

Frontend (`npm test`): **198 passed, 19 files** (new `ChatScreenPurchase.test.tsx`, 4 tests:
preview shown and nothing confirmed, confirm uses the purchase endpoint only and reports one save,
a replay is not reported as a save, cancel uses the purchase endpoint). `npm run lint`: clean.
`npm run build`: OK.

Migration 0008 was also run by hand on a scratch database: upgrade, `alembic check` ("No new
upgrade operations detected"), downgrade to 0007 and upgrade again. The local
`data/dukaansaathi.db` was not touched.

### Bug status after chat purchases

| # | Issue | Status | Evidence |
|---|---|---|---|
| L2 | Expenses and purchases are read as sales | **Fixed**; purchases can now also be recorded in the chat; recording expenses is Module 3 | `test_chat_purchases.py`, `test_l2_chat.py` |
| — | Chat purchases needed the Round 2 `pending_actions` table rebuilt | **Resolved without a rebuild** (separate additive table) | `test_migration_0008.py` |
| L6 | No same-shop database check on Round 2 tables | Open for Round 2 tables (Module 4). `pending_purchases` has a same-shop trigger | `test_database_rules_on_the_new_table` |
| Others | As in "Bug status after Module 2" | Unchanged | — |

### Known limitations

- One product per chat purchase. Several products go through the Purchases screen.
- A product must already exist (exact name or confirmed alias); the chat never creates one.
  "चावल" matches only after it is added as a confirmed alias of "Rice".
- The chat never asks for a purchase date: chat purchases are dated today (business timezone).
  Back-dated purchases use the Purchases screen.
- "purchased rice" without "I" / "मैंने" / "నేను" or a supplier word is still a customer
  buying (Round 2 meaning), so it does not start a purchase.
- Corrections such as "UPI was 500" apply to sale and payment previews only; for a purchase,
  say "no" and tell it again.
- Supplier names are free text as said (for example "शर्मा"); there are no supplier accounts.
- The database refuses a purchase preview beside a sale or repayment preview, but not the
  reverse. A direct database write that bypasses the app could add a sale preview beside a purchase
  preview. The app cannot, because its turns are serialized (see "Cross-table preview races").

### Verification still to do

| Check | Status |
|---|---|
| Browser: the chat purchase card, the Purchases screen and the chat sale item rows in a real browser | Not done. Automated tests use a simulated DOM |
| Docker: deploy migrations 0006, 0007 and 0008 on the Docker volume's database | Not done. **Back up the volume's database first**; migrations apply automatically on start |
| Language review: new Hindi and Telugu replies, UI strings and lexicon words | Not done. Needs a native speaker |
| Sarvam zero data retention: written confirmation of what it covers | Still pending, as before |

### Cross-table preview races (approved as "Option C", 2026-12-10)

Question reviewed: can two simultaneous requests leave one conversation with both an open
purchase preview and an open sale or repayment preview? The database refuses a purchase preview
beside a sale or repayment preview, but nothing in the database refuses the reverse.

Finding: **not through the app.** Only `pending.create` and `pending_purchases.create` insert
previews, and both run only inside `service._run_turn`:

1. every transaction starts with `BEGIN IMMEDIATE`, so turns are serialized: a second turn waits
   for the first to commit, then reads the committed state and preview rows;
2. each creator supersedes every open preview of the conversation in both tables by conversation
   id, not by the state's stored id;
3. the state is written with `WHERE state_version = :read_version` in the same transaction, so a
   turn that read a stale version rolls back completely, its preview included
   (`CONVERSATION_CHANGED`; the message can be sent again).

Decision (Option C): keep the design, add a permanent regression test, add no trigger and leave
`pending_actions` unchanged.

`tests/test_chat_purchase_races.py` (10 tests; result: 10 passed, about 5–6 s), real threads against the real service:

| Test | What it proves |
|---|---|
| `test_simultaneous_purchase_and_sale_or_repayment_leave_one_preview` (purchase vs sale, purchase vs repayment) | Requests released together, 6 runs each: one open preview, and the state points at it |
| `test_simultaneous_new_sale_and_new_purchase_beside_an_open_purchase` | Two new requests beside an open purchase preview, 6 runs: the old preview is superseded and the state stays consistent |
| `test_purchase_first_then_sale_or_repayment_waits_and_replaces_it` (sale, repayment) | Forced order: the purchase turn pauses after inserting its preview, before commit. The other request cannot finish meanwhile; afterwards it replaces the purchase preview |
| `test_sale_or_repayment_first_then_purchase_waits_and_replaces_it` (sale, repayment) | The reverse order, the same proof |
| `test_a_stale_state_write_rolls_back_the_new_preview_and_a_retry_succeeds` (purchase, sale) | A stale conditional write rolls back the preview it inserted; sending the message again creates exactly one |
| `test_direct_database_writes_are_guarded_in_one_direction_only` | Documents the limitation: a raw insert can add a sale preview beside a purchase preview; the reverse raw insert is refused |

Reliability: the forced-order tests use events, not fixed sleeps. They check outcomes (which
preview survived, which was superseded), not timings: the held turn waits up to 0.3 s only to see
whether the other request could finish, which it must not. The file passed 10 runs in a row
(5.3–6.3 s each). A check against a deliberately broken safeguard (run from the scratchpad with an
in-memory patch that stops sales and repayments from replacing purchase previews; no repository
code changed) made 5 of the 10 tests fail, so they detect that bug.

**Known limitation:** a write that bypasses the app (a script or a manual SQL insert) can add a
sale or repayment preview beside an open purchase preview, because `pending_actions` has no
trigger, by decision. Every app path goes through a turn, so the app never does this.

### Demo scenarios (chat purchases)

1. "I bought 10 kg rice from Sharma Traders for 400", then "200", then "cash": the purchase card
   shows ₹200 still to pay and stock after 20 kg. Nothing is saved until "yes" or Confirm.
2. "मैंने शर्मा जी से 10 किलो चावल 400 रुपये में खरीदा" (with "चावल" as a confirmed alias of
   Rice), then "200 रुपये नकद", then "हाँ": saved as part paid. Telugu: "నేను శర్మ నుండి 10 కిలోలు
   బియ్యం 400 రూపాయలకు కొన్నాను", then "400 UPI", then "అవును".
3. "cash sale of 120", then "I bought 5 kg rice for 250": the sale preview is replaced; the old
   sale can no longer be confirmed.
4. "I bought 5 kg rice for 250", "100": asked "cash or UPI?", never assumed.

## Module 3: shop finances: expenses and the finances report (implemented 2026-12-10, awaiting review)

Started 2026-12-10 after the approval of the revised execution sequence. Manual verification of
Modules 1 and 2 was deferred by that approval because it was not possible at the time; every
manual check is still **PENDING** (see the combined checklist at the end of this section).
Details: `docs/architecture.md`, "Round 3, Module 3".

### What already existed and was reused (not rebuilt)

The L2 `expense` intent and its lexicon words (Module 2), the audit service and idempotency
helpers (Module 1), the business-day helpers and the outstanding calculation (Round 2 reports),
purchases with their paid and outstanding amounts (Module 2), and the chat preview protocol and
one-open-preview rule (chat purchases, Option C).

### Decisions taken in this module (explained before each stage; awaiting review)

1. An expense is money already paid out, in cash or UPI. The method is required and never
   assumed; unpaid bills are out of scope. Stock bought for resale is a purchase, not an expense.
2. Fixed categories: rent, electricity, salary, transport, maintenance ("Repairs"), supplies ("Shop supplies"),
   other; an optional note keeps the detail.
3. The Round 2 daily summary (`/api/reports/daily`) is unchanged. Money going out is reported by
   a new endpoint, `/api/reports/finances`, instead of new daily-summary fields.
4. No profit figure: purchases are stock bought, not the cost of goods sold. Net figures are
   "recorded movement", never "cash in hand".
5. New tables only (0009, 0010). No Round 2 table is changed; no table is rebuilt. 0010 adds one
   trigger to the Round 3 `pending_purchases` table (a new trigger, not a rebuild).
6. Customer deactivation (Day 1 plan: "if approved") was never approved and is **not built**.

### What was built, stage by stage

| Stage | Built | Focused tests (result when the stage finished) |
|---|---|---|
| 1. Expenses | `modules/expenses/` (model, service, schemas, router); migration `0009_expenses` (append-only and same-shop triggers; downgrade refuses with rows); preview, confirmed idempotent commit, list, get, reversal preview and commit; audit events | `test_expenses.py` 19 passed, `test_migration_0009.py` 3 passed; neighbouring migration, audit and purchase tests 95 passed |
| 2. Finances report | `reports/finances.py` and `GET /api/reports/finances?from=&to=` | `test_finances_report.py` 9 passed |
| 3. Chat expenses | `assistant/expense_flow.py`, `assistant/pending_expenses.py`, `PendingExpense` model, migration `0010_pending_expenses`, dialogue / service / schemas / router wiring, en/hi/te replies, `lexicon.EXPENSE_CATEGORY_WORDS` | `test_chat_expenses.py` 30 passed, `test_migration_0010.py` 3 passed, `test_l2_chat.py` 12 passed (6 rewritten, see below) |
| 4. Frontend | `ExpensesScreen.tsx` (`#/expenses`, linked from the dashboard), "Money in and out" card, `PendingExpenseCard.tsx` in the chat, `src/lib/expenses.ts`, types, API calls, en/hi/te strings | `ExpensesScreen.test.tsx` 3 passed, `ChatScreenExpense.test.tsx` 4 passed |

### Financial calculations (all integer paise; every source is append-only with negated reversal rows)

- Cash collected = Σ cash part of sales and their reversals + Σ cash repayments and their
  reversals, in the business days of the range. UPI the same. Equal to the daily summary for one
  day (`test_money_in_and_out_by_method_with_balances`).
- Expenses = Σ `amount_paise` (expenses and reversals) with `spent_on` in the range, by method and
  by category. Paid to suppliers = Σ `paid_paise` of purchases and reversals with `purchased_on`
  in the range, by method.
- Net cash movement = cash collected − cash expenses − cash paid to suppliers (UPI the same). It
  can be negative. It is not cash in hand: opening cash, withdrawals and unrecorded movements are
  unknown.
- Customers owe = the Round 2 outstanding total now. Owed to suppliers = Σ (total − paid) over all
  purchases now (unpaid amounts as recorded; later supplier payments are not tracked).

### Database changes

| Migration | Adds | Existing tables |
|---|---|---|
| `0009_expenses` | `expenses` + index `ix_expenses_shop_date`; triggers `trg_expenses_no_update`, `trg_expenses_no_delete`, `trg_expenses_same_shop` | None changed: a test upgrades a populated 0008 database and compares every row and every existing schema object |
| `0010_pending_expenses` | `pending_expenses` + partial unique index `uq_pending_expenses_one_live`; triggers `trg_pending_expenses_one_open_preview`, `trg_pending_expenses_same_shop`, and `trg_pending_purchases_no_open_expense` on `pending_purchases` | `pending_actions` schema identical (tested); `pending_purchases` keeps every existing object, gaining only that trigger (tested); a sale preview waiting during the upgrade is confirmed afterwards (tested) |

### API changes

New: `POST /api/expenses/preview`, `POST /api/expenses`, `GET /api/expenses`,
`GET /api/expenses/{id}`, `POST /api/expenses/{id}/reversal/preview`,
`POST /api/expenses/{id}/reversal`, `GET /api/reports/finances`,
`POST /api/assistant/expense-actions/{id}/confirm|cancel`. Changed: chat responses may include
`conversation.pending_expense` and `expense_result`, left out when empty (Round 2 responses keep
their exact shape, tested). Unchanged: `/api/reports/daily` and every Round 2 endpoint.

### Behaviour changed from Module 2

In Module 2, expense language got "Recording expenses … is not available yet. Nothing was saved."
Module 3 replaces that reply (`EXPENSE_NOT_SUPPORTED` removed from en/hi/te) with the expense
flow. The L2 rule is unchanged: expense language is never turned into a sale, and nothing is saved
without an explicit yes. Six tests in `test_l2_chat.py` that pinned the old reply were rewritten
to assert that rule instead (`test_expenses_are_never_sales_and_save_nothing_before_yes` ×5,
`test_an_expense_during_a_sale_is_never_added_to_the_sale`). Like a purchase, an expense message
during a sale entry replaces that entry. The Module 2 demo scenario 4 above is historical.

### Bugs found during Module 3

| # | Bug | Root cause | Fix | Evidence |
|---|---|---|---|---|
| M3-1 | Asked "what was this expense for?", answering "rent" restarted the expense and lost the amount and method already given | "rent" is an expense word, so the reply matched the `expense` intent branch (start a new expense) before the answer handler | While an expense is being collected, an expense-word reply is the answer; only a message with both a category and an amount starts a new expense (`expense_flow.is_complete_request`) | `test_two_categories_are_asked_about_never_guessed` (failed before the fix: no preview after "rent") |
| M3-2 | The 0009 migration test failed once 0010 existed | It compared schemas after upgrading to `head`, which then included 0010's objects | The test upgrades to `0009_expenses` exactly (test-only fix) | `test_upgrade_from_0008_keeps_every_row_and_every_schema` |
| M3-3 | oxlint warning (fast refresh) in `ExpensesScreen.tsx` | A helper function was exported from a component file | Moved `categoryLabel` to `src/lib/expenses.ts` | oxlint: no warnings |

### Tests actually run (2026-12-10)

| Suite | Result |
|---|---|
| Backend full suite (`.\.venv\Scripts\python.exe -m pytest`) | **2,443 passed in 193.03s, 0 failed, 0 skipped** (2,379 before Module 3 + 64 new) |
| New backend files | `test_expenses.py` 19, `test_finances_report.py` 9, `test_chat_expenses.py` 30, `test_migration_0009.py` 3, `test_migration_0010.py` 3: 64 passed |
| Frontend `npm test` | **205 passed, 21 files** (198 before + 7 new) |
| oxlint / build | no warnings / successful |

### Bug status after Module 3

| # | Issue | Status | Evidence |
|---|---|---|---|
| L2 | Expenses and purchases are read as sales | **Fixed**: purchases and expenses can both be recorded, in forms and in the chat | `test_chat_expenses.py`, `test_l2_chat.py`, `test_chat_purchases.py` |
| L5, L6 | Open shop endpoints; no same-shop check on Round 2 tables | Open, Module 4. New Module 3 tables have same-shop triggers | `test_a_reversal_must_belong_to_the_same_shop`, `test_migration_0010.py` |
| L7 | Ledger dates are always server time | Partly fixed: purchases and expenses take a date (never in the future); ledger sales still use server time | `EXPENSE_DATE_IN_FUTURE` tests |
| Others | As in "Bug status after chat purchases" | Unchanged | — |

### Known limitations

- No reversal button on the Expenses screen (as on the Purchases screen): reversal is through
  `POST /api/expenses/{id}/reversal`. In the chat, say "no" before confirming.
- Chat expenses are dated today; back-dated expenses use the Expenses screen.
- A chat expense needs an expense word ("expense", "rent", "kharcha", "किराया", "అద్దె", …).
  "auto 200" alone is not an expense; "transport expense 200" is.
- Expenses and purchases count on their own date, and their reversals keep that date; ledger
  reversals count on the day recorded. A report for an earlier period can therefore change when
  an old expense or purchase is corrected.
- No profit, no cost of goods sold, no opening cash balance; "net movement" is recorded
  movement only. Unpaid bills and later supplier payments are not tracked.
- The dashboard's daily summary does not show expenses (unchanged Round 2 report); the dashboard
  links to the Expenses screen, which shows money in and out.
- One-direction database guard (Option C): a direct database write could add a sale or
  repayment preview beside an open purchase or expense preview; the app cannot.
- Customer deactivation is not built (never approved).
- Hindi and Telugu replies, UI strings and category words need a native speaker's review.

### Combined manual verification checklist (Modules 1–3): all PENDING

| Check | Status |
|---|---|
| Browser: the stock card in the chat (Module 1) | **PENDING** |
| Browser: the Purchases screen, chat sale item rows and the chat purchase card (Module 2) | **PENDING** |
| Browser: the Expenses screen, the "Money in and out" card and the chat expense card (Module 3) | **PENDING** |
| Docker: deploy migrations 0006–0010 on the Docker volume's database, **after backing it up** (migrations apply automatically on start) | **PENDING** |
| Language review: Hindi and Telugu replies, UI strings and lexicon / category words (Modules 1–3) | **PENDING** (needs a native speaker) |
| Sarvam zero data retention: written confirmation of what it covers | **PENDING** |

### Demo scenarios (Module 3)

1. Chat: "paid rent 5000 in cash": the expense card shows Rent, ₹5,000 (cash), today. "yes"
   saves it once. Hindi: "किराया 5000 दिया", then "नकद", then "हाँ". Telugu: "అద్దె 5000 కట్టాను",
   then "నగదు", then "అవును".
2. "salary expense 3000": asked "cash or UPI?", never assumed.
3. "rent and electricity expense 9000 cash": asked which one; "rent" completes it.
4. Expenses screen: Rent, ₹8,000, cash → Review → Confirm; "Money in and out" shows the expense
   next to money collected, with "not cash in hand" and "not profit".
5. "cash sale of 120", then "rent expense 8000 cash": the sale preview is replaced; only the
   expense card remains.

## Module 4: authentication, users and audit of Round 2 operations: scope reconciliation (2026-12-10, written before implementation)

This section was written before any Module 4 code changed and is kept as the record of the plan.
What was built is in the next section.

**Baseline before Module 4 (2026-12-10):** backend `pytest` 2,443 passed in 202.18s, 0 failed,
0 skipped; frontend `vitest run` 205 passed (21 files), run while the backend suite was running,
with no failure.

### 1. What Module 4 is supposed to deliver (Day 1 plan, approved 2026-12-10)

- Users and server-side sessions: `users(shop_id, username, password_hash, is_active)`,
  `sessions(token_hash, user_id, expires_at, revoked_at)`.
- Passwords: standard-library `hashlib.scrypt`, a unique salt per password, constant-time
  verification (approved decision 4).
- Session token in an HttpOnly, SameSite cookie, stored only as a hash, revocable; an Origin
  check on writes.
- `get_shop_id` reads the session; a mismatched `X-Shop-Id` is refused with 403.
- `POST /api/auth/login`, `POST /api/auth/logout`, `GET /api/auth/me`, and a script that creates
  the first owner, asking for the password (never hardcoded).
- Audit events for login, logout and failed logins; `actor_user_id` filled in.
- Fix L5 (open shop listing and creation) and L6 (no same-shop database check on Round 2 tables).
- Audit of Round 2 operations (Module 1 note: customer edits, sales, repayments and reversals
  are not audited).
- Tests: every route listed and each protected one returns 401 without a login; cross-shop
  access on every resource; spoofed `X-Shop-Id`; expired and revoked sessions; hashes never
  returned or logged. Test fixtures log in per shop.

### 2. Already implemented (reused, not rebuilt)

- `audit_events` with `actor_user_id` (empty) and nullable `shop_id` for failed logins (0006).
- Audit for every Round 3 write (products, stock, purchases, expenses).
- Idempotency and duplicate protection on every confirmed write: Round 2 ledger keys, the shared
  `find_replay` / `commit_or_conflict`, the chat's atomic confirmation, plus concurrency tests.
- Shop scoping of every query through the single `ShopId` dependency (10 routers).
- Same-shop triggers on every Round 3 table.

### 3. Partly implemented

- Shop isolation: every query is filtered by shop, but the shop is chosen by the client.
- Audit: Round 3 writes only; `actor_user_id` is always empty.
- L6: same-shop triggers on Round 3 tables, none on Round 2 tables.

### 4. Remaining

Users, sessions, login / logout / me, password hashing, the owner script, session-based
`get_shop_id`, shop endpoints locked down (L5), the Origin check, login audit events, audit of
Round 2 writes, actor ids, a frontend login screen and logout, and the authorization test sweep.

### 5. Affected parts

- Tables: new `users`, `sessions` (additive migration 0011). Round 2 tables are unchanged unless
  L6 triggers are approved.
- Services: `shops/dependencies` (`get_shop_id`), `customers/service`, `ledger/service`,
  `assistant/pending.py` (audit rows), `voice/limits` (keyed by the signed-in shop).
- APIs: every business route needs a session. `/api/health` and `/api/capabilities` stay open.
- Frontend: `api/client.ts` (401 handling), a new login screen, and logout.
- Tests: `tests/api.py` `headers()`, the `client` fixture, and 21 files that create shops through
  `POST /api/shops`.

### 6. Round 2 contracts that must stay unchanged once signed in

Request and response bodies of customers, ledger, reports (daily summary), assistant and voice;
confirmation, cancellation and idempotency semantics; `pending_actions` (no trigger, no rebuild);
every existing row; migration history 0001–0010.

### 7. Decisions (asked before implementation; approved by the user 2026-12-10)

1. **Login is always required** on every business endpoint (session cookie, HttpOnly, SameSite;
   `X-Shop-Id` must match the session or 403; a frontend login screen; owners created by a
   script that asks for the password).
2. **L6: add two additive `BEFORE INSERT` triggers** on the Round 2 tables `transactions` and
   `customer_aliases` (no rebuild, existing rows untouched, `pending_actions` excluded).
3. **L5: shops and owners are created only by the command-line script.** `GET /api/shops`
   returns only the signed-in shop; `POST /api/shops` is removed.

## Module 4: implemented (2026-12-10, awaiting review)

Built in five stages on the reconciled scope and the three decisions above. Nothing is committed.
*This section is the state before the verification pass; the corrections that followed, and the
statements they supersede, are in "Module 4: corrections after the verification pass" below.*
Every manual check is **PENDING** (combined checklist at the end). Details:
`docs/architecture.md`, "Round 3, Module 4".

### Stages

| Stage | Built | Focused tests when the stage finished |
|---|---|---|
| 1. Users, passwords, sessions | `modules/auth/` (models, `passwords.py`, `service.py`, `throttle.py`, `dependencies.py`, `router.py`), migration `0011_users_sessions`, `scripts/manage_users.py`, settings `AUTH_*`, Dockerfile copies the script | `test_auth.py` 26 + `test_migration_0011.py` 2: **28 passed in 3.15s** |
| 2. Login required, shop from the session | `get_shop_id` from the session (403 `SHOP_ACCESS_DENIED`), router-level session dependency, `GET /api/shops` own shop only, `POST /api/shops` removed, `core/origin.py`; test fixtures sign in | `test_authorization.py` **17 passed in 7.15s**; full suite 6 failures found and fixed (below) |
| 3. Audit of Round 2 writes, actors | Ledger and customer services audit in the same transaction; `audit.record` takes the actor from the session | `test_round2_audit.py` 9 + `test_inventory.py` 32: **41 passed in 8.90s** |
| 4. L6 triggers | Migration `0012_round2_same_shop_triggers` | `test_migration_0012.py` **3 passed**; `alembic check`: no new operations |
| 5. Frontend sign-in | `src/features/auth/` (`useAuth`, `SignInScreen`), `client.ts` (`getMe`, `signIn`, `signOut`, `onSignedOut`), `lib/conversationStorage.ts`, header shop name and Sign out, en/hi/te strings, Vite `changeOrigin: false` | `SignIn.test.tsx` 7 + `App.test.tsx` 3: **10 passed** |

### Files

- New backend: `app/modules/auth/{__init__,models,passwords,service,throttle,dependencies,router}.py`,
  `app/core/origin.py`, `alembic/versions/0011_users_sessions.py`,
  `alembic/versions/0012_round2_same_shop_triggers.py`, `scripts/manage_users.py`, tests
  `test_auth.py`, `test_authorization.py`, `test_round2_audit.py`, `test_migration_0011.py`,
  `test_migration_0012.py`.
- Changed backend: `app/main.py`, `app/core/config.py`, `alembic/env.py`, `app/modules/shops/{deps,router,models}.py`,
  `app/modules/audit/service.py`, `app/modules/ledger/service.py`, `app/modules/customers/{service,router}.py`,
  `app/modules/voice/limits.py` (comment), `Dockerfile`; tests `conftest.py`, `api.py`, `assistant_helpers.py`
  and 21 test files moved from `POST /api/shops` / raw `X-Shop-Id` to signed-in shops.
- New frontend: `src/features/auth/{useAuth.ts,SignInScreen.tsx,SignIn.test.tsx}`, `src/lib/conversationStorage.ts`.
- Changed frontend: `src/App.tsx`, `src/App.test.tsx`, `src/api/client.ts`, `src/api/types.ts`,
  `src/i18n/strings.ts`, `src/features/assistant/ChatScreen.tsx` (storage helper moved), `vite.config.ts`.
- Docs: `docs/architecture.md`, `docs/providers.md` (notes), this log, the question bank, the revision
  guide (HTML and PDF), `CLAUDE.md`, `AGENTS.md`, `README.md` (sign-in setup and security lines only).

### API changes

| Endpoint | Request | Response |
|---|---|---|
| `POST /api/auth/login` (open) | `{"username", "password"}` (extra fields refused) | 200 `{"user_id", "username", "shop_id", "shop_name"}` + `Set-Cookie: ds_session=…; HttpOnly; SameSite=Lax; Path=/api; Max-Age=43200`; 401 `LOGIN_FAILED` (same for unknown user, wrong password, inactive user); 429 `LOGIN_LOCKED`; 503 `LOGIN_BUSY` + `Retry-After: 2` when 68 logins are already admitted (added 10 December 2026) |
| `POST /api/auth/logout` (open) | none | 204 always; revokes the session if there is one; clears the cookie |
| `GET /api/auth/me` | cookie | 200 as login; 401 `NOT_AUTHENTICATED` |
| `GET /api/shops` | cookie | `[ {id, name, created_at} ]` with only the signed-in shop (same shape as before) |
| `POST /api/shops` | — | removed (405); shops come from `scripts/manage_users.py` |
| Every other business endpoint | cookie; `X-Shop-Id` optional and must be the session's shop | bodies unchanged; 401 `NOT_AUTHENTICATED` without a live session; 403 `SHOP_ACCESS_DENIED` for another shop |
| Any POST / PUT / PATCH / DELETE | `Origin`, if sent, must be a configured origin or the request's own host | 403 `ORIGIN_NOT_ALLOWED` otherwise |

### Validation and business rules

- Username: trimmed, lowercased, 3–32 characters of `a-z 0-9 . _ -`, starting with a letter or
  digit; unique across shops (`USERNAME_INVALID`, `USERNAME_TAKEN`). Password: 8–128 characters,
  not only spaces (`PASSWORD_TOO_WEAK`). A user needs an existing shop (`SHOP_NOT_FOUND`).
- Session: 12 hours from login (absolute), revoked by logout, password reset or deactivation.
- Lockout: 5 failures for one username in 15 minutes refuse further attempts (even correct ones)
  until the oldest failure is 15 minutes old; a success clears the count. *(As first built,
  simultaneous attempts could exceed this; corrected below.)*
- Audit: what is listed in `docs/architecture.md`; replays, refusals and failed writes add no event.

### Behaviour changed from Modules 1–3 (all from the approved login decision)

- Unauthenticated calls to business endpoints: previously served (shop 1 or `X-Shop-Id`), now 401.
- `X-Shop-Id` of another shop: previously served that shop (or 404 `SHOP_NOT_FOUND` when it did
  not exist), now 403. `test_shop_isolation.py::test_unknown_shop_is_rejected` was updated to say so.
- `actor_user_id` was always empty (Module 1); now the signed-in user.
  `test_inventory.py::test_every_stock_change_is_audited` was updated.
- Round 2 sales, repayments, reversals and customer changes now add audit events.

### Bugs and problems found during Module 4

| # | Problem | Root cause | Fix | Evidence |
|---|---|---|---|---|
| M4-1 | An owner could not be created in Docker | The backend image copied `app/` and `alembic/` only, not `scripts/` | Dockerfile copies `scripts/manage_users.py` | Dockerfile; **Docker not run (PENDING)** |
| M4-2 | The planned Origin check would have refused every write from a phone on the LAN | The Vite proxy rewrote `Host` (`changeOrigin: true`), so a LAN origin never matched the request host | `changeOrigin: false`; the check accepts an origin equal to the request's own host | `test_writes_from_the_app_itself_are_allowed` (LAN case) |
| M4-3 | A route sweep over `app.routes` found no endpoints | FastAPI 0.165 keeps included routers nested (`_IncludedRouter`) | Routes are enumerated from the OpenAPI schema; a count assertion (62) catches drift | `test_the_route_list_is_complete` |
| M4-4 | `test_migration_0005.py::test_downgrade_is_refused_when_upi_exists` could no longer run | It ran today's API on a 0005 database; the API now needs `users` (and audits into `audit_events`) | The UPI row is inserted with SQL at 0005; the assertion (downgrade refused, nothing changed) is unchanged | the test |
| M4-5 | Three migration tests could not downgrade below 0011 | The signed-in test client creates an owner, and 0011 refuses to drop users | Test-only `forget_test_users` before those downgrades (models restoring a backup) | `test_migration_0008.py`, `test_migration_0010.py` |
| M4-6 | A raw-ASGI voice test got 401 | It sent no cookie | The test sends the session cookie | `test_a_dropped_upload_fails_quietly` |
| M4-7 | My scripted edit put import lines inside function signatures in 8 test files | The insertion heuristic matched a closing `)` of a `def` | Fixed by hand-checked moves; every test file compiles | full suite |
| M4-8 | One sign-in test failed at first | The test's mock lacked `GET /ledger/transactions` (500 instead of 401) | Mock added (test-only) | `SignIn.test.tsx` |

### Tests actually run

| Run | Result |
|---|---|
| Baseline before Module 4 | backend 2,443 passed in 202.18s; frontend 205 passed (21 files) |
| Backend after stage 2 (first run with login required) | 6 failed, 2,465 passed in 202.52s (the six above, M4-4 to M4-6 and the unknown-shop change) |
| Backend after stage 3 | 1 failed, 2,487 passed in 204.67s (the actor assertion, updated) |
| Backend under load (frontend suite running six times beside it) | 2,500 passed in 683.70s |
| Backend final (`.\.venv\Scripts\python.exe -m pytest`) | **2,500 passed in 225.34s** (0 failed, 0 skipped) |
| Frontend final (`npm test`) | **212 passed, 22 files** (205 + 7 new) |
| `npm run lint` (oxlint) / `npx tsc -b` / `npm run build` | exit 0, no warnings / no errors / built successfully |

### Module 3 frontend anomaly (carried forward): still unresolved

In Module 3 one concurrent run reported 1 failed, 204 passed; the failing test's name was lost
because the output was filtered. Investigated in Module 4, with every run's full output kept:
- 6 runs while the backend suite ran: all 212 passed. 4 runs with all 22 CPU cores saturated: 3
  passed (212); 1 could not start Vitest's workers ("Timeout waiting for worker to respond") and
  ran no tests: a different failure, not the original one.
- Per-test durations (normal load): the slowest test takes 1.40 s; about a dozen take 0.9–1.4 s.
  Vitest's default per-test limit is 5 s. In the anomalous run the backend took 8.7 times longer
  than usual, so a test over about 0.6 s could exceed 5 s.
- Conclusion: most likely a per-test timeout under extreme load, **not proven**. It stays open.
  Mitigation proposed, not applied: run the frontend suite alone, always keep full output, and
  optionally raise `testTimeout` (needs your decision).

### Expense category wording (carried forward item): checked

The code is consistent: stored values `maintenance` and `supplies`, shown in English as "Repairs"
and "Shop supplies" (frontend strings and chat replies). The documents mixed stored values and
labels; they now all say maintenance ("Repairs") and supplies ("Shop supplies"). No code change.

### Known limitations

- Local HTTP: the cookie is `Secure` only with `AUTH_COOKIE_SECURE=true` (use HTTPS beyond a
  trusted network). No MFA, one owner role per shop, no in-app password change.
- Lockout and voice limits are in memory per backend process (reset on restart).
- Failed logins for unknown usernames are audited with no shop, so no owner sees them in the API.
- An existing database (including Docker's) needs an owner created with the script before use.
- `README.md` was updated only for sign-in; its Round 2 description of other features (for
  example inventory and expenses listed as planned) is not brought up to date.
- Earlier limitations of Modules 1–3 stand.

### Bug status after Module 4

| # | Issue | Status | Evidence |
|---|---|---|---|
| L5 | Shop listing and creation are open | **Fixed**: own shop only; creation only by the script | `test_shops_list_only_the_signed_in_shop_and_cannot_be_created` |
| L6 | No same-shop database check on Round 2 tables | **Fixed** for `transactions` and `customer_aliases` (0012); `pending_actions` stays app-protected by decision | `test_migration_0012.py` |
| Module 1 note | Round 2 operations not audited | **Fixed** | `test_round2_audit.py` |
| L7 | Ledger dates are server time | Partly fixed (unchanged in Module 4) | — |
| L9–L11, Bug 17 | CI and browser tests; containers as root; AGENTS.md copy; registry comment | Unchanged | — |

### Combined manual verification checklist (Modules 1–4): all PENDING

| Check | Status |
|---|---|
| Browser: the stock card in the chat (Module 1) | **PENDING** |
| Browser: the Purchases screen, chat sale item rows and the chat purchase card (Module 2) | **PENDING** |
| Browser: the Expenses screen, the "Money in and out" card and the chat expense card (Module 3) | **PENDING** |
| Browser: sign in, wrong password, lockout, sign out, a second shop seeing none of the first shop's data, the session ending after 12 hours (Module 4) | **PENDING** |
| Phone on the LAN through the Vite proxy: sign in and save a sale (Module 4, Origin check) | **PENDING** |
| Docker: back up the volume's database, deploy migrations 0006–0012, create the owner with `docker compose exec backend python scripts/manage_users.py create-owner --shop-id 1 --username …`, sign in, check existing data | **PENDING** |
| Language review: Hindi and Telugu replies, UI strings and lexicon / category words (Modules 1–3) and the sign-in strings (Module 4) | **PENDING** (needs a native speaker) |
| Sarvam zero data retention: written confirmation of what it covers | **PENDING** |
| Module 3 frontend test anomaly | **UNRESOLVED** (see above) |

## Module 4: corrections after the verification pass (2026-12-10, awaiting review)

You asked for a focused verification pass on Module 4. It used throwaway probe tests in a temporary
folder (not in the repository) and found four problems and some overstated claims. You approved the
corrections on 2026-12-10. Nothing is committed. Module 4 is **not** approved yet.

### What the verification pass found

| # | Finding | Evidence | Status |
|---|---|---|---|
| M4-9 | Concurrent wrong passwords bypassed the lockout | Probe: 20 simultaneous wrong passwords, all 20 evaluated, no 429. Cause: the count was checked, the password verified (about 0.37 s at production cost), and only then the failure recorded | **Fixed** |
| M4-10 | Lockout memory grew without bound | Probe: 50 usernames of 2,008 characters each stored; entries were only trimmed when the same username was tried again; each failure also wrote an audit row, and every refused attempt while locked wrote another | **Fixed** |
| M4-11 | Nothing made production use a Secure cookie | `auth_cookie_secure` defaulted to false; no startup check; no `AUTH_*` in `.env.example` | **Fixed** |
| M4-12 | `create-shop` could create duplicate shops | Probe: running it twice with the name "Lakshmi" made shops 2 and 3 | **Fixed** |
| Doc | "After expiry" was claimed for every route, but the repository test checked expiry on one route only | `test_revoked_and_expired_sessions_are_refused_everywhere` (before) | **Fixed**: the test now sweeps all 58 routes |
| Doc | The missing-`Origin` case had no explicit test | — | **Fixed**: explicit tests added, and the policy reviewed |

### Corrections

1. **Lockout** (`app/modules/auth/throttle.py`, `service.login`):
   - `begin()` checks the count and reserves the attempt in one locked step, before the password check; a success removes it.
   - The 5-in-15-minutes policy is unchanged.
   - Usernames that cannot exist (wrong format, or more than 64 characters typed) get `LOGIN_FAILED` at once: no lockout entry, no audit row, no hash.
   - Each username stores at most 5 timestamps; expired usernames are swept at most once a minute; at most 10,000 usernames are tracked (least recently tried dropped first).
   - A lockout writes one `locked` audit event instead of one per refused attempt.
2. **Production configuration** (`app/core/config.py`, `app/main.py`, `.env.example`):
   - With `APP_ENV=production`, the settings refuse to build unless `AUTH_COOKIE_SECURE=true` and every `CORS_ORIGINS` entry is `https://`, so the backend cannot start insecurely.
   - In development, an `https://` origin with an insecure cookie logs a warning at startup.
   - `.env.example` documents `APP_ENV` and every `AUTH_*` setting, with the development and production configurations separately.
   - Plain HTTP local development is unchanged.
3. **Shop creation** (`service.create_shop_with_owner`, `scripts/manage_users.py`):
   - Every check (name, username format and availability, password, duplicate name) runs before anything is written.
   - A shop name equal to an existing one (case and spacing ignored) gives 409 `SHOP_NAME_TAKEN`, unless `--allow-duplicate-name` is passed.
   - The shop and its owner are saved in one transaction; any failure rolls back both.
4. **Missing `Origin`** (`app/core/origin.py`):
   - Non-browser clients (no `Origin`, no `Sec-Fetch-Site`) are still allowed; they need a session anyway.
   - A write without `Origin` whose browser-set `Sec-Fetch-Site` is `cross-site` or `same-site` is now refused; `same-origin` and `none` pass.
5. **Owner script:**
   - The hidden `getpass` prompt stays the interactive default.
   - `--password-stdin` is documented, in the help text and the docstring, as for piping only.
   - If standard input is a terminal, the script warns that typing is not hidden.
6. **Tests:**
   - The expiry and revocation sweeps now each cover all 58 protected routes.
   - Explicit missing-`Origin` and `Sec-Fetch-Site` tests; simultaneous-login bursts; lockout memory; production startup; a Secure cookie over HTTPS; duplicate shops, the override, and rollback.

### Behaviour changes (intended)

- *(Superseded by the second correction pass below: simultaneous correct sign-ins are no longer refused.)*
  **More than 5 simultaneous sign-ins for one username** are refused (429), even with the right
  password, because each attempt is counted before it is known to be right. Without this, an
  attacker could send any number of guesses at once.
  - `test_concurrent_logins_each_get_their_own_session` previously used 8 simultaneous correct logins and failed after the fix. It now uses the limit (5), and the burst tests in `tests/test_auth.py` cover what happens above it.
  - Sign-ins one after another are unaffected.
- A write with no `Origin` and `Sec-Fetch-Site: cross-site` or `same-site`: now 403 (before: allowed).
- `create-shop` with an existing name: now refused (before: a second shop was created).
- `APP_ENV=production` without a Secure cookie or with `http://` origins: the backend no longer starts.

### Tests (corrections)

| Run | Result |
|---|---|
| `tests/test_auth.py` (focused) | **44 passed** in 5.23s (26 before) |
| `tests/test_authorization.py` + `tests/test_auth.py` | **67 passed** in 12.58s; the first run had 1 failure, explained under "Behaviour changes" |
| Backend full (`.\.venv\Scripts\python.exe -m pytest`) | **2,524 passed in 223.63s (0 failed, 0 skipped)** |
| Frontend `npm test` / lint / `tsc -b` / build | **212 passed, 22 files; oxlint no warnings; tsc clean; build successful** |

### Still open

- PDF pages 13–14 are **not visually inspected**. The text checks pass, but the browser pane
  could not display those pages (see the final report).
- Every manual check stays **PENDING**: browser checks for Modules 1–4, a LAN phone, the Docker
  deployment of 0006–0012 with a backup and the owner script, native Hindi and Telugu review, and
  Sarvam's written zero-data-retention confirmation.
- The Module 3 frontend anomaly stays **UNRESOLVED**.
- Not built: a shared lockout store for several workers, MFA, HTTPS termination.

## Module 4: second correction pass (2026-12-10, awaiting review)

Before approving, you asked for one more focused investigation. Nothing is committed, and Module 4 is
**not** approved.

### 1. Lockout semantics: only FAILED attempts count

**Problem.** The first correction counted every attempt before its password check, so more than
five *simultaneous correct* sign-ins were refused. That contradicts the approved policy, "five
FAILED attempts in 15 minutes".

**Design** (`app/modules/auth/throttle.py`, `service.login`):
- Per username, `begin` admits a password check only while `failures + checks in progress < 5`.
  Every check in progress might fail, so admitting more could let failures exceed 5.
- An attempt that can't be admitted yet **waits**; it is not refused. When a check in progress
  finishes, waiting attempts re-check. An attempt is refused (429) only when 5 failures are really
  recorded in the window.
- `finish` records the outcome: a failure adds one; a success clears the failures. It runs in a
  `finally`, so an unexpected error counts as a failure (fail closed).
- The login now reads the user, ends that database transaction, and only then hashes. No attempt
  holds the SQLite write lock during the 0.37 s hash any more; before, every check did.
- Sessions, cookies and audit events are unchanged: one `auth.login` per success, one
  `wrong_password` / `unknown_user` / `inactive_user` per evaluated failure, and one `locked` per
  lockout.

**No separate admission limit was introduced.** Attempts wait instead of being refused. A waiting
attempt holds a server worker thread for at most about 5 × 0.37 s per username before the username
is either locked (later attempts get an instant 429) or freed. A per-username or global cap on
*waiting* attempts would be the next step if worker-thread exhaustion became a concern; that needs
your decision.

**Tests** (`tests/test_auth.py`, `tests/test_authorization.py`):

| Test | What it proves |
|---|---|
| `test_simultaneous_wrong_passwords_are_capped_at_the_limit` | 20 at once: exactly 5 `LOGIN_FAILED`, 15 `LOGIN_LOCKED`; one `locked` event; nothing left in progress |
| `test_simultaneous_correct_logins_all_succeed` | 10 simultaneous correct logins: all 200, 10 distinct sessions, 10 `auth.login` events, no failures |
| `test_concurrent_logins_each_get_their_own_session` | 10 at once (restored above the limit; it was 8 originally and 5 after the first correction) |
| `test_a_mixed_burst_counts_only_failures_and_never_exceeds_five` | 12 wrong + 8 correct at once: invariants that hold for every order (see the flaky-test note below) |
| `test_successes_never_count_toward_the_lockout` | 4 failures, then 10 successes, are never refused |
| `test_the_throttle_protocol_waits_instead_of_refusing` | The 6th check waits rather than being refused; it is admitted after a success; it is refused only after 5 real failures |
| `test_an_unexpected_error_during_login_counts_as_a_failure` | Fail closed; the slot is released |

**A flaky test found, and its root cause.** In 15 repeated runs, one run failed in my first
version of the mixed-burst test. I reran until it failed again (run 30 of 40) and kept the output.
The first five checks admitted happened to be wrong passwords, so the username was really locked and
all eight correct passwords were refused. That is correct under the approved policy; my assertion
("at least one success") was wrong. It now asserts the invariants that hold for every order:
- no success at all means exactly 5 failures;
- failures ≤ 5 × (successes + 1);
- audit counts equal the outcomes.

After the fix, 40 repeated runs of the 6 lockout and login concurrency tests had 0 failures.

### 2. Shop creation under concurrency: a database guarantee (migration 0013)

**Finding.** On SQLite the earlier lookup was in fact already safe, because every transaction
begins with `BEGIN IMMEDIATE` and the second command waits for the first. But a lookup is not a
database guarantee, so a constraint was added.

**Design:**
- Migration `0013_shop_name_keys` adds the table `shop_name_keys`:
  - `name_key` is the **PRIMARY KEY**: the shop name with spacing collapsed and case folded;
  - `shop_id` → shops, UNIQUE;
  - `created_at`.
- `create_shop_with_owner` inserts the claim in the same transaction as the shop, its owner and
  both audit events. If two commands race, the second insert fails inside the database
  (IntegrityError), which is mapped to 409 `SHOP_NAME_TAKEN` with everything rolled back.
- The lookup before the insert remains only to give a clearer message, naming the shop that holds
  the name.
- The override `--allow-duplicate-name` is kept: it creates the shop without taking over an
  existing claim (`INSERT OR IGNORE`), and it claims a free name, so a later run without the
  override is still refused.
- **Backfill:** every existing shop name is claimed, oldest shop first. Existing duplicates are kept
  as they are, never renamed or deleted.
- The Round 2 `shops` table is unchanged. The downgrade drops only `shop_name_keys`, which holds no
  business data of its own.

**Tests:**

| Test | What it proves |
|---|---|
| `test_simultaneous_create_shop_calls_with_one_name_make_one_shop` | 4 threads released at once, with 4 spellings of one name: one OK, three `SHOP_NAME_TAKEN`, one shop, one owner |
| `test_the_database_refuses_a_duplicate_even_when_the_lookup_misses` | With the lookup disabled (a simulated race), the constraint alone refuses and everything rolls back; a raw SQL duplicate insert raises IntegrityError |
| `test_the_override_still_works_concurrently_and_never_frees_the_name` | Two simultaneous overrides both succeed and leave one claim; a later run without the override is refused; an override on a free name claims it |
| `test_two_create_shop_commands_run_at_once_make_one_shop` | Two real script processes: exit codes 0 and 1, one shop. The processes can't be forced to overlap exactly; the thread test and the lookup-disabled test carry the guarantee |
| `test_migration_0013.py` | Rows and schema kept; existing duplicates kept; the oldest is claimed; the downgrade restores the exact schema |

`alembic check` at 0013: "No new upgrade operations detected."

### 3. Missing `Origin` / CSRF: exact handling (no change in this pass)

| Request | Result | Test |
|---|---|---|
| No `Origin`, no `Sec-Fetch-Site` | allowed (API clients); still needs a session | `test_a_write_without_origin_from_a_non_browser_client_is_allowed`, `test_a_missing_origin_never_replaces_the_session` |
| No `Origin`, `Sec-Fetch-Site: cross-site` | 403 `ORIGIN_NOT_ALLOWED`, nothing saved | `test_a_browser_write_without_origin_is_judged_by_sec_fetch_site` |
| No `Origin`, `Sec-Fetch-Site: same-site` | 403 `ORIGIN_NOT_ALLOWED`, nothing saved | same |
| Same origin (a configured origin, or `Origin` = the request's own host) | allowed | `test_writes_from_the_app_itself_are_allowed` |
| Untrusted `Origin` (another site, a lookalike, `null`) | 403, nothing saved; login too | `test_a_write_from_another_website_is_refused_and_saves_nothing` |

### Tests (second pass)

| Run | Result |
|---|---|
| `pytest tests/test_auth.py tests/test_authorization.py` (after the lockout redesign) | **71 passed** in 13.59s |
| Lockout and login concurrency tests, repeated 15 times / then 40 times | 1 failure in 15 (a wrong assertion, explained above); after the fix 0 failures in 40 |
| Shop concurrency tests, repeated 10 times | 0 failures |
| `pytest tests/test_migration_0013.py` | **1 passed** |
| Backend full (`.\.venv\Scripts\python.exe -m pytest`) | **2,533 passed in 245.27s (0 failed, 0 skipped)** |
| Frontend `npm test` / lint / `tsc -b` / build | **212 passed, 22 files; oxlint no warnings; tsc clean; build successful** |

### Still open

- PDF pages 13 onward have **not been visually inspected**.
- **PENDING:**
  - browser checks for Modules 1–4;
  - a LAN phone;
  - the Docker deployment of **0006–0013**, after a backup, with the owner script;
  - native Hindi and Telugu review;
  - Sarvam's written zero-data-retention confirmation.
- The Module 3 frontend anomaly is still **UNRESOLVED**.

## Module 4: final verification and Sarvam ZDR (2026-12-10, awaiting review)

A consolidated check of Module 4 before the approval decision, and the new Sarvam confirmation.
No feature was added; two regression test groups were added. Module 4 is **not** approved.

### Sarvam ZDR

`Sarvam written ZDR confirmation: RECEIVED — effective 9 December 2026.` The project owner keeps
the email. Its scope and qualifications, matched to the code, are recorded in
`docs/architecture.md`, "Sarvam Zero Data Retention"; `README.md`, `docs/providers.md`,
`docs/voice-evaluation.md` and `docs/voice-demo-checklist.md` got dated notes (earlier text kept).

| Checked in the code | Finding |
|---|---|
| LLM | `POST https://api.sarvam.ai/v1/chat/completions`, `sarvam-105b`: listed (Sarvam 105B) |
| Speech-to-text | `POST https://api.sarvam.ai/speech-to-text`, `saaras:v4`, synchronous REST: listed (Saaras v4) |
| Text-to-speech | `POST https://api.sarvam.ai/text-to-speech`, `bulbul:v4-flash`: listed (Bulbul v4 Flash) |
| Any other Sarvam API | none: no batch / asynchronous jobs, streaming, translation, transliteration or Token Factory |
| Current `.env` | all three providers `sarvam`; only `SARVAM_LLM_MODEL=sarvam-105b` overridden (same as the default) |
| Caveat | models are settings; another `SARVAM_*_MODEL` value would leave the listed scope, and nothing refuses it *(fixed the same day: the model allowlist, next section)* |

Still true: Sarvam keeps usage metadata, metadata-only logs (up to 15 days) and the Sarvam 105B
serving cache (up to about two weeks); requests before 9 December 2026 (including the 29–30
November synthetic spot checks) follow the earlier settings. DukaanSaathi's own database,
conversation history, audit events, logs and backups are unaffected. Not done: an independent
audit of end-to-end retention, and a check of the Sarvam dashboard's data policy.

### Lockout and username normalization

- Verified in `throttle.py` and `service.login`: only failed checks are recorded; five within 15
  minutes lock the username (429 `LOGIN_LOCKED`); a success clears the failures; concurrent checks
  per username are admitted only while failures + checks in progress < 5, so concurrent wrong
  passwords cannot exceed five and correct ones wait instead of being refused.
- Normalization: the throttle key is the same `normalize_username` (strip, then lower-case) that the
  database lookup and `create_user` use. Capitalisation and surrounding whitespace (tabs, newlines,
  no-break and ideographic spaces) all land in one bucket. Lookalikes (full-width letters, a
  zero-width space, a Cyrillic letter, an inner space) fail the username pattern and are refused
  before the throttle: no bucket, no hash, and they never reach or unlock the real account.
- Regression tests added: `test_accepted_spellings_of_a_username_share_one_lockout_bucket`,
  `test_lookalike_usernames_never_create_a_bucket_or_unlock_anything` (4 cases),
  `test_usernames_are_stored_in_the_same_canonical_form`. No bug was found; no code changed.
- Limitations (unchanged, measured): the state is per process (several workers would each allow
  five failures) and a restart clears it. `login` is a synchronous route, so it runs in anyio's
  shared pool of 40 worker threads: up to 40 scrypt checks can run at once (about 128 MiB each;
  20 at once measured 2.5 GB peak), and attempts waiting on one username hold threads that every
  synchronous route shares. Many distinct usernames are not limited by the per-username rule. No
  admission limit was added; that needs the owner's decision. *(Decided and fixed the same day: the
  login admission gate, next section.)*

### Shop creation

- Added `test_two_engines_racing_past_the_lookup_still_make_one_shop`: two separate SQLAlchemy
  engines (separate SQLite connections), the lookup disabled, two spellings of one name released at
  once: one shop, `SHOP_NAME_TAKEN` for the other, one `shop.created` event, no orphan shop.
- Repeated: the six shop / migration tests 15 times, 0 failures. Existing tests already cover two
  real processes, the override, rollback of a failed owner creation, and the 0013 upgrade /
  downgrade.

### Authentication, authorization and CSRF (re-checked, no change)

62 routes: 4 open, 58 protected, each tested for no session, a forged cookie, revoked and expired
sessions, and another shop's `X-Shop-Id`. Cookie `ds_session`: HttpOnly, SameSite=Lax, Path=/api,
Secure from `AUTH_COOKIE_SECURE`. Triggers: `transactions` and `customer_aliases` have the same-shop
INSERT triggers; `pending_actions` has none. The Origin matrix and the script's hidden prompt and
`--password-stdin` warning are as documented in the second pass.

### Tests (final verification)

| Run | Result |
|---|---|
| Focused: `test_auth`, `test_authorization`, `test_shop_isolation`, `test_migration_0011/0012/0013` | 95 passed in 20.66s |
| Concurrency subset × 20 | 14 passed each time, 0 failures |
| Backend full | **2,540 passed in 234.50s (0 failed, 0 skipped)** |
| Frontend | **212 passed, 22 files; oxlint no warnings; tsc clean; build successful** |

### Still open

- **PENDING:** browser testing of Modules 1–4; LAN / phone testing; Docker deployment and migrations
  0006–0013 after a backup; owner creation with the script inside Docker; native Hindi and Telugu
  review; remaining integration and voice acceptance checks.
- **UNRESOLVED:** the Module 3 frontend anomaly.
- PDF: pages 13–17 rendered to images and inspected; section 24 and 25 headings moved to new pages (they were stranded at a page bottom); tables, borders, fonts and footers correct

## Module 4: login admission gate and Sarvam model allowlist (2026-12-10, approved design, awaiting review)

Both designs were proposed first and approved by the owner with these choices: 503 `LOGIN_BUSY`
with `Retry-After: 2`; 4 password checks at once; 64 waiting; no global login rate limit
(password spraying documented as a limitation); refuse startup for a non-covered Sarvam model,
never a silent fallback to mock. Module 4 is still **not** approved.

### Login admission (`backend/app/modules/auth/gate.py`, new)

- `POST /api/auth/login` is now `async`. `LoginGate.run` admits with one check-and-increment under a
  `threading.Lock`: at most 4 running, at most 64 waiting (an asyncio future each, no thread), at most
  68 admitted. Beyond that: 503 `LOGIN_BUSY`, `Retry-After: 2`, before any session, hash, lockout
  change or audit event. An admitted login runs the unchanged `service.login` (plus the `me` read) in
  a worker thread under a private one-token limiter, so the shared 40-token pool is never borrowed.
- Places are given back on every path (`finally`), including cancellation and timeouts while
  waiting or running; a cancelled running check keeps its place until its thread ends; a place
  handed to a waiter that is cancelled at that moment is passed on.
- Settings `AUTH_LOGIN_CONCURRENCY` (default 4, 1–16) and `AUTH_LOGIN_QUEUE` (default 64, 0–1024);
  `DomainError` gained an optional `headers` field (used only for `Retry-After`).
- Frontend: `LOGIN_BUSY` message in en / hi / te (Hindi and Telugu PENDING native review).
- Measured by hand (real cost N=2^17, scratch script, not CI): 40 simultaneous logins, all 200, in
  6.64 s; process peak 598 MiB (about 5 GB was possible before).
- Not added: a global login rate limit (a per-client limit is impossible behind the Vite proxy without
  trusted forwarding headers, and a global one would let one attacker block every owner).
  **Limitation:** password spraying across many usernames.

### Sarvam model allowlist (`backend/app/core/config.py`)

- `ZDR_MODELS`: `sarvam-105b`, `saaras:v4`, `bulbul:v4-flash`. A provider set to `sarvam` with any
  other model (case and spaces count) makes `Settings` fail: the backend does not start, and the
  message names the variable and the allowed value. Mock providers are not checked, so the three
  provider tests that build clients with other models still pass unchanged. The current `.env`
  (all three on Sarvam) loads unchanged.
- Found while testing: pydantic validation errors echoed the settings input (`input_value=…`), which
  could include the API key; `hide_input_in_errors=True` now hides it (tested).
- Wording: the direct `api.sarvam.ai` endpoints = the email's "Model APIs" is our interpretation,
  not separately confirmed with Sarvam (architecture, README, question bank, guide).

### Tests (login admission and allowlist)

| Test | Proves |
|---|---|
| `test_at_most_68_are_admitted_and_every_other_login_gets_503_at_once` | 100 correct logins at once: 68 admitted (4 running, 64 waiting), 32 × 503 with `Retry-After: 2`; no shared-pool thread in use; then 68 × 200; at most 4 checks ever |
| `test_overflow_never_touches_the_lockout_or_the_audit_log_and_a_later_login_succeeds` | 12 refused attempts: no lockout entry, no audit event, no hash, no cookie; the next login succeeds; four real failures still do not lock |
| `test_places_are_given_back_after_every_kind_of_outcome` | success, wrong password, unknown user, malformed name, 429, unexpected error: gate idle after each |
| `test_business_endpoints_keep_answering_during_a_login_burst` | with 68 logins held, 20 synchronous business requests at once all answer 200 |
| `test_unknown_usernames_and_correct_logins_never_hash_more_than_four_at_once` | 30 sprayed unknown names + 30 correct logins: at most 4 checks at once |
| `test_cancelled_or_timed_out_waiters_give_their_place_back` | cancellation and `fail_after` while waiting; queue places reusable; a third waiter refused |
| `test_a_failed_check_and_a_cancelled_running_check_give_their_place_back_only_when_done` | an error releases; a cancelled running check keeps its place until its thread ends |
| `test_a_place_handed_to_a_waiter_that_is_cancelled_at_that_moment_is_not_lost` (2 orders) | the hand-off race in both orders |
| `test_admission_holds_under_many_threads_and_event_loops_at_once` | 8 event loops × 25 logins: never more than capacity admitted or running |
| `test_the_defaults_are_four_running_and_sixty_four_waiting`, `test_the_gate_refuses_impossible_limits` | limits |
| `test_every_provider_on_sarvam_with_the_covered_models_starts` and 3 more in `test_config_and_db.py` (26 cases) | allowlist, env variables, mock ignored, key never printed |
| `SignIn.test.tsx` "a busy server says so" | the busy message |

Gate tests repeated 20 times: 12 passed every time. Backend full: **2,578 passed in 250.46s (0 failed, 0 skipped)**. Frontend: **213 passed, 22 files; oxlint no warnings; tsc clean; build successful**.

### Still open

- **PENDING:** browser testing of Modules 1–4 (including the busy message), LAN / phone testing, Docker
  deployment and migrations 0006–0013 after a backup, owner creation with the script inside Docker,
  native Hindi and Telugu review (now including `LOGIN_BUSY`), remaining voice acceptance checks.
- **UNRESOLVED:** the Module 3 frontend anomaly.
- PDF: the changed pages were rendered to images and inspected; section 27 starts on its own page

## Module 4 approved (2026-12-10)

The owner approved Module 4 after the login admission gate and Sarvam model allowlist report
(backend 2,578 passed, frontend 213 passed). The approval covers the implementation and its
automated tests. It does not mark any manual check as done:

- **Still PENDING:** browser testing of Modules 1–4, LAN / phone testing, Docker deployment and
  migrations 0006–0013 after a backup, owner creation with the script inside Docker, native Hindi and
  Telugu review, remaining voice acceptance checks.
- **Still UNRESOLVED:** the Module 3 frontend anomaly.
- Nothing is committed (the final push is planned for 13 December 2026).

## Day 2, Phase 1: QA defect D-01, the payment method is never assumed (2026-12-11, approved by the user 2026-12-11)

Found by the manual end-to-end QA run of 11 December 2026 (evidence kept outside the repository).

### Root cause

A Round 2 (2U) compatibility default, in three places:

- `RepaymentInput.method` in `ledger/schemas.py` defaulted to `"cash"`, so `POST /api/ledger/repayments`
  and its preview saved cash when a client sent no method;
- `ledger/service.py` `plan_repayment` and `record_repayment` had `method=PaymentMethod.CASH`;
- `RecordRepaymentScreen.tsx` started with `useState('cash')` and reset to cash.

The chat was already correct: it asks "cash or UPI?" and never holds a repayment preview without a method.

### Correction

| Where | Before | After |
|---|---|---|
| API (preview and save) | No `method` → saved as cash | No `method`, or any value other than `"cash"` / `"upi"` → 422, nothing saved |
| Ledger service | `method` defaulted to cash | `method` is a required keyword (no default) |
| Chat confirm (`pending.confirm`) | A payload without `method` fell through to the cash default | Uses the method that the stored preview showed the shopkeeper; if it showed none, refused (`INVALID_PAYMENT_METHOD`, nothing saved, reply "A payment is either cash or UPI.") |
| Payment form | Cash pre-selected | Nothing selected; Review shows "Choose cash or UPI." (existing en/hi/te string) and sends nothing until one is picked; the message clears on choosing |
| `RepaymentRequest.method` (TypeScript) | Optional | Required |

No migration and no data change. Existing repayment rows keep their method (0005 set every pre-UPI
repayment to cash). `pending_actions` is untouched. Round 2 sale behaviour is unchanged (`upi_paise`
still defaults to 0).

### Files changed

Backend: `app/modules/ledger/schemas.py`, `app/modules/ledger/service.py`, `app/modules/assistant/pending.py`;
tests `tests/api.py` (the helper now sends `"cash"` unless told otherwise; `method=None` leaves it out),
`test_upi_ledger.py`, `test_assistant_upi.py`, `test_repayments.py`, `test_concurrency.py`,
`test_customer_identity.py`, `test_migration_0005.py`, `test_reports.py` (comment only).
Frontend: `features/ledger/RecordRepaymentScreen.tsx`, `api/types.ts`, `i18n/strings.ts` (comment only),
tests `RecordRepaymentScreen.test.tsx`, `Upi.test.tsx`.
Docs: `docs/architecture.md`, `CLAUDE.md`, `AGENTS.md`, this log, the question bank (section 39),
the revision guide (section 28) and its PDF.

### Tests

| Test | What it checks |
|---|---|
| `test_repayment_without_method_is_refused_not_saved_as_cash` (replaces `test_repayment_without_method_is_cash`) | Preview and save without `method` → 422 at `body.method`; balance and transaction list unchanged |
| `test_an_explicit_method_is_saved_exactly_as_given[cash/upi]` | Preview echoes the method; the saved row has it |
| `test_an_invalid_method_is_refused_by_the_preview_too[card/UPI/Cash/""/None/1]` | 422 on preview (save was already covered by `test_unknown_method_is_rejected`) |
| `test_the_service_has_no_cash_default` | `plan_repayment` and `record_repayment` have no default for `method` |
| `test_stored_repayment_preview_without_any_method_is_refused_not_saved_as_cash` | A stored chat preview with no method anywhere saves nothing |
| `test_preview_saved_before_2u_still_confirms_as_cash` (unchanged, still passes) | An old stored preview that showed "cash" still confirms as cash |
| Frontend: "starts with neither Cash nor UPI selected" | Both radios unchecked |
| Frontend: "refuses to review until a method is chosen, and sends nothing" | Message shown; no preview or save request |
| Frontend: "clears the message once a method is chosen and sends exactly that method" | UPI sent; one request only |

Three existing frontend tests and five backend tests that relied on the default now choose or send
the method explicitly.

Results (run 2026-12-11): repayment-related backend files 137 passed; full backend
**2588 passed in 274.03s (0:04:34)** (0 failed, 0 skipped); frontend **216 passed (22 files)**; `npm run lint`
no warnings; `npx tsc -b` clean; `npm run build` successful.

### Still open

- Manual browser check of the Payment form: PASSED on 2026-12-11 (see the audit section below). PENDING: native review of the Hindi and Telugu message.
- The 422 for a missing method uses FastAPI's `{"detail": [...]}` format, not the `{"error": ...}`
  envelope (QA defect D-08, still open).
- Any external API client that omitted `method` now gets 422 (intended).
- UNRESOLVED: the Module 3 frontend anomaly. All earlier manual checks stay PENDING.

### D-01 diff audit (2026-12-11)

The D-01 change was audited against the last commit (`9054c18`). Most of the diff in the files it
touches comes from earlier Round 3 work that predates D-01. In
`test_customer_identity.py`, `test_reports.py`, `test_upi_ledger.py` and `test_assistant_upi.py` every
hunk is D-01's own (one added `"method": "cash"`, one comment, one replaced test plus new tests, one new
test). In `types.ts` and `strings.ts` the only removed lines are the old optional `method?` and its
comment; the other ~500 added lines are the Module 1–4 types and strings. The non-D-01 removals in
`ledger/schemas.py` (`_Confirmation` moved to `core/confirmation.py`), `ledger/service.py` (`_insert`
now takes `now` for auditing), `tests/api.py` (session headers) and `test_migration_0005.py` (pinned
to `0005_upi_payments`, direct insert, M4-4) are Module 1 and Module 4 changes recorded above. No test was
deleted except `test_repayment_without_method_is_cash`, whose behaviour D-01 deliberately reverses.
No translation was removed.

Manual browser check of the Payment form: **PASSED** (2026-12-11, built-in browser pane, local dev
servers, signed in as `testowner1`, shop "Test Kirana"; the shop owner signed in, Claude never saw the password).

| Check | Result |
|---|---|
| No method selected initially | Passed: both radios unchecked on open, and again after "Record another" |
| Review without a method is blocked | Passed: "Choose cash or UPI." shown; no `/repayments` request sent (network log) |
| No payment saved without an explicit method | Passed: live API with the session: preview and save without `method` → 422 (`missing`), `"card"` → 422 (`literal_error`); transaction count stayed 7 |
| Cash and UPI submitted correctly | Passed: preview showed "Paid by Cash" / "Paid by UPI" (UPI with the not-verified note); both saves 201 |
| Saved transaction's method | Passed: #8 `repayment_method` `cash`, #9 `upi`, ₹10 each for C-0001; balance ₹100 → ₹90 → ₹80; History shows "Cash" and "UPI" |

Test data added (approved for this check): payments #8 (cash ₹10) and #9 (UPI ₹10) for Ramesh Kumar
C-0001 in shop 2. The duplicate-name verification step appeared as expected (C-0001 and C-0002 share a
name). Observation, not a D-01 issue: the radios' accessible names are the values "cash" / "upi" (part of D-06).
Still PENDING: native review of the Hindi and Telugu message; LAN / phone and Docker checks.

## Day 2 plan (agreed 2026-12-11): PLANNED, nothing below is built yet

Time available: about 7–8 hours. Priority: a working, testable MVP per phase; each phase is reported
and approved before the next starts. Estimates include tests, the full suites and documentation.

| Order | Phase | MVP (planned) | Estimate | Deferred |
|---|---|---|---|---|
| 1 | Guided Voice and conversational intelligence | Fix D-03 ("Paid 200 for transport" must not become a customer repayment: ask, never guess); fix D-09 (Telugu electricity-bill phrase); regression tests for ambiguous phrases, correction, cancellation and en/hi/te replies; one question at a time; confirmation unchanged | 2.5 h | New intents beyond D-03/D-09; LLM prompt changes |
| 2 | SmartStock intelligence | Read-only recommendations from current stock, the low-stock threshold and recorded sale lines over a fixed window; each recommendation shows its reason and the figures used; "not enough sales history" instead of a number when data is thin; a chat answer and an API endpoint | 2 h | Forecasting, seasonality, supplier lead times, automatic purchases (never) |
| 3 | Business Brain foundations | Weekly summary over the existing daily summary and finances figures; best-selling products only from sales that have product lines; every figure labelled (sales, money collected by cash / UPI, purchases, expenses, outstanding) | 1.5–2 h | Profit or margin (never invented), charts, exports |
| 4 | Shop-specific Memory | Extend verified aliases: a chat proposal to save a product alias on an explicit yes, per shop; memory only resolves an exact match and never confirms a write by itself | 1.5 h | Free-form learned facts, shared memory across shops |

Rules for every phase: no commits or pushes; additive changes; Round 2 flows unchanged; LLM only
proposes; ledger and stock writes only after explicit confirmation; actual test results recorded.

### Risks and dependencies

- D-03 touches the approved rule that expense category words "only choose a category; they never
  start an expense". The proposed fix makes "paid X for <category>" with no customer ambiguous (asked),
  so no rule is silently changed. Any change to that rule needs explicit approval.
- SmartStock and best-sellers depend on `sale_lines`, which exist only for sales recorded with
  products (chat sales with an exact product match, or API sales with lines). There is no product
  screen (D-04), so real shops may have little line history; the features must say so.
- Products carry `cost_price_paise`, but recorded sales do not carry per-line cost, so no profit or
  margin figure can be computed honestly.
- Shop memory for product aliases may need no migration (`product_aliases` exists); a new kind of
  fact would.
- `dialogue.py` is ~1,500 lines; changes there carry the highest regression risk and are covered by
  the 914-phrase Round 2 intent baseline.
- All manual checks (browser, LAN / phone, Docker, native language review) remain PENDING; the Module 3
  frontend anomaly remains UNRESOLVED.

## Day 2, Phase 1: Guided Voice, D-03 and D-09 (implemented 2026-12-11, approved by the user 2026-12-11)

### Root causes (found before any change, reproduced by failing tests)

- **D-03** ("Paid 200 for transport" read as a repayment from a customer "Transport"). Two steps in
  `nlu/rules.py`: (1) `extract_name` rule 3 takes the word after "for" / "to" as a customer name, and
  "transport" is not a stop word; (2) "transport" is only a category word (Module 3: category words
  never start an expense), so no expense signal was found, and "paid" plus a name made the intent
  `repayment`. The same happened in Hindi ("भाड़ा 200 दिया", "ट्रांसपोर्ट के लिए 200 दिए") and
  Telugu. Found while tracing: "मैंने भाड़ा 200 दिया" was a sale, and "I spent 200 on transport" was a
  sale ("spent" was unknown).
- **D-09** ("ఎలక్ట్రిసిటీ బిల్" not recognised). The Telugu lexicon had కరెంటు / కరెంట్ but not the
  English loanword, so "ఎలక్ట్రిసిటీ బిల్ 500" had no expense word, the two words became a customer
  name, and the amount made it a sale. Found while tracing: the existing Telugu category word
  "ట్రాన్స్‌పోర్ట్" never matched, because normalisation splits it at the zero-width non-joiner, and
  "ఎలక్ట్రిసిటీకి" (with the case suffix) was not matched either.

Before the fix, 37 of the 45 first regression tests failed (the other 8 check behaviour that was
already right).

### Correction (design in `docs/architecture.md`, "Day 2, Phase 1: Guided Voice")

| Message | Before | After |
|---|---|---|
| "Paid 200 for transport" (also hi, te) | Repayment preview flow for customer "Transport" | Asked: "Was this ₹200 for transport a shop expense you paid, or a payment a customer made to you?"; nothing starts |
| … then "expense" / "खर्च" / "ఖర్చు" | — | Expense with transport and ₹200 carried over; only cash or UPI asked; preview; explicit yes |
| … then "customer" / "ग्राहक" / "కస్టమర్" | — | "Which customer paid? Say their name with the amount"; nothing starts; customer never guessed |
| "I spent 200 on transport", "I paid 200 for transport", "मैंने भाड़ा 200 दिया", "ఆటో కి 200 ఇచ్చాను" | Sale or repayment | Expense (the shop paid) |
| "Ramesh paid 200", "paid 500 to Ramesh", "paid 200 for rent", "auto 200" | — | Unchanged |
| "ఎలక్ట్రిసిటీ బిల్ 500 కట్టాను", "ఎలక్ట్రిసిటీకి 500 కట్టాను" | Sale to customer "ఎలక్ట్రిసిటీ" | Electricity expense |
| "ఎలక్ట్రిసిటీ బిల్" as the answer to "what was this expense for?" | Asked again | Electricity |
| "ట్రాన్స్‌పోర్ట్ ఖర్చు 200" | No category (asked) | Transport |
| Expense preview, then "300" / "UPI" / "it was electricity" | Yes / no asked again | Corrected preview (old one superseded, never saved); new yes needed |

**Intended rule changes (please review).** (1) The Module 3 rule "category words never start an
expense" now has one exception: with the shop paying or spending, they do (your expected behaviour
for "I spent 200 on transport"). (2) Module 3 re-asked yes / no for any message at an expense
preview; corrections are now applied. `test_chat_expenses.py::test_questions_keep_the_expense_preview`
was updated to the new behaviour (not removed); its question-keeps-preview part is unchanged.

### Files changed

Backend: `app/modules/assistant/nlu/lexicon.py`, `nlu/rules.py`, `expense_flow.py`, `dialogue.py`,
`locales/en.py`, `locales/hi.py`, `locales/te.py`; tests `tests/test_guided_voice.py` (new),
`tests/test_chat_expenses.py` (one test updated). No migration, no endpoint, no frontend change.
Docs: `docs/architecture.md`, `CLAUDE.md`, `AGENTS.md`, this log, the question bank (section 41),
the revision guide (section 30) and its PDF. Local tool file `.claude/launch.json` (dev servers;
not committed).

### Tests (`tests/test_guided_voice.py`, 81 cases)

| Group | Cases |
|---|---|
| D-03 parser | 9 ambiguous phrases (en, hi, te, with a cash word, with a name); 7 shop-paid / spent phrases → expense; 7 clear messages unchanged; "Ramesh spent 500" is not an expense |
| D-03 chat | Asked and nothing starts (en, hi, te); "expense" → only the method asked → preview → one save, a second yes saves nothing (en, hi, te); "customer" → who paid, nothing saved (en, hi, te); then "Ramesh paid 200" runs the normal flow with D-01; the question lasts one turn; cancel drops it; with a sale question open the Module 2 reply is kept; an open expense preview is untouched |
| D-09 | 4 Telugu phrases → electricity, never a customer; chat to a saved UPI expense; the loanword answers the category question; ZWNJ transport; Hindi loanword; 3 no-false-match phrases; a suffixed customer name stays a customer |
| Corrections | 8 corrections (amount, method, category, both; en, hi, te): new preview, `CORRECTED`, the replaced preview's confirm → 409, one save; two amounts → hint, preview kept; a message that changes nothing → yes / no again |
| Cancellation | 7 stages × 3 languages (expense category / amount / method / preview, payment method, sale preview, clarification): idle, nothing open, a later yes saves nothing, no rows added |

Results (2026-12-11): new file **81 passed**; with the intent baseline, L2 / L3 parsing, L2 chat,
chat expenses and NLU tests **1045 passed** (the 914-phrase baseline unchanged, no intended-change
entries added); full backend **2669 passed in 261.00s (0:04:21)** (0 failed, 0 skipped);
frontend **216 passed (22 files)**; `npm run lint` no warnings; `npx tsc -b` clean; `npm run build`
successful. The backend has no lint or typecheck tool configured (pytest only).

Live check in the browser pane (2026-12-11, local dev servers, Test Kirana): "Paid 200 for
transport" → the clarification; "customer" → who paid; again, then "expense" → "Was the ₹200 paid
in cash or by UPI?"; "cancel" → "Cancelled. Nothing was saved."; transactions 9 and expenses 1
before and after. English only; a sample, not a full manual test.

### Demo scenarios

1. "Paid 200 for transport" → "expense" → "cash" → preview → "yes" (one expense saved).
2. "Paid 200 for transport" → "customer" → "Ramesh paid 200" → "UPI" → preview → "yes".
3. Telugu: "ఎలక్ట్రిసిటీ బిల్ 500 కట్టాను" → "UPI" → preview (UPI not-verified note) → "అవును".
4. "rent expense 8000 cash" → "9000" → corrected preview → "yes".
5. Any stage → "cancel" / "रद्द" / "రద్దు" → nothing saved.

### Limitations and manual checks

- The Hindi and Telugu wording of the new replies, and the Telugu / Hindi words added, are
  unreviewed by native speakers. Tests check behaviour, not fluency or naturalness.
- The one-word answers are a small fixed list; "it was an expense" (a sentence) is handled as a
  new message, which drops the question.
- Purchase previews still cannot be corrected (re-asks yes / no); sale and payment corrections are
  the Round 2 ones.
- The customer-name regression found during the report review is fixed; see the next section.
- Voice: these fixes act on the transcript; speech recognition of these phrases was not tested.
- PENDING: browser checks in Hindi and Telugu, LAN / phone, Docker, native review.
- UNRESOLVED: the Module 3 frontend anomaly.

### Correction before approval: customer names containing category words (2026-12-11)

**Regression.** The first Day 2 name guard dropped any name containing a category word from a
message with an amount. So "auto 200" (Round 2: a sale to a customer "Auto") and "Auto Ramesh 500"
(a registered customer) got "Who is the customer?". Nothing was saved wrongly, but Round 2
customer-name behaviour changed. Found while preparing the implementation report, by a temporary
probe test; the 914-phrase baseline has no such phrase, and one Day 2 test
(`test_clear_messages_keep_their_meaning`, "auto 200" → no name) had pinned the wrong behaviour.

**Root cause.** The guard looked only at the name's words and the presence of an amount, not at
whether the message was a D-03 or D-09 pattern. A second effect: a category word inside a
customer's name ("Auto Ramesh paid 200") counted as the speaker naming a category, which would make
a repayment ambiguous.

**Fix (`nlu/rules.py`, `dialogue.py`).** The name is dropped only (1) in an expense, when the name
contains a category or expense word (D-09), or (2) in the D-03 "expense_or_payment" pattern, when
the name is made only of category words. In (2) the parser keeps it in the new
`Parsed.clarify_name`; before asking, the dialogue checks it against active customers by exact
normalized first name or verified alias (`customers_named`, never phonetic). A match runs the
normal Round 2 repayment flow (identity rules: several matches are asked about, never picked;
D-01: cash or UPI asked; preview; explicit yes). A category word inside a name with other words no
longer counts as a category. The intent rules, corrections and clarification are otherwise
unchanged.

| Message | First Day 2 version | Now |
|---|---|---|
| "auto 200" (customer "Auto Kumar") | "Who is the customer?" | Round 2: sale to "Auto", amount question |
| "Auto Ramesh 500" (registered) | "Who is the customer?" | Round 2: that customer, amount question |
| "Auto Ramesh bought goods for 500, paid 200 cash" | Asked for the customer | Preview for Auto Ramesh; saved once on yes |
| "Auto Ramesh paid 200" | Asked for the customer | Repayment flow: cash or UPI asked (D-01) |
| "Auto paid 200", customer "Auto" registered | Asked "expense or customer?" | Repayment flow for that customer |
| "Auto paid 200", two customers "Auto …" | Asked "expense or customer?" | Round 2 identification asks which; none picked |
| "Auto paid 200", no such customer | Asked "expense or customer?" | Unchanged |
| "Paid 200 for transport", "ఎలక్ట్రిసిటీ బిల్ 500 కట్టాను" | Asked / expense | Unchanged |

**Exact expense-intent rule (verified in the code and tests, unchanged by this correction).**
Expense words (`EXPENSE_WORDS`: rent, kiraya, electricity, bijli, salary, wages, expense, kharcha,
ఖర్చు, అద్దె, …) start an expense by themselves since Module 3: "paid 200 for rent" and "rent 8000" are
expenses with or without "I". Category-only words (transport, auto, petrol, diesel, delivery,
packing, repair, current, power, bags, other, …) never start one alone:

| Pattern | Example | Result |
|---|---|---|
| Expense word (with or without "paid") | "paid 200 for rent", "rent 8000" | Expense (Module 3) |
| First-person pay / spend + category-only word | "I paid 200 for transport", "I spent 200 on transport", "मैंने भाड़ा 200 दिया", "ఆటో కి 200 ఇచ్చాను" | Expense (Day 2) |
| Unqualified pay word + category-only word, no customer match | "Paid 200 for transport", "भाड़ा 200 दिया", "ఆటో కి 200 ఇచ్చారు", "Ramesh paid 200 for transport" | Ambiguous: asked |
| Repayment word, or pay word + customer name (no category outside the name) | "Ramesh paid 200", "paid 500 to Ramesh", "Auto Ramesh paid 200" | Repayment |
| Category-only word + amount, no pay word | "auto 200", "transport 200" | Round 2 sale with that name |

Not changed, reported for a decision: "spent 200 on transport" without "I" / "we" is read as a sale
to a customer "Spent" (the spend rule needs first person, and "spent" is not a stop word). No
preview is saved without a yes, but the reading is wrong. Proposed change: treat "spent" / "spend"
as never a name and, without first person, ask "expense or customer?" like D-03.

**Tests (written first; 17 of the 22 new ones failed before the fix).** In
`tests/test_guided_voice.py`: `test_a_name_with_a_category_word_keeps_the_round_2_reading` (Auto
Ramesh, auto, Power Ravi, Current Suresh, Petrol Raju),
`test_a_sale_to_such_a_customer_reaches_its_preview_and_saves_once_on_yes` (same five; no row before
yes, one after, none on a second yes, no expense), `test_a_repayment_from_auto_ramesh_runs_the_normal_flow`,
`test_auto_paid_with_a_registered_customer_auto_is_that_customers_payment`,
`test_auto_paid_without_such_a_customer_is_asked_about`,
`test_two_customers_called_auto_are_never_auto_selected`,
`test_paid_for_transport_still_asks_with_category_word_customers_registered`,
`test_parser_reading_after_the_narrowed_guard` (7 phrases incl. the Telugu electricity bill), and
`test_two_categories_in_a_correction_are_not_guessed` (added for the correction-safeguard check).
`test_clear_messages_keep_their_meaning` "auto 200" now expects the Round 2 name "Auto".

Results (2026-12-11): `test_guided_voice.py` **104 passed**; with the 914-phrase baseline **1025
passed** (before the two-category test); correction and preview tests **44 passed**; full backend
**2692 passed in 255.10s (0:04:15)** (0 failed, 0 skipped); frontend **216 passed (22 files)**; lint, `tsc -b` and build clean.

### Final expense-intent safety correction (2026-12-11)

**Issues.** (1) "spent 200 on transport" (no "I" / "we") was a sale to a customer "Spent":
`extract_name` took "spent" as a name, and the spend rule needed first person. "Ramesh spent 500"
got the surname "Spent". (2) "Paid 200 for transport" with a registered customer "Transport" was
treated as that customer's repayment from the exact name match alone, because the set-aside name was
checked against customers wherever it stood in the message.

**Fix (`nlu/rules.py` only).** "spent" / "spend" are removed from extracted names. A spend verb
without first person, with no customer named and no sale or repayment word, is ambiguous with
`clarify = "expense_or_payment"` (the same one question as D-03; nothing starts). The exact-match
check (`Parsed.clarify_name`) now applies only when the name opens the message as the one who paid
(`_subject_name`: the message starts with the name and the next word is not "for / to / on" or a
Hindi / Telugu postposition). After "for" / "to" / a postposition the chat always asks. No dialogue,
locale, schema or frontend change.

| Message | Before | After |
|---|---|---|
| "spent 200 on transport" | Sale to customer "Spent" | Asked: expense or customer; "expense" → cash / UPI → preview → yes |
| "spend 200 on petrol" | Sale to "Spend" | Asked (transport category if expense) |
| "spent 200" | Sale to "Spent" | Asked |
| "Ramesh spent 500" | Sale to Ramesh, surname "Spent" | Sale to Ramesh, no surname (Round 2 reading) |
| "I spent 200 on transport", "we spent 300 on petrol" | Expense | Unchanged |
| "200 खर्च किए ट्रांसपोर्ट पर", "ట్రాన్స్‌పోర్ట్ కి 200 ఖర్చు పెట్టారు" | Expense (expense word) | Unchanged |
| "Paid 200 for transport", customer "Transport" registered | Repayment flow for Transport | Asked; "customer" → who paid; "Transport paid 200" → repayment flow |
| "paid 200 to transport", "gave 200 for transport", same customer | Repayment flow | Asked |
| "Paid 200 for transport", no such customer | Asked | Unchanged |
| "Transport paid 200", customer registered | Repayment flow | Unchanged (cash / UPI asked, D-01) |
| "Transport paid 200", no such customer | Asked | Unchanged |
| "Auto paid 200", customer "Auto" registered | Repayment flow | Unchanged |
| "ఆటో కి 200 ఇచ్చారు", "ट्रांसपोर्ट के लिए 200 दिए" | Asked (exact match checked) | Asked (never matched: postposition) |

**Tests (written first; 15 of the 24 new ones failed before the fix).** In
`tests/test_guided_voice.py`: `test_spent_without_a_speaker_is_asked_never_a_customer` (4),
`test_spend_readings_that_are_already_clear` (5, incl. Hindi and Telugu expense words),
`test_spent_200_on_transport_chat_asks_then_expense_saves_once` (no row before yes, one after, none on
a second yes), `test_spend_200_on_petrol_chat_asks_and_customer_answer_saves_nothing`,
`test_paid_for_transport_without_a_transport_customer_is_asked`,
`test_paid_for_transport_with_a_customer_named_transport_is_still_asked` (then the subject form runs
the repayment flow; saved once), `test_for_or_to_a_category_customer_is_asked` (2),
`test_transport_paid_200_with_that_customer_runs_the_repayment_flow` (D-01 method asked; saved
once), `test_transport_paid_200_without_that_customer_is_asked`,
`test_only_a_subject_name_is_checked_against_customers` (7, en / hi / te). The existing
`test_auto_paid_with_a_registered_customer_auto_is_that_customers_payment` and
`test_two_customers_called_auto_are_never_auto_selected` pass unchanged. Two of my new assertions
were wrong on first run (a response field that is omitted when empty; a snapshot that included the
open preview row) and were corrected to check saved rows.

Results (2026-12-11): `test_guided_voice.py` **128 passed**; with the 914-phrase baseline **1050
passed** (baseline fixture and intended-change list untouched); full backend **2716 passed in 288.02s (0:04:48), 0 failed, 0 skipped**;
frontend **216 passed (22 files)**; lint, `tsc -b` and build clean.

**Limitations.** The "expense or customer?" question uses the D-03 wording ("a payment a customer
made to you"); for "spent" a customer's purchase is also possible, and "customer" then asks who paid,
so a customer sale must be said again as a sale. A Hindi / Telugu name with no postposition at the
start ("भाड़ा 200 दिया") is still checked against customers by exact match (customer names are Latin
with verified aliases, so this needs a registered alias "भाड़ा"). Native-speaker review of the Hindi
and Telugu words is pending.

### Clarification wording correction: sale, repayment or expense (2026-12-11)

**Problem.** The D-03 question asked "a shop expense you paid, or a payment a customer made to
you?". "A payment a customer made" did not separate a customer's purchase (sale) from a customer
paying off udhaar (repayment), and the "customer" answer went straight to "Which customer paid?",
which assumed a repayment. "sale" and "payment" are filler words in the lexicon, so as answers they
were thrown away: "sale" started a fresh sale and lost the ₹200.

**Correction (smallest change in the existing flow; no parser, schema, intent or frontend change).**
- Replies (`locales/en.py`, `hi.py`, `te.py`): `expense_or_payment` now names the three options
  with a short explanation each; `which_customer_paid` (no longer used) was removed.
- Lexicon: `sale_answer_words` and `repayment_answer_words` per language; "repayment", "payment" and
  "भुगतान" moved from `customer_answer_words` to repayment answers; "customer" / "ग्राहक" / "కస్టమర్" stay
  as unclear answers.
- `dialogue.py` (`_clarify_answer`, `_ask_expense_or_payment`, `MAX_CLARIFY_ASKS = 3`): the state
  also keeps the message text and a count of questions. One clear answer continues that flow with the
  amounts said (sale and repayment through the Round 2 `_start`, with no customer); an unclear answer
  asks again with the details kept, at most three questions in a row, then "Let's start over".

| Turn | Before | After |
|---|---|---|
| "Spent 200 on transport" | "…a shop expense you paid, or a payment a customer made to you? Say "expense" or "customer"." | "Was this ₹200 for transport a sale (a customer bought from you), a repayment (a customer paid off udhaar), or an expense (you spent it for the shop)? Say "sale", "repayment" or "expense". Nothing has been saved." |
| … "expense" | Expense, cash or UPI asked | Unchanged |
| … "sale" | A new sale with no amount: "Who is the customer?" | Sale with the ₹200: "Who is the customer?"; after "Ramesh": "I'm not sure which amount is which. How much was the total sale?" |
| … "repayment" | Not an answer ("payment" was filler) | "Which customer paid? Tell me their name."; then cash or UPI (D-01), preview, yes |
| … "customer" | "Which customer paid? Say their name with the amount…" | "Sorry, I didn't understand that." + the same question |
| … "hmm" / "yes" / "sale or expense" | Question dropped / a new message | Asked again, details kept |
| Third unclear answer in a row | — | "Let's start over…"; question dropped |
| "Ramesh spent 500", "Transport paid 200" (registered), "Paid 200 for transport" (customer Transport) | — | Unchanged |

Hindi: "ट्रांसपोर्ट के लिए ₹200 — यह बिक्री थी (ग्राहक ने सामान खरीदा), उधार का भुगतान (ग्राहक ने बकाया चुकाया),
या दुकान का खर्च (आपने दुकान के लिए पैसे दिए)? "बिक्री", "भुगतान" या "खर्च" कहिए। अभी कुछ भी सेव नहीं हुआ।"
Telugu: "ట్రాన్స్‌పోర్ట్ కోసం ₹200 — ఇది అమ్మకమా (కస్టమర్ సరుకు కొన్నారు), బాకీ చెల్లింపా (కస్టమర్ బాకీ తీర్చారు), లేక
షాపు ఖర్చా (మీరు షాపు కోసం ఖర్చు పెట్టారు)? "అమ్మకం", "బాకీ" లేదా "ఖర్చు" అని చెప్పండి. ఇంకా ఏదీ సేవ్ కాలేదు."
Both are unreviewed by native speakers.

**Tests (`tests/test_guided_voice.py`).** New: `test_the_question_names_sale_repayment_and_expense`
(en / hi / te), `test_spent_200_on_transport_asks_the_three_way_question`,
`test_answering_sale_starts_the_sale_flow_and_asks_the_customer` (en / hi / te),
`test_a_sale_from_the_question_needs_its_details_and_saves_once`,
`test_answering_repayment_starts_the_repayment_flow_and_asks_who_paid` (en / hi / te),
`test_a_repayment_from_the_question_asks_cash_or_upi_and_saves_once`,
`test_an_unclear_answer_is_asked_again_and_the_details_are_kept` (4 answers),
`test_after_two_unclear_answers_the_question_is_dropped`,
`test_ramesh_spent_500_keeps_the_round_2_reading_in_the_chat`. Changed to the intended new
behaviour (not weakened): the "customer" answer test became
`test_answering_customer_is_still_ambiguous_and_asked_again` (en / hi / te); the named-repayment test
became `test_after_the_question_a_named_repayment_runs_the_normal_flow`; two later tests no longer
send "customer" before their next step (`test_spend_200_on_petrol_chat_asks_and_customer_answer_saves_nothing`
now expects the question again; `test_paid_for_transport_with_a_customer_named_transport_is_still_asked`
goes straight to "Transport paid 200"). Before the change, 16 of these failed; the sale-path tests
already passed because "sale" alone starts a sale, so the sale test now also checks that the ₹200
was carried over (`ASK_TOTAL_UNCLEAR`, not `ASK_TOTAL`). "Transport paid 200" and "Paid 200 for
transport" with a customer Transport are covered by the tests of the previous correction.

Results (2026-12-11): `test_guided_voice.py` **146 passed**; with the 914-phrase baseline **1068
passed** (baseline untouched); full backend **2734 passed in 264.36s (0:04:24), 0 failed, 0 skipped**; frontend **216 passed (22 files)**;
lint, `tsc -b` and build clean.

**Limitations.** A sale from the question always asks total-or-paid for the lone amount (Round 2
grounding); a repayment for a customer with no balance gets the Round 2 refusal. Answer words are a
small fixed list per language. No browser, microphone or native-speaker check of this wording.

## Day 2, Phase 2: SmartStock and the final verification checklist (implemented 2026-12-11, awaiting review)

### Baseline before the phase (2026-12-11)
Branch `main`, HEAD `9054c18`, 72 modified and 73 untracked paths (the uncommitted Round 3 work, all
kept). Full backend before any change: **2734 passed in 259.92s (0:04:19)**, 0 failed, 0 skipped.

### Deliverable 1: `docs/round-3/ROUND_3_FINAL_VERIFICATION_CHECKLIST.md`
One table per area (Guided Voice, authentication, financial and inventory integrity, SmartStock and
later phases, frontend, environment and release), 67 items, each with ID, type, status, method,
evidence, owner, dependencies and notes; counts generated from the table; six discrepancies with
older documents recorded (for example the ZDR rows that still say PENDING, and supplier payments,
which are a deferred feature rather than a check). The QA Evidence Report and execution log are
unchanged. Status counts are kept in the checklist itself.

### Deliverable 2: SmartStock (scope)
Read-only stock intelligence: stock status (out, low, above, no threshold), average daily units sold
over 30 business days, a stockout estimate or an explicit unavailable state, and a reorder quantity
back to the threshold, each with an explanation; a shop summary and empty states. Design, formulas
and example responses: `docs/architecture.md`, "Day 2, Phase 2: SmartStock".

### Architecture decisions
- No new table or migration: stock and units sold both come from `stock_movements` (sale movements
  are written on confirmation and undone by reversal movements), so SmartStock cannot disagree with
  the stock figure the app already shows.
- Days before a product's first stock movement are not counted, so a product added last week is not
  averaged over 30 days; at least 7 observed days are needed for an average or an estimate.
- Days remaining are rounded down; averages half up to a thousandth; all integer arithmetic.
- "At the threshold" is low stock (the existing `/api/products/low-stock` rule) but needs no
  reorder quantity (`at_threshold`).
- No threshold → no reorder quantity, never an invented one. No AI model: every figure is a formula
  over recorded data.
- Detail of an inactive or untracked product: 409 `SMARTSTOCK_NOT_ELIGIBLE` (not 404, which means
  "not in your shop").

### Files
New: `backend/app/modules/smartstock/__init__.py`, `service.py`, `schemas.py`, `router.py`;
`backend/tests/test_smartstock.py`; `docs/round-3/ROUND_3_FINAL_VERIFICATION_CHECKLIST.md`.
Changed: `backend/app/main.py` (router registered with the session dependency);
`backend/tests/test_authorization.py` (route counts 62→64, 58→60 protected, 29→30 with ids, so
both new routes go through every 401 / 403 / cross-shop 404 check); docs listed below. No frontend
file changed.

### API
`GET /api/smartstock/overview` and `GET /api/smartstock/products/{product_id}`; fields and examples
in the architecture section.

### Tests (`backend/tests/test_smartstock.py`, 32 cases, written before the module; 31 failed first)
Empty shop and no-sales empty states; eligibility (active tracked, inactive, untracked, missing
threshold); stock status (out with and without threshold, low, at threshold, above) and stock as the
sum of movements (opening, adjustment, purchase, sale) equal to `/api/products`; summary equals the
product entries; confirmed sales averaged; ledger and chat previews not counted; a reversed sale not
counted (stock restored); purchases and adjustments not counted; zero sales = 0, not missing; the
window by business date (23:59 / 00:01 IST, the window moving at midnight IST); days before the first
stock not counted; stockout estimate 33 days for 10 packets at 0.3 a day (rounded down); average 143
for 1 / 7 (half up); insufficient history (3 days); zero stock; never-stocked product; reorder
quantity and its exact explanation; out of stock reorders the whole threshold; at and above the
threshold; nothing written by repeated calls (every business table compared); the existing low-stock
list unchanged; another shop gets an empty overview and 404, a spoofed `X-Shop-Id` 403; signed-out
401; unknown product 404.

Results (2026-12-11, after the final code change): SmartStock **32 passed**; with
`test_authorization.py` **55 passed**; full backend **2766 passed in 266.26s (0:04:26), 0 failed, 0 skipped**; frontend **216 passed (22
files)**; `npm run lint` (oxlint) exit 0, no warnings; `npx tsc -b` exit 0; `npm run build`
successful. No bug was found in existing code; all 32 tests passed on the first run after the module
was written.

### Known limitations
- Only sales recorded with product lines count (chat sales with an exact product match, API sales
  with lines). There is no product screen yet (D-04), so real shops may have little line history;
  the API says so (`empty_state`, `insufficient_history`, `no_recent_sales`).
- The estimate assumes the past 30 days' rate continues; it is not validated against real outcomes.
- A product that was out of stock for part of the window is still averaged over those days (no
  "in stock" day tracking), which can understate demand.
- Sale movements are dated by when the sale was recorded (ledger dates are server time, L7).
- Explanations are English only; the UI may translate the structured fields.

### Manual verification still pending
SmartStock with a real shop's data through an API client or browser (SS-02) and in the Sunday UI
(SS-03, UI-02). Everything else stays as recorded in the checklist.

### Next phase
Business Brain foundations (not started; awaiting approval).

### Verification before approval (2026-12-11): reversed sales and the stockout example
- **Query inspected.** `smartstock/service.py` `_units_sold` counts `sale` movements whose id is not
  in `SELECT reverses_id FROM stock_movements WHERE kind = 'reversal' AND reverses_id IS NOT NULL`
  (same shop). A ledger sale reversal writes exactly such a movement (`sales/service.restore_stock` →
  `inventory/lines.reverse_movements`, `reverses_id = original.id`). Round 2 reversal semantics are
  unchanged; no code changed in this pass.
- **Four regression cases added** (`tests/test_smartstock.py`; Maggi stocked 19 Nov, 10 observed days):
  a. confirmed sale of 5 → units sold 5, average 0.5 a day (500);
  b. sale of 5 reversed the next day → units sold 0, average 0, stock back to 50, the reversal
     movement points at the sale movement, stockout `no_recent_sales`;
  c. ledger preview and chat preview of 5, never confirmed → no sale movement written, average 0;
  d. sales of 2, 7, 1 and a two-line sale (4 Maggi + 3 kg rice); 7 and the two-line sale reversed →
     Maggi units sold 3, average 0.3 (300), stock 47; rice units sold 0, stock 20.
- **Mutation check.** With the reversal filter temporarily removed, 3 tests failed (b, d and the
  earlier reversal test); the file was restored byte for byte (`cmp`).
- **Stockout example recalculated** with `reports.service.business_date`: Maggi: 13 packets stocked 19 Nov, 3 sold 20 Nov, so 10 in stock on 28 Nov; days observed 19–28 Nov = 10; average 3 ÷ 10 = 0.3 a day; days remaining ⌊10 × 10 ÷ 3⌋ = ⌊33.33⌋ = 33; 28 Nov + 33 days = 31 Dec 2026 (2 days to 30 Nov, then 31 in December). The example
  date in the architecture section was already correct; nothing needed correcting.
- **Results:** SmartStock **36 passed**; with authorization, sale lines, chat sale lines, inventory,
  products and chat stock answers **141 passed**; full backend **2770 passed in 262.33s (0:04:22), 0
  failed, 0 skipped**. Frontend untouched (216 passed earlier today).

## Day 2, Phase 3: Business Brain backend (implemented 2026-12-11, approved by the user 2026-12-11)

### Baseline
Branch `main`, HEAD `9054c18`, uncommitted Round 3 work kept. Full backend before this phase:
**2770 passed in 262.33s** (end of the SmartStock verification).

### Scope delivered
Read-only insights: daily and weekly summary (Monday to today), best-selling products from
confirmed un-reversed sale lines (ranked by value, ties share a rank), customer outstanding from the
customer ledger, money in / out from the finance report, and a profit availability assessment that
never calculates profit without a recorded cost of goods sold. Each section carries its period,
source figures, `source` and `basis`. Chat: five question types in English, Hindi and Telugu, plus
"today's sales" through the unchanged Round 2 summary. Design, rules and an example response:
`docs/architecture.md`, "Day 2, Phase 3: Business Brain".

### Decisions
- Reuse, not recalculation: sales = `daily_summary` per day, money = `finances`, outstanding =
  customer ledger balances. Business Brain cannot disagree with `/api/reports/*` (tests compare).
- Week = Monday to Sunday of the date, ending today; "this week" = Monday to today.
- Best sellers by value: kilograms and packets cannot be added up, so quantity is shown but not
  used to rank. A reversed sale is left out entirely; sales without product lines are only counted.
- Profit: always unavailable for now. No costing method is approved and opening stock has no cost;
  purchases are never treated as the cost of goods sold. The response lists what is missing.
- Chat questions are recognised before the entry flows only without an amount, so every entry
  ("rent expense 8000 cash", "I spent 200 on transport", "Ramesh 500 udhaar") is read exactly as
  before. "How much does Ravi owe me?" stays the Round 2 balance question.
- "How much did I sell today?" and the new "How much did my shop sell today?" / Telugu "ఈ రోజు ఎంత
  అమ్మకం జరిగింది?" are answered by the Round 2 summary (the last two used to start a sale entry
  asking for an amount).

### Files
New: `backend/app/modules/business_brain/__init__.py`, `service.py`, `schemas.py`, `router.py`;
`backend/app/modules/assistant/brain_answers.py`, `assistant/nlu/brain.py`;
`backend/tests/test_business_brain.py`. Changed: `app/main.py` (router with the session
dependency); `assistant/nlu/lexicon.py` (Business Brain word sets, appended);
`assistant/nlu/requests.py` (`QueryRequest.topic` / `period`, kind `brain`, detection first in
`understand`); `assistant/dialogue.py` (one branch answering `brain` questions);
`assistant/locales/en.py`, `hi.py`, `te.py` (`brain_*` replies, appended);
`tests/test_authorization.py` (route counts 64→66, protected 60→62). No frontend file, migration,
SmartStock or Round 2 calculation changed.

### Tests (`backend/tests/test_business_brain.py`, 66 cases, written first: 53 failed, 13 passed)
Periods (empty day, this week Monday–today, a past week Monday–Sunday, future date and bad period
refused, week boundary 23:59 / 00:01 IST); figures equal `/api/reports/daily`, `/api/reports/finances`
and `/api/reports/outstanding`; a week equals the sum of its daily reports; previews (ledger, chat
sale, chat expense) not counted; reversed sale and reversed repayment (net sales, collected,
outstanding back to ₹100, best sellers without the reversed sale); ranking by value with a three-way
tie and ranks 1, 1, 1, 4, quantities and coverage counts; best-sellers range, limit and errors;
outstanding order and agreement with the report; profit never from purchases (only
`no_costing_method` when every unit was bought) and the missing-data reasons; another shop sees
nothing, spoofed header 403, signed out 401; every business table unchanged after API calls and
seven chat questions; 19 en / hi / te questions understood; 4 "today's sales" phrasings → Round 2
summary; 9 Round 2 / Round 3 messages keep their meaning; amounts are never questions; chat answers
for week sales, today's sales (Round 2 contract), expenses (no expense started), best seller and tie,
customers owe, profit; six Hindi / Telugu answers; unsupported period; unknown question; a question
in the middle of a sale keeps the sale.

### Results (2026-12-11, after the final code change)
`test_business_brain.py` **66 passed** (also with warnings as errors). Round 2 intent baseline,
Guided Voice and every assistant chat test file: **1742 passed** (before docs). Full backend
**2836 passed in 380.43s (0:06:20), 0 failed, 0 skipped**. Frontend **216 passed (22 files)**; `npm run lint` exit 0; `npx tsc -b` exit 0;
`npm run build` successful. One problem found and fixed during the phase: a SQLAlchemy warning
from a column-level `distinct()` (now `select().distinct()`).

### Known limitations and issues
- Profit is never calculated (see decisions). Needs an approved costing method and costed opening
  stock before it can be offered.
- Best sellers see only sales with product lines (chat sales with an exact product match, API sales
  with lines); there is no product screen yet (D-04).
- Weekly sales follow the daily report's reversal rule (a reversal counts when recorded), while best
  sellers drop a reversed sale entirely; the two can differ for a sale reversed in a later week.
- Only "today" and "this week" are answered in the chat; "How much did I sell yesterday?" still gets
  today's Round 2 summary (unchanged Round 2 behaviour; changing it needs approval).
- Question words are a fixed list; other phrasings fall back to the existing chat behaviour.
- Hindi and Telugu replies and question words need a native speaker's review.

### Manual verification still pending
Business Brain figures checked against a real shop (BB-02), Hindi / Telugu review (BB-03), spoken
questions through Saaras and spoken answers through Bulbul (BB-04), the Sunday UI (UI-03).

### Approval
Approved by the user on 2026-12-11 ("Approve Business Brain"). Manual, voice and native-language
checks (BB-02 to BB-04) remain pending; profit (BB-05) stays deferred and "yesterday" sales (BB-06) await
a decision.

### Next phase
None started.

## Day 2 session handoff (2026-12-11)

The session ended after Business Brain. Handoff for the next session:
`docs/round-3/DAY_2_SESSION_HANDOFF.md` (architecture, Git state, files per phase, exact test
results and commands, known issues, test shops without passwords, decisions, next steps, Sunday
responsibilities). Latest verified results (no code changed since): backend **2836 passed in
380.43s**, 0 failed, 0 skipped; frontend 216 passed (22 files); lint, tsc and build clean.

Day 2 phase status: D-01 implemented and browser verified (approval not recorded); Guided Voice
implemented, automated + partial browser evidence (approval not recorded, GV-13); **Shop-specific
Memory not started**; SmartStock implemented, automated evidence (approval not recorded, SS-04);
Business Brain implemented and approved (automated evidence); final regression / verification open.
The checklist (74 items) gained SS-04 (SmartStock approval), ENV-11 (demo readiness), a phase table
and a verification-levels table.

## Day 2: Shop-specific Memory MVP (implemented 2026-12-11; approved by the user 2026-12-11)

### Baseline
Branch `main`, HEAD `9054c18`, uncommitted Round 3 work kept; `alembic current` = `0013_shop_name_keys
(head)`. Plan `docs/round-3/PHASE_3_MEMORY_PLAN.md`, approved by the user on 2026-12-11. Full backend
before this phase: **2836 passed in 380.43s** (end of Business Brain).

### Scope delivered
1. Product aliases learned in the chat (en / hi / te): "noodles means Maggi", "noodles matlab / मतलब /
   yaani Maggi", "నూడుల్స్ అంటే Maggi" / "noodles ante Maggi"; also the Round 2 phrasings "remember
   noodles as Maggi", "Maggi is also called noodles", "Maggi ko noodles bhi kehte hain" when no
   customer is named and a product is. Only without an amount; exactly one active product.
2. Explicit confirmation through the existing side-proposal mechanism (`state["proposal"]`, new side
   step `confirming_memory`); yes saves via `products.add_alias(..., commit=False)` (audited); no saves
   nothing; an entry in progress is kept and asked again; that yes never confirms the entry.
3. Chat-only guards (corrected by the user on 2026-12-11: conflicts are rejected, not warned about):
   another product's name, another product's confirmed alias (active or not; also singular / plural)
   and command words (yes / no / cancel, sale / payment words, cash / UPI / udhaar, numbers, anything
   read as an amount or method) are rejected with a clear reply, with no proposal and nothing saved; the
   conflict check runs again at the yes; a duplicate is "already remembered" (no row); a product
   deactivated before the yes saves nothing.
4. Reuse: no new code (`resolve` reads aliases): stock answers, chat sale lines and chat purchases.
5. `GET /api/memory` (session shop only) and chat "What do you remember?" / "याद किए नाम दिखाओ" /
   "గుర్తుంచుకున్న పేర్లు చూపించు" (read-only list).
6. Forget: "forget noodles" / "noodles भूल जाओ" / "నూడుల్స్ మర్చిపో" → proposal listing the matching
   product and customer aliases → yes → existing audited `delete_alias` (`commit=False`). "forget" alone
   is still cancel.
7. Customer aliases: learning and identification unchanged; listed in the memory; forgettable on a yes.

### Decisions taken during implementation (please review)
- **No card for memory proposals.** The frontend is reserved for Sunday and `ProposalCard` knows only
  customer aliases and registrations, so `_proposal_out` returns `null` for the new kinds and no offer
  is made; the reply asks for a typed (or spoken) "yes". Round 2 responses are unchanged.
- **Forget also covers customer aliases** (plan item 6 says "the matching alias(es)"): one yes removes
  every alias with exactly that name, product and customer, each through its existing audited delete.
- **Reading the sides both ways.** If the product side names nothing but the alias side names a
  product as a whole phrase, the sides are swapped ("Maggi means noodles" = alias noodles for Maggi).
- **Round 2 phrasings** stay `AliasRequest` in the parser (baseline unchanged); the dialogue first
  tries the customer (exact `identify_customer`), and only when that fails and a product is named
  does it propose a product alias. Otherwise the Round 2 reply ("Which customer do you mean?") stays.
- New `commit=False` keywords on `products.add_alias`, `products.delete_alias` and
  `customers.delete_alias` (default `True`: the API behaviour is unchanged).
- Romanized "matlab", "bhool" (Hindi) and "ante", "marchipo" (Telugu) added to the language hints.

### Files
New: `backend/app/modules/memory/__init__.py`, `service.py`, `schemas.py`, `router.py`;
`backend/tests/test_memory.py`. Changed: `app/main.py` (memory router with the session dependency);
`assistant/nlu/lexicon.py` (memory word sets appended; four language hints);
`assistant/nlu/requests.py` (`ProductAliasRequest`, `MemoryRequest`, `is_command_alias`, detection
first in `detect` for messages without an amount); `assistant/dialogue.py` (side step
`confirming_memory`, proposal / save / forget / list); `assistant/router.py` (no card for memory
proposals); `assistant/locales/en.py`, `hi.py`, `te.py` (memory replies appended);
`products/service.py` and `customers/service.py` (`commit` keyword); `tests/test_authorization.py`
(route counts 66 → 67, protected 62 → 63, `/api/memory` named). No migration, no frontend file.

### Tests (`backend/tests/test_memory.py`, 136 cases)
Written before the code (they could not be collected until the new request types existed, so there
is no "failed first" count). Parsing (9 phrasings, 5 non-requests, Round 2 phrasings keep
`AliasRequest`, 8 list and 8 forget phrasings, "forget" / "forget it" / "forget that" still cancel,
romanized language hints); proposal then yes saves one alias with an audit row and the actor; no /
cancel / nahi / వద్దు save nothing; unclear reply asks again; six en / hi / te phrasings; a customer
phrasing still means the customer; unknown product, several products, another product's name, six
command words, inactive product, product deactivated before the yes: nothing saved; duplicate =
already remembered; reuse in a new
conversation (stock answer, chat sale line with no ledger row until confirmed, chat purchase line with
no purchase row); `GET /api/memory` contents, empty shop, other shop, spoofed header 403, signed out
401; chat list in en / hi / te changes no business row; forget with yes in en / hi / te (row gone,
added + removed audit kept, product no longer found), forget + no keeps it, unknown alias, several
products, a customer alias, another shop cannot forget; isolation (other shop cannot use or see,
teaches its own); customer alias reuse and isolation; memory in the middle of a sale (list, propose,
yes saves only the alias, the same pending action stays, second yes saves the sale), declining keeps
the sale, an entry being collected is asked again, a new request drops an unconfirmed alias. After the scope correction (below): an alias of another
product rejected in six en / hi / te phrasings (also singular / plural and the Round 2 phrasing; a
later yes confirms nothing); an inactive product's alias rejected; another product's name rejected in
en / hi / te; command words rejected in hi / te; a conflict created between the proposal and the yes
saves nothing; shared aliases from older data still listed, never picked; cancelling a proposal (5 cases) and
a forget (5 cases) in en / hi / te saves or removes nothing. After "Reject in API too": the alias API
refuses another product's alias (4 spellings incl. plural and punctuation), another product's name
(4 cases), an inactive product's name and alias, and 12 command words in en / hi / te (nothing saved,
nothing audited); a free alias is still accepted and a duplicate still `ALIAS_ALREADY_KNOWN`; another
shop's names never conflict.

One problem found and fixed while running the regression set: the lexicon patch first dropped a comma,
merging `"kehte" "matlab"` and `"ivvala" "ante"` into one string each, which broke Hindi language
detection in `test_hindi_alias`. Fixed, and a test now pins the four romanized phrases.

### Scope correction from the user (2026-12-11, after the first implementation)
The approved plan's item 3 said a shared alias would be warned about and still saved on a yes. The
user corrected it: "Do not allow a product alias to be saved if it conflicts with: Another active
product's canonical name. Another product's confirmed alias. A command or control word that could
interfere with chat interpretation. Reject the conflicting alias clearly. Do not save it and do not
introduce intentional ambiguous aliases." Implemented: `dialogue._alias_conflict` rejects another
product's name or confirmed alias (also for a deactivated product, which can be reactivated, and the
singular / plural form) with a clear reply (`memory_alias_taken`, `memory_alias_is_product`), makes
no proposal, and runs again when the yes arrives. The shared-alias warning text was removed.
Then the user chose "Reject in API too": the rule moved into `products.service.alias_conflict` and
`add_alias` refuses a conflict for every caller. `POST /api/products/{id}/aliases` now answers 409
`ALIAS_TAKEN` (another product's alias; `details.other_product_id`), 409 `ALIAS_IS_PRODUCT_NAME`
(another product's name) or 422 `ALIAS_RESERVED_WORD` (a chat command word), saving and auditing
nothing. This changes the Round 3 Module 1 alias API: two products can no longer share an alias
(the Module 1 answer "chawal can name two rice products" is superseded). Four tests that set up a
shared alias through the API (`test_assistant_stock.py::test_a_shared_alias_lists_every_product` and
three memory tests) now insert the second alias directly as older data
(`tests/assistant_helpers.legacy_product_alias`), because `resolve` must still list, never pick, the
pairs an older database may hold. No frontend calls the product alias API.

### Results (2026-12-11, after both corrections)
`test_memory.py` **136 passed**. Round 2 intent baseline + Guided Voice + every assistant chat test file
+ `test_memory.py`: **1878 passed** in 123.22s (1742 existing + 136). Alias-related suites (memory,
products, chat stock, chat purchases, authorization, Round 2 audit, chat sale lines, customer identity,
assistant aliases): 339 passed. Full backend **2972 passed in 311.02s (0:05:11), 0 failed, 0 skipped**
(2836 before + 136). A docstring in `products/models.py` was edited during that run; products, memory,
chat stock and migration 0006 tests were run again afterwards: 213 passed. Frontend (unchanged)
**216 passed (22 files)**; `npm run lint` exit 0; `npx tsc -b` exit 0; `npm run build` successful. No
migration (`alembic current` still 0013). Earlier runs: 88 memory tests / backend 2924 passed in
310.18s (first version); 113 / 2949 passed in 317.92s (chat rejection only).

### Completion pass (2026-12-11): product names vs aliases, and a review of the whole implementation
**Product names.** The user asked to close the last name / alias ambiguity. `products/service.py`
`_check_unique` now also refuses, on create and on a name change, a name that is another product's
confirmed alias in the same shop (`_alias_owner`, singular / plural as `resolve` matches): 409
`PRODUCT_NAME_IS_ALIAS`, `details.product_id`. Decision (following the memory policy): an inactive
product's alias also reserves the name, since reactivating it would make one name find two products. A
product may take its own alias as its name. Checked only when the name changes, so older pairs are
kept untouched and stay editable; `resolve` lists both, never picks. `PRODUCT_NAME_EXISTS` is unchanged.

**Review of the whole Memory diff** (`dialogue.py` memory methods, `requests.py`, `lexicon.py`,
`products/service.py`, `customers/service.py`, `memory/`, `router.py`, locales):
- Learning a product alias needs an explicit typed yes (`_accept_proposal` → `_save_product_alias`, which
  re-gets the product and re-checks conflicts); no / cancel / an unclear answer / any other request save
  nothing; the API never shows a memory proposal card (`_proposal_out`). Tested.
- Forget needs the same typed yes; it deletes through the audited `delete_alias` functions
  (`product.alias_removed`, `customer.alias_removed`) in the turn's transaction. Tested in en / hi / te.
- Every memory query filters by the session's shop and joins the owner on the same shop; `GET
  /api/memory` and the chat list show only that shop. Tested with a second shop (use, list, forget, 403).
- A remembered alias only finds a product: a chat sale still stops at its preview and needs a confirm,
  a purchase stays a preview (tested). Tapping a sale's Confirm while a memory question is open confirms
  the sale only, and a later "yes" saves no alias (new test).
- Round 2: customer alias phrasing ("remember X as Y", "X is also called Y") stays `AliasRequest`
  (baseline unchanged, 922 cases); the product reading is used only when no customer matches.
- **Gap found and fixed:** the chat list returned `result = {"type": "memory", ...}`. The frozen
  frontend's `AssistantResultCard` has no memory branch and falls through to the daily-summary card,
  which calls `day(result.date)` on a missing date: a runtime error on the chat screen (found by reading
  the code; not run in a browser). The turn now sends no `result`; the list is in the reply text.
- **Not Memory:** Business Brain chat answers returned `result.type = "business_brain"`, which reaches
  the same fallback. Fixed afterwards at the user's request ("Yes, fix it"); see below.
- Remaining gaps (unchanged, documented): fixed phrasings only; no memory card (typed yes only); Hindi
  and Telugu wording unreviewed; no browser, voice or device check.

**Tests added** (`test_memory.py`, 136 → 147): a new product named like another product's alias (4
spellings incl. plural), refused with no product, alias or audit row; a rename to another product's
alias refused with no field applied; an inactive product's alias reserves the name; valid creation and
rename, a product taking its own alias, a case-only rename, and `PRODUCT_NAME_EXISTS` unchanged; another
shop's alias never blocks a name (both directions); a historical name / alias pair stays resolvable
(listed, never picked; sale gets no line) and editable; the chat list caps at 10 + "and 2 more" while
the API lists 12; a sale's Confirm tap during an open memory question saves no alias. Four list tests
now assert the reply text and `result is None`.

**Results (2026-12-11, completion pass).** `test_memory.py` **147 passed** in 28.79s. Product, memory,
inventory, chat stock, chat sale lines, chat purchases (incl. races), chat expenses, purchases, sale
lines, SmartStock, authorization, Round 2 audit and customer identity: **476 passed** in 135.82s. Round 2
intent baseline + Guided Voice + every assistant chat file + memory: **1889 passed** in 135.39s. Full
backend **2983 passed in 315.74s (0:05:15), 0 failed, 0 skipped** (2972 + 11). Frontend (no file
changed) **216 passed (22 files)**; `npm run lint` exit 0; `npx tsc -b` exit 0; `npm run build`
successful. No migration (still 0013). Nothing committed.

### Fix (2026-12-11): chat answers the frozen frontend could not draw
The user said "Yes, fix it". Confirmed first with a throwaway Vitest file (created, run, deleted; no
frontend file changed): rendering `AssistantResultCard` with a `business_brain` or a `memory` result
throws (the card's last branch is the daily summary and calls `day(result.date)` on a missing date).
Fixed in the backend, because the frontend is frozen until Sunday: `assistant/brain_answers.py` no longer
sets `turn.result`; the answer is the reply text, the figures stay in `GET /api/business-brain/summary`.
This changes the approved Business Brain chat response (the `result` field is now null for those
turns); the API and the reply text are unchanged.

Tests: `test_business_brain.py` (66 → 67): the chat tests now assert `result is None` and the reply
text (they already checked the figures in it); new `test_chat_and_api_report_the_same_figures` (week
sales, expenses, outstanding: the chat reply contains the API's figures). New
`tests/test_chat_result_types.py` (15): reads the result types `AssistantResultCard.tsx` handles from
the file itself and asks 14 read-only questions (balance, history, today, stock, low stock, every
Business Brain topic, an unsupported period, "What do you remember?", Hindi and Telugu) to check each
turn's `result` is null or drawable.

Results: Business Brain + result types + memory + Round 2 baseline + Guided Voice + every assistant chat
file + spoken-reply tests: **2005 passed** in 146.45s. Full backend **2999 passed in 321.44s (0:05:21),
0 failed, 0 skipped** (2983 + 16). Frontend (no file changed): **216 passed (22 files)**; lint exit 0;
`npx tsc -b` exit 0; build successful. No browser check: the chat
screen with these answers is still to be seen in a browser (BB-03 / MEM-02).

### Known limitations
- Fixed phrasings only; no automatic or phonetic learning; no editing (forget, then teach again).
- No memory card or screen: the shopkeeper says or types "yes" (MEM-06 for the Sunday UI).
- No aliases for suppliers or expense categories.
- Hindi and Telugu replies and memory words need a native speaker's review (MEM-03).
- "What do you remember?" writes at most 10 of each kind in the chat, then "and N more"; there is no
  `result` card (the full list is `GET /api/memory`).

### Manual verification still pending
MEM-02 (browser, typed chat; partly done 2026-12-11), MEM-03 (native review), MEM-04 (spoken phrases),
MEM-06 (Sunday UI).

### Next phase
None started.

### Approval (2026-12-11)
After the final report and the English browser check (`docs/round-3/browser-check-2026-12-11/`,
all scenarios passed, other-shop case partial, no defects), the user answered **"Approve Memory"**.
The approval covers the behaviour as implemented and reported, including rejecting conflicting aliases
in the chat and the API, refusing product names that are another product's alias (inactive products
included), and sending no `result` for the memory list. Still open: MEM-02 (the sale-in-progress case
in the browser), MEM-03 (native review), MEM-04 (voice), MEM-06 (Sunday UI). Approval is not manual
verification.

## End-of-day checkpoint (2026-12-11, documentation only)

The user's instruction recorded the Day 2 phase states: "Phases 1–3: completed/approved", SmartStock
"implementation and automated tests completed; approval status must remain accurate" (it stays NOT
approved, SS-04), Business Brain "completed and approved", phase 6 "final verification still in
progress". So D-01 and Guided Voice (GV-13, including its two Module 3 rule changes) are now recorded
as approved; approval is not manual verification (GV-01 to GV-05 stay open).

State: branch `main`, HEAD `9054c183ce9af5e8861f117f5562e60ca2e39d00`, nothing committed; 72 modified
tracked files, 82 untracked entries (168 files); local database at `0013_shop_name_keys` (head).
Latest results on the current code (not re-run at the checkpoint): backend 2999 passed in 321.44s,
0 failed, 0 skipped; frontend 216 passed (22 files), lint / tsc exit 0, build successful. Checklist:
79 items (Pending 35, Partially Verified 27, Verified 10, Deferred 4, Blocked 2, In Progress 1).
Tomorrow's prioritised plan: `docs/round-3/DAY_2_SESSION_HANDOFF.md` section 10.

Documentation check (read-only script in the session's scratch folder, not in the repository): see
the handoff section 5 for what it covers. No application code, configuration, database record,
migration or QA file was changed by the checkpoint.

## Baseline re-run, SmartStock check and backend probe (2026-12-12)

Baseline on 12 December (HEAD `9054c18`, branch `main`, nothing committed): backend **2999 passed in 359.94s**, 0 failed, 0 skipped; frontend **216 passed (22 files)**, lint / tsc / build exit 0. Local
database unchanged, Alembic head `0013_shop_name_keys`. SmartStock was checked in the browser on an
isolated test shop and on a copy of Test Kirana: 12 products, 0 mismatches with an independent
recomputation; evidence `docs/round-3/smartstock-check-2026-12-12/`. **SmartStock is still not approved (SS-04).** Next backend gap found:
oversized ids and extreme dates answer a bare 500 (FIN-13), errors have three shapes (UI-08 / D-08) and a
malformed login request gets its password repeated (FIN-14). Not fixed: the fix needs the user's approval.
The checklist has 81 items. No application code changed.

## SmartStock backend approved; error handling fixed (2026-12-12 / 13)

**Approval.** The user: "I approve the SmartStock backend implementation based on the verification
evidence." Calculation logic verified by independent recalculation and browser testing on a temporary shop; sale confirmation and reversal verified; the copy of Test Kirana correctly reports insufficient history. Still pending: real-shop sales (SS-02) and a SmartStock screen, which does not exist yet (SS-03).

**Error handling (authorised by the user).** Root causes:
1. Ids had no upper limit, and SQLite integers are 64-bit: `OverflowError` in the driver (500).
2. The first and last calendar days cannot be shifted to UTC or to the next day: `OverflowError` (500).
3. FastAPI's own validation reply repeats the submitted value (`input`). That returned a password, and
   crashed (500) when the value was NaN, infinity or broken Unicode, on every route with a body.
4. Found while inspecting: more than 20 digits, or a name over 100 characters, in a chat message broke
   an internal model's length limit (500). "Ramesh paid 99999999999999999999999 cash" was enough.
5. Three error shapes: business errors, FastAPI's `detail`, and plain text for crashes (QA D-08).

Fixes: `app/core/limits.py` (new) used by every request id and date; handlers in `app/core/errors.py` for
validation, routing and unexpected errors; `_identify_request` in the chat; API docs show the real shape.
Contract and rules: `docs/architecture.md`, "Error replies and input limits".

Compatibility: successful replies, status codes of handled errors and business codes are unchanged. The
shape of 422 validation, 404 / 405 routing and 400 replies changed. An extreme date sent to a filter that
already refused it now gets `VALIDATION_ERROR` instead of `BRAIN_DATE_IN_FUTURE` or
`REPORT_RANGE_TOO_LONG` (still 422). Dates before 2000 were accepted before and are now refused. The frontend
already read the new shape; one change was needed (`i18n/useI18n.ts`): the unexpected codes show the existing
translated general message, not the server's English text.

Tests: new `backend/tests/test_error_responses.py` (88; 75 fail on the previous code) and
`frontend/src/api/errors.test.ts` (7); two assertions in `test_upi_ledger.py` follow the new shape.
backend **3087 passed in 502.53s**, 0 failed, 0 skipped (2999 + 88 new); frontend **223 passed (23 files)** (216 + 7 new), lint / tsc / build exit 0. Live check on the dev servers (signed out, refused requests only): five error replies as
documented. Local database unchanged; no migration; nothing committed.

Not done: signed-in browser check of these replies (the isolated-shop servers could not be started again).

## Frontend handoff assessment (2026-12-13)

Read-only assessment for the teammate who owns the frontend (the user's step 4). No application code,
configuration, database or migration changed; nothing committed.

New: `docs/round-3/API_REFERENCE.md` (all 67 endpoints) and `docs/round-3/FRONTEND_HANDOFF.md`
(readiness, what must keep working, risks, gaps, order of work, checklist). The reference was built from
the running app's schema, real replies on a throwaway database, and the error codes recorded per endpoint
while the backend suite ran (3087 tests, all passed).

Findings: the app uses 42 endpoints, 23 have no screen, 2 are unused. No backend gap blocks frontend work.
Open: the products of a saved sale cannot be read back (G1), the undo preview does not mention stock (G2),
no settings endpoints (G3), and decisions D1 to D5. Frontend defects found, not fixed: 32 error codes
without Hindi or Telugu text, and three lists that show nothing when loading fails. A backend test reads
`AssistantResultCard.tsx`, so moving that file breaks it.

The frontend cannot start until Round 3 is pushed: GitHub has none of it.

## Chat quantity limit fixed (2026-12-13)

Found in the final Git review, fixed at the user's request (FIN-15). **Root cause:** the forms enforce the
1,000,000-unit limit in the request schema (`QuantityMilli`); the chat builds `LineSpec` from the message
and never passes that schema. `plan_lines` checked only the resulting stock level, and skipped products
that do not track stock before that check. Result: "Cash sale of 5000000 packets of Maggi for 200" was saved;
a quantity beyond 64 bits answered 500 at the yes; eleven saved sales of 9 × 10^14 units made Business Brain
answer 500 (SQLite integer overflow in the sum). A quantity of 0 also got a preview that could never be saved.

**Fix:** `require_quantity_in_range` in `core/quantity.py` (the existing `MAX_QUANTITY_MILLI`, no new limit),
called for every line in `inventory/lines.py` `plan_lines`, which previews and confirmations share. Replies for
`QUANTITY_TOO_LARGE` and the new `QUANTITY_NOT_POSITIVE` in the three locales (Hindi and Telugu need a native
review, LANG-01). No migration, no API or frontend change. One wording change: a chat sale above the limit of a
stock-tracked product now says "too large" instead of "only N in stock".

**Tests:** new `backend/tests/test_chat_quantity_limit.py`, 38 tests comparing every business-table row; with the
check switched off 30 of them fail. Related files (assistant, sales, purchases, inventory, SmartStock, Business
Brain, errors): 1248 passed in 230.72s. Full backend: **3125 passed in 408.26s**, 0 failed. Frontend: **223 passed
(23 files)** in 25.22s; lint / tsc / build not re-run (no frontend file changed). Not checked in a browser.
Data already saved is not changed: an older absurd sale would need a reversal.
