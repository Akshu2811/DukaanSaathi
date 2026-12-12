# DukaanSaathi Round 3: Technical Question Bank (Modules 1 and 2)

Questions and model answers for revising Round 3 Module 1 (the product and inventory
foundation, sections 1–15) and Module 2 (Bug 13, L2, L3, purchases and product lines on sales,
sections 16–22), and for preparing for mentor and judge questions. Every answer was checked against
the working tree on 2026-12-10. When this bank and the code disagree, the code is right, followed
by [`docs/architecture.md`](../architecture.md) ("Round 3, Module 1") and
[`DukaanSaathi_Round_3_Progress.md`](DukaanSaathi_Round_3_Progress.md). The PDF
[`DukaanSaathi_Round_3_Technical_Revision_Guide.pdf`](DukaanSaathi_Round_3_Technical_Revision_Guide.pdf)
summarises the same material.

File paths are relative to `backend/` unless they start with `frontend/` or `docs/`.

## Status labels

| Label | Meaning |
|---|---|
| **Implemented** | The code exists in the working tree. Nothing is committed yet; the final push is on 13 December 2026. |
| **Automated-tested** | Covered by tests that pass. After Module 1: backend **1,279 passed** (0 failed, 0 skipped), frontend **187 passed** (16 files). After Module 2: see section 21. oxlint clean and `npm run build` successful both times. |
| **Verified by running** | Also run against a real temporary database outside the tests: an API walk-through, the chat answering stock questions in English, Hindi and Telugu, and the migration upgrade, `alembic check`, downgrade and re-upgrade. |
| **Pending** | Not built yet, or not checked yet. |

Module 1 is implemented, automated-tested and verified by running. Three things are not yet
verified: the stock card in a real browser, the Docker deployment with migration 0006, and
native-speaker review of the Hindi and Telugu text. Module 2's status is at the start of
section 16. Modules 3 and 4 are pending. Sections 13–15 describe the state after Module 1 and are
kept as written; section 21 has Module 2's bug and test status.

---

## 1. Product catalogue architecture

**Q1.1 What does Module 1 add, in one paragraph?**
It adds a product catalogue for each shop (`app/modules/products/`) and stock that is the sum of
append-only movements (`app/modules/inventory/`). It also adds an append-only audit log
(`app/modules/audit/`), shared helpers for quantities, confirmation and idempotency
(`app/core/quantity.py`, `confirmation.py`, `idempotency.py`), migration 0006, and read-only stock
questions in the chat (`app/modules/assistant/stock_answers.py`). It does not change how sales,
repayments or customers work.

**Q1.2 Why a separate `products` package instead of adding product columns to the ledger?**
The project's extension rule (architecture.md, "Extension strategy (Round 3)") is that each
business domain is its own package with its own models, schemas, service and router. Products
have a different lifecycle from money: they are edited, deactivated and aliased, while ledger
rows are never edited. Keeping them apart means a catalogue change can never touch a
financial row. Module 2 will link sales to products through sale lines, not by changing the
`transactions` table.

**Q1.3 What fields does a product have, and which rules apply to them?**
`app/modules/products/models.py`:

| Field | Rule |
|---|---|
| `name` / `name_key` | Name up to 80 characters: letters, marks, digits and `. ' - & / ( ) + % ,`. The key is unique per shop. |
| `sku` | Optional, uppercased, `^[A-Z0-9][A-Z0-9._/-]{0,31}$`, unique per shop. |
| `category` | Optional, up to 40 characters. |
| `unit` | One of piece, packet, kg, g, litre, ml, dozen, bag, bottle, box (a CHECK constraint). |
| `whole_units_only` | Defaults to true for piece, packet, dozen, bag, bottle and box. |
| `selling_price_paise`, `cost_price_paise` | Optional integers, ≥ 0. |
| `track_stock` | Defaults to true. |
| `low_stock_threshold_milli` | Optional. Must be whole for whole-unit products. |
| `is_active` | Products are deactivated, never deleted. |

The API shows a code `P-0001` built from the id. A second product with the same name key or SKU in the same shop is refused with 409
`PRODUCT_NAME_EXISTS` or `SKU_EXISTS` (the details name the existing product).

**Q1.4 How is stock status decided?**
`products/service.py`, `stock_status`:
- `untracked` if the product does not track stock;
- `out` if stock ≤ 0;
- `low` if a threshold is set and stock ≤ the threshold;
- `ok` otherwise.

`GET /api/products/low-stock` lists `out` products first, then `low` ones by stock, then by name.

**Q1.5 Why can't you change a product's unit after it has stock history?**
Every past movement was counted in the old unit. Switching from kg to bag would silently turn
"25 kg" into "25 bags". The service refuses with `UNIT_LOCKED`
(`test_unit_is_locked_once_stock_history_exists`). Switching a product to whole units is likewise
refused while its current stock is fractional (`STOCK_NOT_WHOLE`).

**Q1.6 Why deactivate instead of delete?**
Stock movements and audit rows refer to the product, and those tables are append-only. Deleting
the product would break that history. Deactivated products are hidden from lists unless
`include_inactive=true`, cannot receive stock movements (`PRODUCT_INACTIVE`) and are not
answered in the chat.

**Q1.7 Why are prices optional?**
Module 1 is about stock. Many kirana products have no fixed price, and Module 2 decides how
sale lines use prices. Prices are integer paise, like all money (the `Paise` strict-integer
type plus a database CHECK of ≥ 0). Floats and negative prices are rejected
(`test_schema_rejects_floats_strings_and_unknown_fields`).

*Judge questions to expect:* "What happens to old stock if I rename a product?" Nothing. Stock
is linked by product id, and a rename only changes `name` and `name_key`; the change is audited.
"Can two shops have a product with the same name?" Yes. Uniqueness is per shop
(`test_names_are_unique_per_shop_ignoring_case_and_punctuation`).

---

## 2. Product aliases and normalization

**Q2.1 What is `product_key`?**
`products/normalize.py`: NFKC normalization, case-folding, every Unicode punctuation character
turned into a space, then spaces collapsed. "Parle-G", "parle g" and "PARLE  G" all become
`parle g`. It is the only key used for exact matching.

**Q2.2 Do "Maggi" and "మ్యాగీ" match?**
Not by themselves. Different scripts give different keys. They meet only when the
shopkeeper adds "మ్యాగీ" as a confirmed alias of Maggi (`POST /api/products/{id}/aliases` with
`confirmed: true`). This follows the same rule as Round 2 customer names: phonetic or
transliteration similarity gives suggestions, never a match.

**Q2.3 How does the chat find a product from a sentence?**
`products/service.py`, `resolve(words)` tries every run of consecutive words, longest first. The
first run whose key exactly matches an active product's name or one of its confirmed aliases
wins:
- one product matches: `found`;
- several products share that name or alias: `ambiguous`, and all of them are listed;
- nothing matches: `not_found`, with up to 5 suggestions by shared word or phonetic key.

An English singular or plural also matches ("egg" finds "Eggs", `test_singular_and_plural_names_match`).
Suggestions are never chosen automatically (`test_unknown_product_offers_suggestions_without_choosing`).

**Q2.4 Why allow the same alias on two products?**
*Superseded on 11 December 2026 (Shop-specific Memory, the user's decision): the alias API and the
chat now refuse an alias another product already has (409 `ALIAS_TAKEN`), so one name finds one
product; see Q44.6. The listing rule below still protects older data.* Module 1 answer:
Local names really are shared. "chawal" can mean Sona Masoori or Basmati. The alias is unique
per product, not per shop, so the chat lists both instead of guessing
(`test_a_shared_alias_lists_every_product`). An alias cannot duplicate one the product already
has, in any spelling that gives the same key (`ALIAS_ALREADY_KNOWN`).

**Q2.5 What does an alias record?**
The alias as written, its key, its script (latin, devanagari, telugu) and a language guess. A
Telugu alias records `script: telugu`, `language: te` (`test_aliases_need_confirmation_are_unique_and_audited`).
Adding and removing aliases are audited.

*Trade-off:* exact matching sometimes says "not found" when a person could guess what was meant.
We accept that. A wrong product would mean wrong stock (and in Module 2, a wrong sale), while
"not found, did you mean Maggi?" costs one extra sentence.

---

## 3. Movement-based stock calculation

**Q3.1 Where is the stock number stored?**
Nowhere. There is no `stock` column. `inventory/stock.py` computes stock as
`SUM(quantity_delta_milli)` over a product's movements (`stock_of`, `stock_levels` for many
products). This is the same idea as the Round 2 ledger, where a customer's balance is the sum of
`balance_delta_paise`.

**Q3.2 Why not keep a stock column and update it?**
A stored total can drift from its history: a bug, a crash between two writes, or a manual edit
can make them disagree, and then neither can be trusted. With a sum, history and stock are the
same data. The cost is a SUM per read. The `(shop_id, product_id, id)` index makes that cheap at
kirana scale. If it ever gets slow, a snapshot table can be added later without changing the rule.

**Q3.3 Why integer thousandths?**
The approved decision was that quantities, like money, never pass through floats. 2.5 kg is
stored as `2500`, and 1 packet as `1000`. Sums are exact. `format_quantity` turns 25500 into
"25.5" with integer arithmetic only (`app/core/quantity.py`; the frontend copy is
`frontend/src/lib/quantity.ts`). Whole-unit products accept only multiples of 1000
(`QUANTITY_NOT_WHOLE`). One movement or stock level is capped at one million units to catch typos.

**Q3.4 Example: opening stock 12 packets, then a count of 9.**
The opening movement is `+12000`. The count adjustment sends `counted_milli: 9000`, and the server
computes the delta, `−3000`. Stock = 12000 − 3000 = 9000
(`test_adjustment_by_count_computes_the_change`). The movement history shows running stock
10000 → 7000 → 10000 for an opening, an adjustment and its reversal
(`test_movement_history_is_newest_first_with_running_stock`).

---

## 4. Append-only database design and triggers

**Q4.1 Which tables are append-only?**
`transactions` (Round 2, migration 0002), and from Module 1 `stock_movements` and `audit_events`.

**Q4.2 How is that enforced?**
By SQLite triggers created in migration 0006: `trg_<table>_no_update` and `trg_<table>_no_delete`
run `BEFORE UPDATE` / `BEFORE DELETE` and `RAISE(ABORT, '<table> are append-only')`. They refuse
the change even from a raw SQL connection, not just through the API
(`test_stock_movements_are_append_only` tries all four statements).

**Q4.3 Then how is a mistake corrected?**
With a new row: a reversal movement that cancels the original, with a reason. This is the same as
Round 2, where a wrong sale is corrected by a reversal transaction.

**Q4.4 What other triggers does 0006 add?**
`trg_stock_movements_same_shop` and `trg_product_aliases_same_shop` (`BEFORE INSERT`). They refuse
a row whose `shop_id` differs from its product's shop (`the product belongs to another shop`).
The services already filter by shop; the triggers are a second line of defence
(`test_database_refuses_a_movement_for_another_shops_product`).

**Q4.5 Which CHECK constraints protect `stock_movements`?**
`inventory/models.py`:
- the delta is never zero;
- an opening is always positive;
- adjustments and reversals have a reason;
- `kind = 'reversal'` exactly when `reverses_id` is set;
- `counted_milli` appears only on adjustments.

`reverses_id` is unique, so a movement can be reversed only once, even under a race.
`(shop_id, idempotency_key)` is unique.

*Trade-off:* the CHECK already allows the kinds `purchase` and `sale`, which nothing writes yet.
SQLite can only change a CHECK by rebuilding the table, so allowing them now saves Module 2 a
risky rebuild of a table that holds data. It is the one forward-looking item in the schema, and
it is documented.

---

## 5. Opening stock, adjustments and reversals

**Q5.1 What kinds of movement exist in Module 1?**

| Kind | Rule | Error codes |
|---|---|---|
| `opening` | Once per product, positive quantity | `OPENING_STOCK_EXISTS` (409) |
| `adjustment` | Exactly one of `delta_milli` (signed) or `counted_milli` (≥ 0); a reason is required | `ADJUSTMENT_REASON_REQUIRED`, `ADJUSTMENT_NO_CHANGE` |
| `reversal` | Undoes one opening or adjustment, once, with a reason | `MOVEMENT_NOT_REVERSIBLE`, `ALREADY_REVERSED` (409), `REVERSAL_REASON_REQUIRED` |

All kinds check `PRODUCT_INACTIVE`, `STOCK_NOT_TRACKED`, `QUANTITY_NOT_WHOLE`,
`STOCK_WOULD_GO_NEGATIVE` and `QUANTITY_TOO_LARGE`.

**Q5.1a Where is the 1,000,000-unit limit enforced, and why in two places?**
Both use `MAX_QUANTITY_MILLI` in `core/quantity.py`. Form requests are refused by the request schema
(`QuantityMilli`, 422 `VALIDATION_ERROR`). The chat reads the quantity from a message, so no request schema sees
it; `plan_lines` therefore calls `require_quantity_in_range` for every sale and purchase line, tracked or not.
The chat's preview and its confirmation both go through `plan_lines`, so an invalid quantity never becomes a
pending action, and one already stored fails at the yes with nothing saved (`tests/test_chat_quantity_limit.py`).

**Q5.2 Can stock go negative?**
Not for a tracked product. Any change that would leave stock below zero is refused with
`STOCK_WOULD_GO_NEGATIVE`, and the details show current and resulting stock
(`test_stock_never_goes_below_zero`). Reversing an opening is refused when later removals depend
on it. This applies the approved decision that insufficient stock blocks the change. Module 2
will use `STOCK_INSUFFICIENT` for sales.

**Q5.3 Why can't a reversal be reversed?**
That would allow endless chains and make history hard to read. To correct a wrong reversal, make
a new adjustment. A reversal of a reversal gets `MOVEMENT_NOT_REVERSIBLE`.

**Q5.4 Why does an adjustment by count store `counted_milli`?**
So the history shows what the shopkeeper actually counted, not only the computed difference.
It also makes a retry safe (see Q7.4).

---

## 6. Preview and confirmation workflow

**Q6.1 How does a stock change happen?**
In two steps, like the Round 2 ledger:
1. `POST /api/inventory/adjustments/preview` (or `…/reversal/preview`) validates and returns
   stock before, the delta and stock after. It saves nothing (`test_opening_stock_preview_saves_nothing`).
2. `POST /api/inventory/adjustments` with `confirmed: true` and an `idempotency_key` saves it.

**Q6.2 What does the confirmation schema check?**
`app/core/confirmation.py`, `Confirmation`: `confirmed` must be a strict boolean and must be
`true`, and the key must be 8–64 characters of `[A-Za-z0-9_-]`. Missing or false confirmation is
422, and nothing is saved (`test_commit_requires_explicit_confirmation`). The ledger now imports
the same class; its behaviour did not change.

**Q6.3 Does the commit trust the preview's numbers?**
No. The commit recomputes everything inside its own transaction. The preview is information for
the person; the commit decides. If stock changed in between, the commit sees the new stock.

**Q6.4 Do chat stock questions use preview/confirm?**
They don't need it. They are read-only. Stock changes through the chat (for example, recording a
purchase by voice) are not part of Module 1.

---

## 7. Idempotency and duplicate prevention

**Q7.1 What problem does the idempotency key solve?**
A shop's network drops, and the phone retries "confirm". Without a key, stock would change twice.
The client makes one key per confirmation. The server stores it on the movement, unique per shop.

**Q7.2 What happens on a retry?**
`app/core/idempotency.py`, `find_replay`. If the key exists and the request is the same, the
original movement is returned with HTTP 200 and `replayed: true`, and nothing new is written. If
the key exists but the request differs, the server returns 409 `IDEMPOTENCY_KEY_REUSED`.
Tests: `test_a_retried_confirmation_changes_stock_once`,
`test_a_reused_key_for_a_different_request_is_refused`.

**Q7.3 What counts as "the same request"?**
The same kind, product and reason, plus the same quantity (opening), the same delta, or the same
counted value (`record_adjustment`, `same()` in `inventory/service.py`).

**Q7.4 Why doesn't a replayed count adjustment recompute against today's stock?**
Because the replay check runs before any calculation. A count of 7 confirmed once must not
become a second adjustment when stock later changed
(`test_a_count_replay_does_not_recompute_against_new_stock`).

**Q7.5 What about two identical confirmations at the same moment?**
Every transaction starts with `BEGIN IMMEDIATE` (`app/core/db.py`), which takes SQLite's write
lock first. The second request waits, then finds the first one's key and replays. Eight parallel
identical requests give one 201 and seven 200s, with stock changed once
(`test_concurrent_identical_confirmations_change_stock_once`). If a unique constraint still trips,
`commit_or_conflict` turns it into 409 `WRITE_CONFLICT` instead of a 500.

**Q7.6 And two different removals at once?**
The same lock makes "read stock, check, insert" one step. With 3 packets and six parallel
requests to remove 1, exactly three succeed, three get `STOCK_WOULD_GO_NEGATIVE`, and stock ends
at 0 (`test_concurrent_removals_never_take_stock_below_zero`).

**Q7.7 Is the same key in two shops a clash?**
No. Keys are unique per shop (`test_the_same_key_in_two_shops_is_two_movements`).

---

## 8. Audit logging and transaction boundaries

**Q8.1 What does an audit row contain?**
`audit/models.py`: shop, `actor_user_id`, action, entity type and id, `before` and `after` JSON,
and the time. Actions in Module 1: `product.created`, `product.updated`, `product.alias_added`,
`product.alias_removed`, `stock.opening`, `stock.adjustment`, `stock.reversal`.

**Q8.2 Why only the changed fields?**
`audit.service.changes()` keeps only the fields that differ. A price change records
`{"selling_price_paise": 4500}` → `{"selling_price_paise": 4800}`, which is easy to read and
small to store. An update that changes nothing writes no audit row
(`test_an_update_that_changes_nothing_writes_no_audit_row`).

**Q8.3 Why is the audit row written in the same transaction as the change?**
`audit.service.record` only adds the row and never commits. The caller commits the change and
its audit row together. Either both are saved or neither is, so there is never a change without
an audit row, or an audit row for a change that rolled back.

**Q8.4 Who is the actor?**
Nobody yet: `actor_user_id` is null (`test_every_stock_change_is_audited`). Users arrive in
Module 4. The column exists now so the table does not need changing later.

**Q8.5 Is everything audited?**
No. Round 2 operations (customer edits, sales, repayments, reversals) are not in the audit log
yet. That is planned for Module 4. The Round 2 ledger is already append-only, so its history is
kept, but without a "who".

*Judge question:* "Could an attacker delete the audit log?" Not through the app or a normal SQL
`DELETE`, because the triggers refuse it. Someone with the database file could drop the
triggers. The log protects against mistakes and bugs, not against a person who controls the
server. We don't claim more than that.

---

## 9. Database migration 0006

**Q9.1 What does `0006_products_inventory_audit` do?**
It creates `audit_events`, `products`, `product_aliases` and `stock_movements` with their indexes,
plus the append-only and same-shop triggers. It does not alter any existing table.
`backend/alembic/versions/0006_products_inventory_audit.py`.

**Q9.2 How do you know existing data survives?**
`test_upgrade_from_0005_keeps_every_row_and_adds_the_new_tables` fills a 0005 database with
customers, a Telugu alias, a split cash/UPI/credit sale and a UPI repayment. It upgrades and
checks that every row of every existing table is identical, the new tables and all triggers
exist, and `PRAGMA foreign_key_check` is clean.

**Q9.3 What does the downgrade do?**
If the four tables are empty, it drops the triggers, indexes and tables
(`test_downgrade_of_an_empty_0006_restores_0005`). If any of them has rows, it refuses with
"Refusing to downgrade 0006 …" and changes nothing (`test_downgrade_is_refused_while_products_exist`).
Dropping a table full of stock history is not something a migration should do quietly.

**Q9.4 Why wasn't 0006 a table rebuild like 0005?**
Nothing existing needed to change. Adding tables is the lowest-risk kind of migration on SQLite.

**Q9.5 What must happen before deploying 0006?**
Back up the database. The Docker backend runs `alembic upgrade head` when it starts, so 0006
applies on the next rebuild. The local development database was backed up to
`backend/data/dukaansaathi-backup-before-0006.db`. The Docker volume has not been backed up or
migrated yet: that is pending.

**Q9.6 What changed in older tests because of 0006?**
Three tests in `test_migration_0005.py` used `head` when they meant 0005. They were pinned to
`0005_upi_payments`. One test that starts the app now upgrades to head first. No check was
weakened.

---

## 10. Shop-level data isolation

**Q10.1 How is the shop chosen?**
The `X-Shop-Id` header, read by the `ShopId` dependency (`app/modules/shops/deps.py`; default shop
1). **This is demo-level shop selection, not authentication.** Anyone can send any shop id.
Login and sessions are Module 4.

**Q10.2 What isolation exists today?**
- Every product, alias, movement and audit query filters by shop.
- Another shop's product gives 404 `PRODUCT_NOT_FOUND`, and its movement gives 404
  `MOVEMENT_NOT_FOUND`. A 404 rather than 403 means another shop's ids are not revealed.
- Names, SKUs and idempotency keys are unique per shop, not globally.
- The database's same-shop triggers refuse cross-shop alias and movement rows.
- Chat stock answers only see the asking shop's products.

Tests: `test_products_are_invisible_across_shops`, `test_stock_is_invisible_and_unchangeable_across_shops`,
`test_stock_answers_are_scoped_to_the_shop`.

**Q10.3 What isolation is missing?**
Real authentication (L5: `GET /api/shops` lists every shop and `POST /api/shops` is open), and
database-level same-shop checks for the Round 2 tables (L6). Both are planned for Module 4.

---

## 11. English, Hindi and Telugu stock questions

**Q11.1 Which questions are understood?**

| Kind | Examples |
|---|---|
| `stock`, one product | "How many Maggi packets are left?", "How much rice is left?", "Maggi kitne bache hain?", "मैगी कितने बचे हैं?", "మ్యాగీ ఎన్ని మిగిలాయి?" |
| `stock`, all products | "Show stock" |
| `low_stock` | "Which products are running low?", "What is out of stock?", "kaun sa saman kam hai?", "कौन सा सामान कम है?", "ఏ సరుకులు తక్కువగా ఉన్నాయి?" |

**Q11.2 How does detection work?**
It is rules-first, with no LLM, in `assistant/nlu/requests.py`, `_stock_request`:
1. If the message has an amount, it is a sale or payment, never a question.
2. If it has balance, history, summary, today, customer, payment, yes/no or cancel words
   (`_NOT_STOCK`), it is not a stock question. So "Ravi ka baaki kitna bacha hai?" stays a balance
   question even though "bacha" also means "left".
3. It needs a stock word ("stock", "left", "बचे", "మిగిలాయి") or a low word ("low", "कम",
   "తక్కువ").
4. The remaining words, apart from known non-product words, units and numbers, are the product
   words. "Parle-G" is kept as one word. If there are product words, the kind is `stock`. If
   there are none, a low word makes it `low_stock`; otherwise it is `stock` for every product.

The words live in `assistant/nlu/lexicon.py` (`stock_words`, `low_words`, `product_words`,
`stock_filler` per language, and `GROCERY_WORDS`), following the project rule that language words
go in the lexicon, not the parser.

**Q11.3 Why do grocery words like "rice" need special care?**
Round 2 lists "rice", "sugar", "dal" and others as stop words so they are never taken as customer
names. In a stock question they are the product. `GROCERY_WORDS` takes them out of the
non-product set for stock questions only (`"How much rice is left?"` → product words `["Rice"]`).

**Q11.4 Which language is the reply in?**
The conversation's language, as for every Round 2 reply. Templates are in
`assistant/locales/{en,hi,te}.py` (`stock_line`, `low_stock_header`, `stock_not_found` and
others), including unit names per language. Quantities are formatted by the backend. Example:
"Maggi: 4 पैकेट बचे हैं (कम)।" and "Maggi: 4 ప్యాకెట్లు మిగిలాయి (తక్కువ)."
(`test_hindi_and_telugu_answers_use_aliases`). The Hindi and Telugu text still needs a native
speaker's review.

**Q11.5 Does a stock question change anything?**
It changes no business data (products, stock, audit, ledger, pending actions):
`test_stock_questions_change_nothing` compares a snapshot of those tables before and after. Like
every chat message, the question and reply are stored as conversation turns.

**Q11.6 What if a stock question arrives in the middle of a sale?**
The answer is given, then the open question is asked again, and the sale continues exactly where
it was (`test_a_stock_question_during_a_sale_keeps_the_sale`). A waiting preview is still
confirmable afterwards (`test_a_stock_question_while_a_preview_waits_keeps_the_preview`).

**Q11.7 What was the L4 bug?**
"Which products are running low?" made "Which" the customer's first name, because "which" was not
a known word. "which" / कौन / ఏవి are now question words, and the message is a `low_stock`
question (`test_which_is_no_longer_read_as_a_customer_name`).

**Q11.8 How does the frontend show the answer?**
`frontend/src/features/assistant/AssistantResultCard.tsx` renders `stock` and `low_stock` results
(types in `frontend/src/api/types.ts`). It shows every number exactly as the server sent it, and
suggestions only as text (`ChatScreenStock.test.tsx`, 6 tests). It has not yet been checked in a
real browser.

**Q11.9 Does voice work for stock questions?**
The Round 2 voice flow fills the composer with the transcript, and the shopkeeper sends it, so a
spoken stock question goes through the same text path. This was not tested live with Sarvam in
Module 1, so treat it as expected rather than verified.

---

## 12. How Module 1 extends Round 2 without replacing it

**Q12.1 Which Round 2 files changed, and how?**
- `ledger/schemas.py`: `Confirmation` is imported from `app/core/confirmation.py`. It is the same
  class with the same behaviour.
- `main.py`: includes the three new routers.
- `alembic/env.py`: imports the new models.
- `assistant/nlu/lexicon.py`, `rules.py`, `requests.py`: new words and the stock request.
- `assistant/dialogue.py`: one routing branch for stock questions.
- `assistant/locales/*.py`: new templates.
- Frontend `types.ts`, `AssistantResultCard.tsx`, `strings.ts`: the stock card.

No sale, repayment, customer, report or voice behaviour was changed.

**Q12.2 How do you know nothing broke?**
All 1,170 Round 2 backend tests still pass inside the 1,279 total (109 new). All 181 earlier
frontend tests pass inside the 187 total. Round 2 parser behaviour for sales was re-checked: L2 and
L3 behave as before (still open, as planned).

**Q12.3 Which Round 2 patterns did Module 1 reuse?**
- Integer values instead of floats.
- Append-only rows with reversals.
- Preview then confirmed, idempotent commit.
- `BEGIN IMMEDIATE`.
- Exact normalized matching with suggestions only.
- Confirmed aliases.
- `ShopId` scoping and the `DomainError` JSON shape.
- Rules-first NLU with lexicon words.
- Templates per language.

---

## 13. Bugs: root causes, status and evidence

| # | Issue and root cause | Status | Evidence |
|---|---|---|---|
| **L4** | "Which" became a customer name: "which" was not in any known-word list, so the name extractor took it. | **Fixed (Module 1)** | `test_which_is_no_longer_read_as_a_customer_name` |
| **L1 / Bug 13** | In the "cash or UPI?" answer, a different amount is ignored. Root cause: the `awaiting == "method"` branch of `dialogue.py` reads only the method and never compares the amount with the one held. | Open, planned for the start of Module 2 | Reproduced 8 Dec 2026 (Round 2 audit). The preview shows the mismatch, and nothing saves without a yes. |
| **L2** | Expenses and purchases are read as sales. Root cause: intent falls back to "sale" whenever money is present. | Open (Modules 2 and 3) | Re-checked 2026-12-10: both messages give intent `sale` |
| **L3** | In "I sold 3 Maggi packets for 15 each", 3 is read as money. Root cause: a number is a quantity only when a unit word follows it directly. | Open (Module 2) | Re-checked 2026-12-10: amounts ₹3 and ₹15 |
| **L5** | Shop listing and creation are open to anyone. | Open (Module 4) | — |
| **L6** | No database-level same-shop check on Round 2 tables. | Open (Module 4). New Module 1 tables have triggers. | `test_database_refuses_a_movement_for_another_shops_product` |
| **L7** | Ledger dates are always server time. | Open (Module 2) | — |
| **L8** | `dialogue.py` is large. | Contained (stock answers in their own module) | — |
| **L9** | No CI or browser end-to-end tests. | Deferred | — |
| **L10** | Containers run as root; ports open on all interfaces. | Deferred | — |
| **L11** | `AGENTS.md` copies `CLAUDE.md`. | Kept in step by hand | — |
| **Bug 17** | Stale comment and unreachable constant in `providers/registry.py`. | Open, harmless | — |

Problems found while building Module 1, all fixed before the final test run:
- Two 0005 migration tests assumed `head` was 0005 (the first full run had 2 failures).
- Telugu "తక్కువగా" and Hindi "sa" were not recognised at first, and "Parle-G" was split.
- Two new tests had wrong expectations ("Chawal" capitalisation; a frontend pattern that matched
  "Matchbox"). The tests were corrected, not the code.

---

## 14. Test evidence (2026-12-10)

| Suite | Result |
|---|---|
| Backend `pytest` | **1,279 passed** in 117.22s, 0 failed, 0 skipped (baseline before Module 1: 1,170) |
| Frontend `npm test` | **187 passed**, 16 files (baseline: 181, 15 files) |
| Frontend `npm run lint` (oxlint) | clean, exit 0 |
| Frontend `npm run build` | successful, exit 0 |

New backend tests: `test_products.py` 36, `test_inventory.py` 32, `test_migration_0006.py` 3,
`test_assistant_stock.py` 38 (109 in total). New frontend tests: `ChatScreenStock.test.tsx` 6.

---

## 15. Rapid-fire mentor and judge questions

- **"Why SQLite?"** It is one file, needs zero setup, and handles a single shop's write volume.
  `BEGIN IMMEDIATE` and WAL give safe concurrent writes. Moving to Postgres later would keep the
  same rules.
- **"Why not let the LLM answer stock questions?"** The hard rule is that the LLM only proposes
  structured data. Stock questions don't even need it: rules detect them, and the numbers come
  from the database.
- **"What if the shopkeeper sells something that isn't in stock?"** In Module 1 there are no
  product sales yet. In Module 2 (approved), a tracked product's sale is blocked with
  `STOCK_INSUFFICIENT`, and untracked products can always be sold.
- **"Is stock ever estimated?"** No. It is always the exact sum of recorded movements.
- **"What is the riskiest part of Module 1?"** Migration 0006 on the real Docker database. That
  is why the backup step is documented and the downgrade refuses to drop data.
- **"Is `X-Shop-Id` secure?"** No. It is demo-level shop selection. Authentication is Module 4.
- **"Is UPI or anything else verified?"** Not relevant to Module 1. As in Round 2, UPI is only
  what the shopkeeper declares.
- **"What's left?"** Module 2 (Bug 13, purchases, sales that move stock), Module 3 (expenses
  and reports), Module 4 (authentication, users, audit of Round 2 operations). Also pending: a
  products screen, learning product aliases in the chat, a browser check of the stock card, the
  Docker deployment of 0006, and native-speaker review.

---

# Module 2: Bug 13, L2, L3, purchases and product lines on sales

Status: **implemented and automated-tested** (results in section 21). **Pending**: a browser check
of the Purchases screen and the chat's item rows, the Docker deployment of migration 0007, and
native-speaker review of the new Hindi and Telugu text. Recording purchases in the chat is
**not built** (see Q19.4).

## 16. Bug 13: the amount in the "cash or UPI?" answer

**Q16.1 What was the bug, exactly?**
When the assistant asked "Was ₹500 paid by cash or UPI?" and the shopkeeper answered "UPI 300",
the answer's method was applied to ₹500 and the 300 was ignored. The preview showed it and
nothing saved without a yes, but the preview was wrong.

**Q16.2 What was the root cause, and how was it confirmed?**
The `awaiting == "method"` branch in `assistant/dialogue.py` read only the cash/UPI word and
never looked at amounts in the answer. It was reproduced in 6 cases before fixing: sale and
repayment, in English, Hindi and Telugu. The repayment case had only been suspected before.

**Q16.3 What is the fix?**
Every amount in the answer must equal the amount asked about (`method_for` for a sale, the
repayment amount for a payment). Otherwise the assistant asks again, using the normal retry limit
(after `MAX_RETRIES` it starts over), and nothing changes. A correct answer still needs an
explicit yes. Tests: `test_bug13_method_amount.py` (17).

## 17. L2: purchases, expenses and ambiguous messages

**Q17.1 Why were expenses and purchases read as sales?**
`rules.parse` ended with `elif sale_cue or money_mentions: intent = "sale"`, and the lexicon had
no purchase or expense words. Any message with money became a sale.

**Q17.2 How are they recognised now?**
Before the Round 2 rules, `_intent_l2` looks for explicit words only:
- purchase: a first-person word with a buying verb (in English the pronoun within three words
  before the verb: "I bought"), a restock word, or a supplier word with a buying verb;
- expense: rent, electricity, salary, wages, kharcha and their Hindi and Telugu forms;
- ambiguous: purchase or expense words together with sale, repayment or walk-in words, purchase
  and expense words together, or a supplier word alone ("paid supplier 500").
If none of these words appear, the Round 2 logic runs unchanged.

**Q17.3 Can a product name and an amount make a purchase?**
No (safeguard 3). "Rice 500" or "24 Maggi 300" stay what they were in Round 2. Tests in
`test_l2_l3_parsing.py` check this.

**Q17.4 What does the chat do with each?**
- Expense: "Recording expenses … is not available yet. Nothing was saved." (Module 3 builds it.)
- Purchase: it is understood as stock you bought; the chat says purchases are recorded on the
  Purchases screen and saves nothing.
- Ambiguous: it asks the shopkeeper to say it again, with an example of each.
In all three cases an entry in progress keeps its question, and nothing is written
(`test_l2_chat.py`, `test_chat_sale_lines.py`).

**Q17.5 Did "Ramesh 500" change?**
No (safeguard 1). It is still a sale whose total the assistant asks about, then "how much was
paid?", then a preview that needs a yes (`test_ramesh_500_keeps_its_round_2_flow_and_needs_a_yes`).

**Q17.6 How do you know Round 2 behaviour is preserved?**
`tests/fixtures/round2_intent_baseline.json` holds 914 phrases (384 sales) with the intent, name,
walk-in flag and amounts produced by the committed Round 2 parser (HEAD `9054c18`), taken from
the Round 2 tests and evaluation fixtures. `test_round2_intent_baseline.py` compares every phrase
with today's parser. The only allowed difference is the L4 "Which" change from Module 1.

**Q17.7 "Ramesh bought rice for 500": sale or purchase?**
Sale, as in Round 2: "bought" without a first-person or supplier word is the customer buying.
"I bought rice for 500" is a purchase.

## 18. L3: quantities and unit prices

**Q18.1 Why was 3 read as money in "I sold 3 Maggi packets for 15 each"?**
`numbers.find_numbers` made a number a quantity only when a unit word came directly after it.
"Maggi" sat between 3 and "packets".

**Q18.2 What changed?**
A unit may follow up to two product words, provided those words are not sale, payment, name or
other blocking words. Bulk units (sack, tin, carton, बोरी, डिब्बा, బస్తాలు, డబ్బా…) were added.
"Ravi 200 rice packets" is now a quantity of 200, not a ₹200 sale, the same as Round 2 already
treated "Ravi 2 kg rice".

**Q18.3 What about "15 each" or "60 per kg"?**
A unit-price word (`UNIT_PRICE_WORDS`: each, per, प्रति, చొప్పున…) after an amount makes it a
price. It never becomes a quantity and never becomes the sale total. The chat asks "How much was
the total sale?" and never multiplies on the shopkeeper's behalf
(`test_a_unit_price_is_never_taken_as_the_total`, en/hi/te).

## 19. Purchases

**Q19.1 What does a purchase record?**
`purchases`: supplier (free text), date, total (= sum of lines), amount paid now, its method
(cash or UPI), payment status and outstanding amount. `purchase_lines`: product, quantity in
thousandths, line total and the stock movement it made.

**Q19.2 How are paid, partial and unpaid decided?**
From the amounts: paid = total is "paid", 0 is "unpaid", in between is "partial". A database
CHECK makes the stored status match the amounts. Outstanding = total − paid. A paid amount must
have a method (`PAYMENT_METHOD_REQUIRED`); the method is never assumed. Supplier accounts and
later supplier payments are out of scope (approved decision 3).

**Q19.3 What are the date rules?**
`purchased_on` defaults to today in the business timezone and cannot be in the future
(`PURCHASE_DATE_IN_FUTURE`). Back-dating is allowed. This fixes L7 for purchases only; ledger
sales still use server time.

**Q19.4 Why can't the chat record a purchase yet?**
Chat writes go through `pending_actions`, a Round 2 table whose `kind` CHECK allows only sale
and repayment, and whose confirmed actions must point to a ledger transaction. Supporting
purchases means rebuilding that table, a change to working Round 2 functionality, so it waits
for approval. Purchases are recorded on the Purchases screen or through the API.

**Q19.5 How is a purchase corrected?**
With a reversal row (append-only, like the ledger): negated amounts, a reason, and reversal
movements that take the goods back out of stock. If some of the goods were already sold or
adjusted, the reversal is refused with `STOCK_WOULD_GO_NEGATIVE`.

## 20. Product lines on ledger sales

**Q20.1 Did the ledger's `transactions` table change?**
No. `sale_lines` is a new table that points to the sale's transaction and to the stock movement
each line made.

**Q20.2 What happens to a sale without lines?**
It runs exactly the Round 2 code: no `sale_lines` read or write, and the response has no
`lines` / `sale_lines` keys at all (an existing Round 2 test compares the full preview body).

**Q20.3 What are the rules for a sale with lines?**
Lines add up to the total (`SALE_LINES_TOTAL_MISMATCH`). A stock-tracked product cannot be sold
beyond its stock (`STOCK_INSUFFICIENT`, approved decision 1); untracked products sell freely. The
Round 2 rules still apply: credit needs a customer, cash + UPI + credit = total. The sale, lines,
movements and audit event are one transaction. A replay with the same key must have the same
lines, or it is `IDEMPOTENCY_KEY_REUSED`.

**Q20.4 What does reversing such a sale do?**
The ledger reversal also adds reversal movements that put the stock back (`sale.stock_restored`
in the audit log). Reversing a Round 2 sale touches no stock.

**Q20.5 When does a chat sale get a product line?**
Only when the message has exactly one quantity and its other words exactly match one active
product (name or confirmed alias, `products.resolve`). An unknown product, two quantities or an
ambiguous name leave a Round 2 sale with no line. The line's total is the sale total, the preview
shows the item and the stock after, and saving still needs a yes.

## 21. Module 2 test evidence (2026-12-10)

| Suite | Result |
|---|---|
| Backend `pytest` | **2,336 passed in 152.54s, 0 failed, 0 skipped (2,329 at the first clean full run; 7 tests were added after it for unit prices)** |
| Frontend `npm test` | **194 passed, 18 files (187 and 16 files after Module 1)** |
| Frontend `npm run lint` (oxlint) | clean |
| Frontend `npm run build` | successful |

New backend tests: `test_bug13_method_amount.py` 17, `test_l2_l3_parsing.py` 46,
`test_round2_intent_baseline.py` 922, `test_l2_chat.py` 12, `test_purchases.py` 26,
`test_sale_lines.py` 14, `test_migration_0007.py` 4, `test_chat_sale_lines.py` 16. New frontend
tests: `PurchasesScreen.test.tsx` 5, `PendingActionCardLines.test.tsx` 2.

Bug status after Module 2:

| # | Issue | Status | Evidence |
|---|---|---|---|
| **L1 / Bug 13** | Amount in the "cash or UPI?" answer ignored | **Fixed (Module 2)** | `test_bug13_method_amount.py` |
| **L2** | Expenses and purchases read as sales | **Fixed (Module 2)**; recording expenses is Module 3 | `test_l2_l3_parsing.py`, `test_l2_chat.py`, `test_chat_sale_lines.py` |
| **L3** | 3 read as money in "3 Maggi packets for 15 each" | **Fixed (Module 2)** | `test_l2_l3_parsing.py`, `test_a_unit_price_is_never_taken_as_the_total` |
| **L6** | No same-shop check on Round 2 tables | Open (Module 4); purchase and sale lines have triggers | `test_purchase_line_must_match_its_purchase_shop` |
| **L7** | Ledger dates always server time | **Partly fixed**: purchases take a date, never in the future; ledger sales unchanged | `test_backdated_purchase_is_allowed` |
| L4, L5, L8–L11, Bug 17 | As in section 13 | Unchanged | — |

Problems found while building Module 2, all fixed before the final run:
- The first full run after the sale-line changes had 2 failures. A Round 2 test compares the full
  sale preview body, and `lines: null` had appeared in it; the key is now omitted. A test that
  drives today's app against a database pinned at 0005 failed because every sale read
  `sale_lines`; sales without lines no longer touch it.
- "rice" is a grocery word the parser knows, so filtering known words dropped the product name in
  the chat; the filter was removed (`products.resolve` accepts only exact names anyway).
- "15 each" was previewed as a ₹15 total; "60 per kg" read 60 as a quantity. Both fixed (Q18.3).
- The purchase overpayment error reused `PAID_EXCEEDS_TOTAL`, whose message talks about a sale's
  cash and UPI; it is now `PURCHASE_PAID_EXCEEDS_TOTAL`.

## 22. Module 2: rapid-fire questions

- **"Can the AI record a purchase on its own?"** No. The LLM never writes. Purchases need a
  preview and a confirmation with an idempotency key. (At the Module 2 review the chat could not
  save them at all; since section 23 it can, only after an explicit yes.)
- **"What if I say 'paid supplier 500'?"** That is ambiguous: it is asked about, never saved.
- **"What stops double-counting stock on a retried request?"** The idempotency key. A replay
  returns the original purchase or sale (200, `replayed: true`), and stock moves once.
- **"Is the outstanding amount a supplier account?"** No. It is recorded on the purchase only.
  Supplier balances and later payments are out of scope.
- **"What's left?"** (At the Module 2 review.) Chat purchases, now done in section 23, Module 3
  (expenses and reports), Module 4 (authentication, users, audit of Round 2 operations), a
  product management screen, a browser check, the Docker deployment of 0006 and 0007, and
  native-speaker review.

# Chat purchases (after the Module 2 review)

## 23. Why a separate `pending_purchases` table

**Q23.1 Why couldn't chat purchases use the existing `pending_actions` table?**
Two CHECK constraints from migration 0004: `kind IN ('sale', 'repayment')`, and "confirmed <=>
`transaction_id` IS NOT NULL" where `transaction_id` points to the ledger's `transactions`. A
purchase is a row in `purchases`, not a ledger transaction, so a confirmed purchase action would
break the second rule and could not even be inserted under the first.

**Q23.2 Why not just alter the CHECK?**
SQLite cannot alter or drop a CHECK constraint. The only ways are rebuilding the table (copy,
drop, rename, recreate the partial unique index, check foreign keys) or editing `sqlite_master`
with `writable_schema`, which can corrupt the database. A rebuild changes a working Round 2 table,
so it was rejected in favour of an additive table.

**Q23.3 What exactly is additive about migration `0008_pending_purchases`?**
It only creates `pending_purchases`, one partial unique index and two triggers on that new table.
A test upgrades a populated 0007 database and compares every row of every existing table and the
exact `sqlite_master` entries of `pending_actions` before and after.

**Q23.4 What does it cost?**
A second, small confirmation module (`pending_purchases.py`) that repeats the `pending.confirm`
protocol, separate confirm / cancel endpoints, separate response fields and a second state key.

## 24. How chat purchases stay safe

**Q24.1 How is "one open preview per conversation" kept across two tables?**
In code, inside the turn transaction (which holds the SQLite write lock from `BEGIN IMMEDIATE`):
creating a purchase preview supersedes any live sale / repayment preview and any live purchase
preview; creating a sale or repayment preview supersedes a live purchase preview. In the
database: each table's partial unique index allows one pending row per conversation, and 0008's
trigger refuses a pending purchase while the conversation has a pending sale or repayment.
`pending_actions` gets no new trigger, because it was not to be modified.

**Q24.2 Walk through a confirmation.**
Read the action for this shop. Confirmed → return the same purchase (`replayed: true`).
Cancelled, superseded or failed → report it. Past `expires_at` → mark expired. Otherwise call
`purchases.record_purchase(commit=False)` with the action's idempotency key, then one conditional
UPDATE sets `status='confirmed'` and `purchase_id` together only if the action is still pending
and unexpired. If that UPDATE changes no row, or the purchase insert conflicts, the whole turn
rolls back and runs again. The conversation state is written with a version check and the turn
commits once.

**Q24.3 What if ten Confirm taps arrive at once?**
Tested: exactly one purchase is saved and stock rises once; the other nine get the same purchase
with `replayed: true`. A typed "yes" racing the button also saves once.

**Q24.4 Can the Round 2 confirm endpoint save a purchase by mistake?**
No. The ids are separate. `/api/assistant/actions/{id}/...` looks only in `pending_actions` and
`/api/assistant/purchase-actions/{id}/...` only in `pending_purchases`; a wrong id is 404. Tests
check both directions.

**Q24.5 Did Round 2 responses change?**
No. `pending_purchase` and `purchase_result` are left out of the JSON when empty, and a test
checks that a sale conversation's responses contain neither key.

**Q24.6 What does the chat ask, and what does it never guess?**
Product (exact name or confirmed alias; "sugar" not in the list is reported, not guessed),
quantity, total (a unit price such as "60 per kg" is never the total and never multiplied),
amount paid now ("nothing" = unpaid; more than the total is asked again), and cash or UPI when
something was paid. UPI is recorded as declared, never verified.

**Q24.7 What happens to a sale preview that is open when a purchase message arrives?**
It is superseded (nothing saved from it) and can no longer be confirmed; the same happens to a
purchase preview when a new sale request arrives. This is an intended change from the Module 2
review, when the chat kept the sale because it could not record purchases.

**Q24.8 What happens to sale previews already waiting when 0008 is applied?**
Nothing: 0008 does not touch `pending_actions`. A test creates a waiting sale preview, applies
the upgrade and confirms it afterwards.

## 25. Chat purchases: test evidence and what is still unverified

| Suite | Result (2026-12-10) |
|---|---|
| Backend `pytest` (full) | **2,369 passed in 145.88s, 0 failed, 0 skipped**; after the race tests (section 26): **2,379 passed in 203.88s, 0 failed, 0 skipped** |
| `test_chat_purchases.py` | 29 passed |
| `test_migration_0008.py` | 5 passed |
| Frontend `npm test` | **198 passed, 19 files** (`ChatScreenPurchase.test.tsx` adds 4) |
| oxlint / build | clean / successful |

Not yet verified: the chat purchase card in a real browser; the Docker deployment of 0006, 0007
and 0008 (back up the volume's database first); a native speaker's review of the new Hindi and
Telugu text. Known limits: one product per chat purchase; products must already exist; chat
purchases are dated today; "purchased rice" without a first-person or supplier word is still a
sale (Round 2 meaning); corrections like "UPI was 500" apply only to sale and payment previews.

## 26. Cross-table preview races

**Q26.1 Can two simultaneous requests leave both a purchase preview and a sale preview open?**
Not through the app. Only two functions insert previews, and both run inside a turn. Every turn
starts with `BEGIN IMMEDIATE`, so turns are serialized. Each preview creator supersedes every open
preview of the conversation in both tables, by conversation id. A turn that read a stale state
version rolls back completely, its preview included.

**Q26.2 The database has a trigger for one direction only. Why not add the other?**
The reverse trigger would have to be attached to the Round 2 `pending_actions` table, because
SQLite triggers fire only on their own table. It was decided (Option C) to leave that table
unchanged and prove the behaviour with a test instead.

**Q26.3 So what is not protected?**
A write that bypasses the app, such as a script or manual SQL, can add a sale preview beside an
open purchase preview. `test_direct_database_writes_are_guarded_in_one_direction_only` documents
this.

**Q26.4 How do you prove the race is handled, and that the test isn't flaky?**
`test_chat_purchase_races.py` (10 tests):
- requests released together (purchase vs sale, purchase vs repayment);
- forced orders in both directions: the first turn pauses inside its transaction after inserting
  its preview, and the second must not finish until it commits;
- a stale write that rolls the preview back, followed by a successful retry.

The forced tests wait on events and check outcomes, not timings. The file passed 10 runs in a row
(about 5–6 s each). With the replace step disabled in memory, 5 of its tests fail, so the tests
catch that bug.

**Q26.5 Would this still hold on PostgreSQL?**
The serialization comes from SQLite's single writer. On PostgreSQL the version-checked state write
would still roll back a turn that read a stale version, but the conversation row should then be
locked at the start of each turn (`SELECT ... FOR UPDATE`). That is a note for a future move, not
a current change.

| Suite | Result (2026-12-10) |
|---|---|
| `test_chat_purchase_races.py` | 10 passed; 10 runs in a row, 5.3–6.3 s each |
| Backend `pytest` (full) | **2,379 passed in 203.88s, 0 failed, 0 skipped** |
| Frontend `npm test` | **198 passed, 19 files**; oxlint clean; build successful |

# Module 3: shop finances (expenses and the finances report)

## 27. Expenses: design

**Q27.1 What is an expense in DukaanSaathi, and how is it different from a purchase?**
Money already paid out for running the shop: rent, electricity, salary, transport, maintenance
(shown as "Repairs"), supplies (shown as "Shop supplies"), other. Stock bought for resale is a purchase (it adds stock and may be unpaid); an
expense never touches stock and is always paid, in cash or UPI.

**Q27.2 Why must the payment method always be given?**
An expense is money that already left the shop, and the finances report splits cash and UPI. The
app never assumes a method (the same rule as Round 2 payments): the form has no default and the
chat asks "cash or UPI?". UPI is recorded as declared, never verified.

**Q27.3 Why fixed categories instead of free text?**
So the report can group them (`expenses_by_category`) without guessing. The optional note keeps
the detail ("December rent", "helper Raju"). The list is a CHECK constraint in the database too.

**Q27.4 How is an expense corrected?**
Never by UPDATE or DELETE (triggers refuse both). A reversal row with the negated amount, a
required reason and `reverses_id`; UNIQUE `reverses_id` allows one reversal per expense, and a
reversal cannot itself be reversed. Both rows keep the expense's date and method, so sums net out.

**Q27.5 What stops a double save when the network retries?**
The client sends `confirmed: true` and an idempotency key. The same key and the same request
return the original expense (`replayed: true`, 200); the same key with a different request is 409
`IDEMPOTENCY_KEY_REUSED`. UNIQUE (shop_id, idempotency_key) backs this up in the database.

**Q27.6 Did Module 3 change any Round 2 table?**
No. `0009_expenses` adds `expenses`; `0010_pending_expenses` adds `pending_expenses` and one trigger
on the Round 3 `pending_purchases` table. Tests compare every row and every existing schema object before and
after each upgrade, and prove that a sale preview waiting during the 0010 upgrade still confirms.

## 28. The finances report

**Q28.1 Why a new endpoint instead of adding expenses to the daily summary?**
The daily summary is a Round 2 contract: a test pins its whole response and the dashboard reads
it. A new endpoint (`/api/reports/finances`) adds money going out without changing it.

**Q28.2 How is "net movement" calculated, and why isn't it "cash in hand"?**
Cash collected (net cash sales + net cash repayments) − cash expenses − cash paid to suppliers;
the same for UPI. Opening cash, withdrawals, personal use and anything unrecorded are unknown, so
it is only the recorded movement. It can be negative. The word "cash in hand" appears nowhere.

**Q28.3 Why no profit?**
Purchases are stock bought, not the cost of what was sold. Sales − purchases − expenses would
treat unsold stock as a loss. Profit needs cost of goods sold, which the app does not track.

**Q28.4 Which day does a row count on?**
Ledger rows by the business day they were recorded (Asia/Kolkata), with ledger reversals on
their own day, exactly as in Round 2. Expenses and purchases by their own date, and their
reversals keep that date, so a correction changes the day the expense or purchase happened.

**Q28.5 How do you know the report agrees with the daily summary?**
A test records sales, a UPI split, a cash repayment, expenses and purchases, then asserts that the
finances report's cash, UPI and total collected equal the daily summary's for that day.

**Q28.6 What does "owed to suppliers" mean if supplier payments aren't tracked?**
Σ (total − paid) over all purchases: the unpaid amounts as recorded at purchase time. It falls
only when a purchase is reversed. Later supplier payments are out of scope (approved decision 3).

## 29. Expenses in the chat

**Q29.1 What starts a chat expense?**
Only explicit expense words that already existed in Module 2 ("expense", "rent", "kharcha",
"किराया", "అద్దె"…). New category words (transport, repair, auto…) only choose the category, so
the Round 2 intent of other messages is unchanged; the pinned Round 2 intent baseline still passes.

**Q29.2 What does the chat ask, and what does it never guess?**
The category (exactly one category word; two = ask), the amount (exactly one amount), and cash or
UPI. An amount in the method answer must be the amount asked about (the Bug 13 rule). Three
unusable answers start over. Nothing is saved until "yes" or Confirm (the card's buttons call
`POST /api/assistant/expense-actions/{id}/confirm|cancel`).

**Q29.3 What bug did you find while building it?**
M3-1: asked "what was this expense for?", the answer "rent" restarted the expense (because "rent"
is an expense word) and lost the amount already given. Now, while an expense is being collected,
an expense-word reply is the answer; only a message with a category and an amount starts again.
A test reproduced it before the fix.

**Q29.4 Can a conversation have a sale preview and an expense preview open together?**
Not through the app: every preview creator supersedes open previews in all three pending tables
inside the serialized turn. The database also refuses an expense preview beside a sale, repayment
or purchase preview, and a purchase preview beside an expense preview. Only a direct database
write could add a sale preview beside the others (Option C: no trigger on `pending_actions`).
A threaded test sends an expense and a sale (or purchase) at the same moment, six times each.

**Q29.5 Is the LLM involved?**
No. As for purchases, expense and ambiguous messages are never sent to the LLM.

## 30. Module 3 test evidence and what is still unverified

| Suite | Result (2026-12-10) |
|---|---|
| Backend `pytest` (full) | **2,443 passed in 193.03s, 0 failed, 0 skipped** |
| `test_expenses.py` / `test_finances_report.py` / `test_chat_expenses.py` | 19 / 9 / 30 passed |
| `test_migration_0009.py` / `test_migration_0010.py` | 3 / 3 passed |
| Frontend `npm test` | **205 passed, 21 files** (`ExpensesScreen.test.tsx` 3, `ChatScreenExpense.test.tsx` 4) |
| oxlint / build | no warnings / successful |

All manual checks are **PENDING**: browser checks of Modules 1–3 (stock card, Purchases screen,
chat purchase and sale item cards, Expenses screen and chat expense card); the Docker deployment
of 0006–0010 after backing up the volume's database; a native speaker's review of the Hindi and
Telugu text; Sarvam's written zero-data-retention confirmation.

**Rapid fire.** *Floats?* Never: integer paise, StrictInt. *Unpaid bill?* Not supported.
*Back-dated expense?* On the screen, never in the future. *Delete an expense?* No: reverse it.
*Customer deactivation?* Not built; never approved. *Module 4?* Not started.

# Module 4: authentication, shop isolation and audit of Round 2 writes

## 31. Authentication

**Q31.1 How does a shop owner sign in, and what does the server keep?**
`POST /api/auth/login` with username and password. The service finds the user (usernames are
lowercased and unique across shops, so a username names exactly one shop), verifies the scrypt
hash, and creates a `sessions` row holding only the SHA-256 of a 256-bit random token
(`secrets.token_urlsafe(32)`). The token goes to the browser once, in the `ds_session` cookie:
HttpOnly (page JavaScript cannot read it), SameSite=Lax, Path=/api, 12-hour Max-Age.

**Q31.2 Why server-side sessions and not JWTs?**
A session row can be revoked: logout, a password reset or deactivating the user sets
`revoked_at`, and the next request with that cookie is refused. A stateless JWT stays valid
until it expires unless you add a deny-list, which is a session table again. We already have a
database on every request, so the lookup costs one indexed query.

**Q31.3 Why store the token's hash instead of the token?**
If the database leaks, the hashes cannot be replayed as cookies. SHA-256 (not scrypt) is enough
here because the token is 256 random bits; slow hashing protects low-entropy passwords, not this.

**Q31.4 How are passwords stored?**
`hashlib.scrypt` from the standard library (approved decision 4, no new dependency), N=2^17,
r=8, p=1 (OWASP's scrypt guidance), a 16-byte random salt per password, 32-byte key, stored as
`scrypt$131072$8$1$<salt>$<hash>`. Each hash stores its own cost, so tests use N=2^10 for speed
while production hashes stay strong, and the cost can be raised later without breaking old
passwords. Verification uses `hmac.compare_digest`. One hash takes about 0.36 s on the
development laptop. Passwords are 8–128 characters (length rules, as NIST SP 800-63B suggests).

**Q31.5 Can an attacker find out which usernames exist?**
Not from the response: an unknown user, a wrong password and an inactive user all get the same
401 `LOGIN_FAILED` with the same message. Not from timing either: an unknown user is checked
against a dummy hash of the same cost (`test_unknown_user_wrong_password_and_inactive_user_look_the_same`).
The lockout is keyed by the typed username whether or not it exists, for the same reason.

**Q31.6 What stops password guessing?**
Five FAILED attempts for one username within 15 minutes lock it (429 `LOGIN_LOCKED`) until the oldest
failure leaves the window, even for the right password. A success never counts as a failure, and it
clears the count. Simultaneous guesses cannot slip past: per username, a check is admitted only while
failures + checks in progress < 5, and later attempts wait. 20 simultaneous wrong passwords give 5
`LOGIN_FAILED` and 15 `LOGIN_LOCKED`; 10 simultaneous correct logins all succeed (Q36.1). Limits: the
counts are in memory per process, so N workers allow 5 × N, and a restart clears them (Docker runs one
process).

**Q31.7 Why is there no password length limit in the login schema?**
FastAPI's validation errors echo the input back, which would put the password in a 422 response
(and possibly in proxy logs). The schema accepts any string; the service caps the work at 1,024
characters and answers `LOGIN_FAILED` (`test_a_huge_password_is_refused_without_being_echoed`).

**Q31.8 How is the first owner created? Isn't that a backdoor?**
`scripts/manage_users.py create-owner --shop-id 1 --username …` on the server (or
`docker compose exec backend python scripts/manage_users.py …`). The password is typed at a
hidden prompt twice, or piped with `--password-stdin`; never a command argument (that would land
in shell history and the process list) and never printed. There is no API for it: anyone who can
run the script already controls the server and its database file.

## 32. Authorization and shop isolation

**Q32.1 How does the server decide which shop a request may touch?**
`get_shop_id` (the `ShopId` dependency every business route already used) now returns the
signed-in user's `shop_id`. Every query was already filtered by that value, so moving its source
from a header to the session moved every endpoint to authorization at once. An `X-Shop-Id`
header is still accepted for compatibility but must equal the session's shop, otherwise 403
`SHOP_ACCESS_DENIED`.

**Q32.1a What does a request without a valid session get?**
401 `NOT_AUTHENTICATED` ("Please sign in."): no cookie, a forged or unknown token, an expired or revoked
session, or a deactivated user all look the same. The frontend reacts to any 401 by returning to the
sign-in screen.

**Q32.2 What if someone adds a route and forgets the dependency?**
Two layers. Every business router is included with a router-level `Depends(get_current_user)`.
And `tests/test_authorization.py` enumerates all 62 routes from the OpenAPI schema: the 58
protected ones must answer 401 without a session, with a forged cookie, and after expiry or
logout; a count assertion fails if a route is added without being considered. (We enumerate the
OpenAPI schema because FastAPI 0.165 nests included routers, so `app.routes` hides them.)

**Q32.3 Can shop 2 read or change shop 1's records by guessing ids?**
No. The test creates one of every record in shop 1 (customer, alias, sale, product, product
alias, stock movement, purchase, expense, conversation, and pending sale / purchase / expense
previews), then calls all 29 routes that take an id with shop 2's session: every one returns 404,
and a snapshot of every business table is unchanged. Lists and reports for shop 2 contain none of
shop 1's names, numbers or amounts.

**Q32.4 What does the database itself enforce?**
Since migration 0012, `BEFORE INSERT` triggers refuse a `transactions` row whose customer, or whose
reversed row, belongs to another shop, and a `customer_aliases` row whose customer is in another
shop. Every Round 3 table already had such triggers. `pending_actions` has none by decision
(Option C); the app protects it. The triggers were additive: no rebuild, existing rows untouched,
and the migration test compares every row and every schema object before and after.

**Q32.5 What about CSRF, given a cookie is sent automatically?**
SameSite=Lax keeps the cookie off cross-site POSTs in modern browsers. As a second layer,
`core/origin.py` refuses any POST / PUT / PATCH / DELETE whose `Origin` is neither a configured
`CORS_ORIGINS` value nor the request's own host (403 `ORIGIN_NOT_ALLOWED`), including login.
Requests with no `Origin` (curl, scripts) pass, because they cannot carry a victim's cookie from
a web page; but if the browser's own `Sec-Fetch-Site` header says `cross-site` or `same-site`, a write
without `Origin` is refused too (Q35.3). To make "own host" work for a phone on the LAN, the Vite proxy no longer rewrites the
`Host` header (`changeOrigin: false`).

**Q32.6 Is the frontend's sign-in screen the security?**
No. It only follows the server: the app asks `GET /auth/me`, shows only sign-in until that
succeeds, and returns to sign-in on any 401. Every endpoint checks the session on the server,
which is what the backend tests prove.

## 33. Audit and idempotency of Round 2 writes

**Q33.1 What is audited now that was not before?**
Customer created / updated (changed fields only) / alias added / alias removed, and ledger sale /
repayment / reversal, plus login, failed login, logout and user management. Each row records
`actor_user_id`, the signed-in user, which every Round 3 event now has too.

**Q33.2 How does the actor reach the audit row without changing every service signature?**
`get_current_user` stores the user id in `db.info`, the SQLAlchemy session's own dictionary.
The request's session is shared by every dependency and the endpoint, and `audit.record` reads
it when no actor is passed. We avoided a ContextVar because FastAPI runs sync dependencies in a
thread pool, where a ContextVar set in the dependency is not visible to the endpoint.

**Q33.3 Can a sale be saved without its audit row, or an audit row without its sale?**
No. The ledger flushes the new row, writes the audit event, and commits once. If the audit insert
fails, the whole transaction rolls back (`test_if_the_audit_write_fails_the_sale_is_not_saved`
breaks the audit writer on purpose: no transaction and no event remain). `audit_events` rejects
UPDATE and DELETE (Module 1 triggers).

**Q33.4 Do retries create duplicate audit events?**
No. A replay with the same idempotency key returns the original row before anything is written,
so it adds no event; a reused key with a different body is 409 and adds none; a refused repayment
adds none. Ten threads submitting the same sale at once give one 201, nine 200 replays, one
transaction and one audit event (`test_concurrent_duplicate_submissions_save_and_audit_once`).
SQLite's `BEGIN IMMEDIATE` serializes the writes.

**Q33.5 And chat confirmations?**
They call the same ledger and customer functions with `commit=False`, inside the turn's
transaction, so the audit event commits with the confirmation or not at all. Cancelling a preview
saves nothing and audits nothing (`test_chat_confirmations_are_audited_and_cancelling_is_not`).

**Q33.6 Aliases are deleted, not reversed. Isn't that against append-only?**
Alias deletion is unchanged Round 2 behaviour; aliases are lookup data, not money. Since Module 4
the deletion is audited with the deleted alias in `before`, so the record of what existed remains.
Money rows (`transactions`) remain append-only.

## 34. Module 4: trade-offs, failures and evidence

**Q34.1 Did you change Round 2 contracts?**
Only what the approved "login always required" decision implies: without a session, 401; another
shop's `X-Shop-Id`, 403 (previously served, or 404 when the shop did not exist); `GET /api/shops`
lists only your shop and `POST /api/shops` is gone. Once signed in, every Round 2 request and
response body, the daily summary, confirmation, cancellation and idempotency are unchanged; the
whole Round 2 suite passes through signed-in fixtures.

**Q34.2 What happens to an existing database?**
0011 adds `users` and `sessions`, 0012 adds three triggers; no row changes. Nobody can sign in
until an owner is created with the script, which is why the Docker image now includes it.
Back up the database first; 0011's downgrade refuses while users exist.

**Q34.2a What went wrong while building it?**
Problems M4-1 to M4-8 in the progress log. The real ones: M4-1, the Docker image did not include
`scripts/`, so no owner could be created there (the Dockerfile now copies `manage_users.py`; Docker itself
is still PENDING); M4-2, the Vite proxy rewrote `Host`, which would have made the Origin check refuse a
phone on the LAN (`changeOrigin: false`); M4-3, FastAPI 0.165 hides included routes from `app.routes`, so
the route sweep reads the OpenAPI schema with a count check. M4-4 to M4-8 were old tests and test
helpers that assumed the open API; their assertions were kept.

**Q34.3 What is not production-grade?**
Plain HTTP locally (turn on `AUTH_COOKIE_SECURE` behind HTTPS), the in-memory lockout, no MFA,
one owner role, no in-app password change, and failed logins for unknown usernames are visible to
no shop. The app is a prototype; we do not call it production-secure.

**Q34.4 Test evidence?**

| Suite | Result (2026-12-10) |
|---|---|
| `test_auth.py` / `test_authorization.py` / `test_round2_audit.py` | 26 / 17 / 9 passed |
| `test_migration_0011.py` / `test_migration_0012.py` | 2 / 3 passed |
| Backend full | **2,500 passed in 225.34s** (0 failed, 0 skipped) |
| Frontend `npm test` | **212 passed, 22 files** (`SignIn.test.tsx` 7) |
| oxlint / tsc / build | no warnings / no errors / successful |

Still **PENDING**: every browser check (Modules 1–4, including sign-in and the LAN phone),
Docker deployment of 0006–0012 with a backup and the owner script, native Hindi and Telugu review
(including the sign-in strings), and Sarvam's written zero-data-retention confirmation. The Module
3 frontend anomaly remains unresolved (likely a 5 s per-test timeout under extreme load; not
proven).

**Rapid fire.** *Where is the token?* Only in the HttpOnly cookie; the database has its hash.
*Logout on another device?* Revoke by resetting the password or deactivating. *Session length?*
12 hours, absolute. *Who sees failed logins?* The shop of a known username; unknown ones, no shop.
*Module 5?* Not planned; the consolidated manual testing cycle is next.

## 35. Module 4: the verification pass and its corrections

**Q35.1 You found a lockout bypass in your own code. What was it, and how did you fix it? (M4-9)**
`login` asked "is this username locked?", then spent about 0.37 s verifying the password, and only
then recorded the failure. Twenty simultaneous wrong passwords all passed the first check before any
of them was recorded (a probe showed 20 `LOGIN_FAILED`, no 429). The fix moves the decision into one
atomic step: `LoginThrottle.begin` takes a lock, drops attempts older than 15 minutes, refuses if 5
remain, and otherwise records this attempt, all before the password is checked. A success removes
the record. Tested with 20 threads released by a barrier: exactly 5 evaluated, 15 locked.

**Q35.2 Doesn't that lock out a real owner who signs in on many devices at once?**
With the first correction it did: every attempt was counted before its check, so more than five
simultaneous correct sign-ins were refused. That broke the approved "five FAILED attempts" policy and
was replaced in the second correction pass (Q36.1). Now simultaneous correct sign-ins all succeed.

**Q35.3 Why allow writes with no `Origin` at all?**
Browsers send `Origin` on cross-site writes, so a request without it is a non-browser client (curl, a
script) that cannot carry a victim's cookie. It still needs a valid session. To cover a browser that
leaves `Origin` out, a write without it whose browser-set `Sec-Fetch-Site` is `cross-site` or
`same-site` is refused; `same-origin` and `none` pass. Page scripts cannot set `Sec-Fetch-*` headers.

**Q35.4 How do you make sure production does not run with an insecure cookie? (M4-11)**
`Settings` refuses to build when `APP_ENV=production` and `AUTH_COOKIE_SECURE` is false, or any
`CORS_ORIGINS` entry is `http://`, so the backend fails at startup instead of running
(`test_production_refuses_to_start_with_an_insecure_cookie`). Local development stays on plain HTTP
with the defaults; an `https://` origin with an insecure cookie logs a warning there. Production also
needs HTTPS in front of the app, which the prototype does not provide. The two configurations are
listed side by side in `docs/architecture.md`, "Production security requirements", and in
`.env.example`.

**Q35.5 Could the owner script create the same shop twice? (M4-12)**
Before the corrections, yes: a probe made shops 2 and 3, both "Lakshmi". Now `create-shop` refuses a
name equal to an existing shop's, ignoring case and spacing (`SHOP_NAME_TAKEN`), unless
`--allow-duplicate-name` is given. Every check runs before anything is written, and the shop, its
owner and both audit events are one transaction. A test breaks the owner insert on purpose and
finds no shop, no owner and no event.

**Q35.6 Is `--password-stdin` safe?**
It is for piping (`some-secret-tool | python scripts/manage_users.py ... --password-stdin`). Typed at a
terminal it is not hidden, so the script warns when standard input is a terminal. The default
interactive path is the hidden `getpass` prompt, asked twice. A password is never a command-line
argument.

**Q35.7 Can memory grow without bound from failed logins? (M4-10)**
No longer. Usernames that cannot exist (wrong format or more than 64 characters) are refused with no
lockout entry and no audit row. Each tracked username keeps at most 5 timestamps; expired ones are
swept at most once a minute; at most 10,000 usernames are tracked. A lockout writes one audit event,
not one per refused attempt.

**Q35.8 Test evidence for the corrections?**
`tests/test_auth.py`: 44 passed (26 before). With `tests/test_authorization.py`: 67 passed (the
expiry and revocation sweeps each cover all 58 protected routes; missing `Origin` and
`Sec-Fetch-Site` are tested explicitly). Backend full: **2,524 passed in 223.63s (0 failed, 0 skipped)**. Frontend: **212 passed, 22 files; oxlint no warnings; tsc clean; build successful**.
Still **PENDING**: every manual check and the Sarvam retention confirmation. The Module 3 frontend
anomaly is still **UNRESOLVED**. The PDF pages 13–14 have not been visually inspected.

## 36. Module 4: the second correction pass

**Q36.1 How do you keep "five failed attempts" exact under concurrency without counting successes?**
The outcome of a check is known only after the 0.37 s hash, and any check in progress might fail.
So, per username, `begin` admits a check only while failures + checks in progress < 5. Further
attempts *wait* (they are not refused) until a check finishes; then they re-check. A username is
refused only when 5 failures are actually recorded. `finish` adds a failure or, on success, clears the
failures, and it runs in a `finally`, so an unexpected error counts as a failure. Failures can never
pass 5, and successes never count. Tests: 20 simultaneous wrong passwords give exactly 5 failures and 15
refusals; 10 simultaneous correct logins give 10 sessions.

**Q36.2 Isn't the waiting itself a risk?**
A waiting attempt holds a worker thread, for at most about 5 × 0.37 s per username before the
username is either locked (later attempts get an instant 429 with no hash) or freed. We deliberately
did not add a separate admission limit (refusing attempts because too many are waiting), because that
would refuse legitimate sign-ins. It is the documented next step if thread exhaustion becomes a
concern, and it needs the team's decision. No attempt waits while holding a database transaction:
the login reads the user, ends the transaction, then hashes.

**Q36.3 Did the tests ever fail?**
Yes, once in 15 repeated runs. We reran until it failed again (run 30 of 40) and kept the output. My
mixed-burst test asserted at least one success. When the first five admitted checks are all wrong, the
username is correctly locked and every correct password is refused. The assertion was wrong, not the
code. It now checks invariants that hold for every order: no success means exactly 5 failures, and
failures ≤ 5 × (successes + 1). After that, 40 repeated runs had no failures.

**Q36.4 How do you guarantee two `create-shop` commands cannot both create the same shop?**
Migration 0013 adds `shop_name_keys` with the normalized name (spacing collapsed, case folded) as the
primary key. The claim is inserted in the same transaction as the shop and its owner, so the second
command's insert fails inside the database, and the whole transaction rolls back with
`SHOP_NAME_TAKEN`. The lookup before the insert only gives a clearer message. A test disables the
lookup to simulate the race and still gets `SHOP_NAME_TAKEN` with nothing saved. Four threads released
at once with four spellings of one name produce one shop. `--allow-duplicate-name` still works: it
never takes over an existing claim, and it claims a free name.

**Q36.5 Why a new table instead of a UNIQUE index on `shops.name`?**
A plain index would compare raw names ("Lakshmi Stores" and "lakshmi  stores" would differ), it
cannot allow the explicit override, and it would alter the Round 2 `shops` table. Existing databases
may already hold duplicates, which a UNIQUE index would refuse to build. The claims table is additive,
is backfilled oldest-first, and keeps existing duplicates untouched.

**Q36.6 Exactly how are writes without `Origin` handled?**

| Request | Result |
|---|---|
| no `Origin`, no `Sec-Fetch-Site` | allowed (API client; needs a session) |
| no `Origin`, `Sec-Fetch-Site: cross-site` | 403 |
| no `Origin`, `Sec-Fetch-Site: same-site` | 403 |
| same origin | allowed |
| untrusted `Origin` | 403 |

Browsers always set `Sec-Fetch-Site`, and pages cannot forge it, so browser CSRF stays blocked while
curl and scripts keep working.

**Q36.7 Evidence?** `tests/test_auth.py` + `tests/test_authorization.py`: 71 passed after the
redesign; `test_migration_0013.py` passed. Backend full: **2,533 passed in 245.27s (0 failed, 0 skipped)**. Frontend: **212 passed, 22 files; oxlint no warnings; tsc clean; build successful**.
Still **PENDING**: every manual check (including the Docker deployment of 0006–0013) and the Sarvam
retention confirmation. Still **UNRESOLVED**: the Module 3 frontend anomaly. The PDF pages from 13 on
have not been visually inspected.

## 37. Sarvam Zero Data Retention and the final Module 4 verification

`Sarvam written ZDR confirmation: RECEIVED — effective 9 December 2026.` The answers below
separate Sarvam's statements (vendor claims) from what the code was checked to do.

**Q37.1 What does ZDR mean in this project?** It is Sarvam's written statement that, for requests
through the listed services on or after 9 December 2026, prompts, responses, audio and transcripts
are not stored after processing and are not used for model training. It is a vendor commitment
about Sarvam's side only. It does not mean DukaanSaathi keeps no data, and nobody on the team has
audited Sarvam's systems.

**Q37.2 Which AI services are covered, and which does the app use?** The email lists Sarvam 105B
chat completions, Saaras v4 speech-to-text and Bulbul v4 Flash text-to-speech. The code calls
exactly three endpoints: `/v1/chat/completions` with `sarvam-105b`, `/speech-to-text` with
`saaras:v4`, and `/text-to-speech` with `bulbul:v4-flash`, all at `api.sarvam.ai` from the backend.
No other Sarvam API is used. The models are settings, so changing `SARVAM_*_MODEL` to another model
would leave the listed scope; the defaults and the current `.env` match it. *(Since 10 December 2026
startup refuses any other model: Q38.6.)*

**Q37.3 Are speech-to-text and text-to-speech included?** Yes, by the email: Saaras v4 and Bulbul v4
Flash are listed by name, and those are the models the app uses. Our STT calls are synchronous REST
calls of at most 30 seconds of audio, not batch jobs.

**Q37.4 Are prompts, transcripts or audio used to train models?** Sarvam states they are not, for
covered requests on or after 9 December 2026. We rely on that statement; we cannot verify it.

**Q37.5 What does Sarvam still keep?** Usage metadata (request counts, durations, token / character
counts, status codes, cost) for billing and dashboards, and operational logs and traces for up to 15
days, designed to contain metadata only. "Designed to" is Sarvam's wording, not a guarantee we tested.

**Q37.6 What is the serving cache?** Sarvam 105B may keep processed input temporarily, usually for
hours and at most about two weeks. Our LLM calls send chat text the rules could not fully read, which
can contain customer names and amounts, so that text may sit in the cache for that time.

**Q37.7 What about batch or asynchronous jobs?** The email says their content is deleted within 24
hours after completion. DukaanSaathi makes no batch or asynchronous calls, so it does not apply today;
long-audio batch transcription would bring it into play.

**Q37.8 What about requests before 9 December 2026?** They follow the previous settings. Our live spot
checks and evaluations of 29–30 November 2026 used synthetic data only, and we have no record of the
workspace data policy that applied to them, so we make no retention claim for them.

**Q37.9 Vendor-side retention versus application-side storage?** ZDR covers what Sarvam keeps. Our
own SQLite database keeps shops, users, sessions, customers, the ledger, purchases, expenses, stock,
append-only audit events and the chat text (including a transcript the shopkeeper chose to send);
nothing is deleted automatically. Backups copy all of it. Audio is never stored; logs contain no
message text, audio, transcripts or keys. So "Sarvam does not retain it" and "DukaanSaathi does not
retain it" are different statements, and only the first is claimed, for the listed services.

**Q37.10 How was the login lockout verified for username spellings?** The throttle key is the same
normalized username the database uses (strip, lower-case). Tests: five failures with five different
spellings lock every spelling; lookalike names (full-width, zero-width space, Cyrillic, inner space)
are refused before the throttle and never unlock or reach the account.

**Q37.11 What resource risk remains in sign-in?** `login` runs in anyio's shared pool of 40 worker
threads. Up to 40 scrypt checks (about 128 MiB each; 20 at once measured 2.5 GB) can run at once,
and attempts waiting on one username hold threads other routes need. *(Fixed the same day: Q38.1.)* No admission limit was added:
that is a policy decision for the owner. The lockout is per process and cleared on restart.

**Q37.12 How was concurrent shop creation verified at the database level?** Besides threads and two
real processes, a test opens two separate engines, disables the lookup, and inserts two spellings of
one name at once: the `shop_name_keys` primary key refuses the second, leaving one shop, one
`shop.created` event and no orphan.

**Q37.13 Evidence?** Focused tests 95 passed; backend **2,540 passed in 234.50s (0 failed, 0 skipped)**; frontend **212 passed, 22 files; oxlint no warnings; tsc clean; build successful**.
PENDING: browser, LAN / phone, Docker (0006–0013 after a backup), owner creation in Docker, native
Hindi / Telugu review, remaining voice acceptance. UNRESOLVED: the Module 3 frontend anomaly.

## 38. Login admission and the Sarvam model allowlist

**Q38.1 Why limit concurrent logins at all?** One scrypt check costs 128 MiB and about 0.37 s. The
old synchronous `login` ran in AnyIO's 40 shared worker threads, so 40 logins could use about 5 GB
and starve business routes of threads. Now at most 4 checks run at once (about 512 MiB of hashing);
measured by hand: 40 simultaneous real-cost logins peaked at 598 MiB and all succeeded in 6.64 s.

**Q38.2 What is the bounded queue, exactly?** `LoginGate` counts admitted logins under a lock: at
most 4 running plus 64 waiting = 68. The check and the increment happen together, so there is no
window for a 69th. Waiting logins are asyncio futures, not threads, and are served in arrival
order. A CapacityLimiter alone would limit running work but let waiting requests pile up without
bound; the explicit count is what bounds the queue.

**Q38.3 What does an overflowing login see?** 503 `LOGIN_BUSY` with `Retry-After: 2`, decided before
anything else: no database session, no password check, no lockout change, no audit event, no
cookie. The sign-in screen says "Too many sign-ins at once. Please try again in a moment." Correct
logins are never refused while there is room.

**Q38.4 How do you know places are never leaked?** Every admitted login releases in `finally`.
Tests cover success, 401, 429, an unexpected error, cancellation and timeout while waiting,
cancellation while running (the place is kept until the thread finishes, so a fifth hash never
starts), a hand-off to a waiter cancelled at that moment (both orders), and 8 event loops × 25
logins at once. After each, the gate is idle.

**Q38.5 Why no global login rate limit?** With the gate, CPU and memory stay bounded at any request
rate. A per-client limit needs the real client address, but every request arrives through the Vite
proxy (or the Docker frontend) without trusted forwarding headers. A single global limit would let
one attacker lock every owner out. Limitation: password spraying (a few guesses against many
usernames) is limited only by the per-username lockout, the gate and the scrypt cost. A per-client
limit behind a reverse proxy is the production answer.

**Q38.6 What does the model allowlist enforce?** With `LLM_PROVIDER=sarvam` the model must be exactly
`sarvam-105b`; with `STT_PROVIDER=sarvam`, `saaras:v4`; with `TTS_PROVIDER=sarvam`, `bulbul:v4-flash`.
Anything else (another model, other case, extra spaces) stops startup with a message naming the
variable. A mock provider sends nothing, so it is not checked. It never falls back to mock silently.

**Q38.7 What is vendor-confirmed and what is our interpretation?** Vendor-confirmed (the email): ZDR
for Sarvam 105B chat completions, Saaras v4 and Bulbul v4 Flash through the covered Model APIs and
Token Factory, from 9 December 2026, with the stated qualifications. Our interpretation: that the
direct `api.sarvam.ai` endpoints we call are those "Model APIs". It has not been separately
confirmed with Sarvam, and nothing has been audited.

**Q38.8 Did the allowlist find anything else?** Yes: a refused settings object printed its input
(`input_value=…`), which could include the API key. `hide_input_in_errors=True` now hides it, and a
test checks the key never appears.

**Q38.9 Evidence?** Gate tests 12 passed (20 repeats); config tests 33 passed; backend **2,578 passed in 250.46s (0 failed, 0 skipped)**;
frontend **213 passed, 22 files; oxlint no warnings; tsc clean; build successful**. PENDING: every manual check, including the busy message in a browser and
native review of its Hindi and Telugu text. UNRESOLVED: the Module 3 frontend anomaly.

## 39. QA defect D-01: the payment method is never assumed (Day 2, 11 December 2026)

**Q39.1 What was the defect?** The manual QA run found that the Payment form opened with Cash
already selected, and that `POST /api/ledger/repayments` (and its preview) saved `"cash"` when the
request had no `method`. Both assumed a method the shopkeeper never stated, against the rule
"never assume cash or UPI".

**Q39.2 Root cause?** A Round 2 (2U) compatibility choice: `RepaymentInput.method` had the default
`"cash"`, so clients written before UPI existed kept working. The service functions
`plan_repayment` and `record_repayment` had the same default, and the form started with
`useState('cash')`. The chat was already correct: it asks "cash or UPI?" and never holds a
preview without a method.

**Q39.3 What changed?** `method` is required in `RepaymentInput` (missing or any other value →
422, nothing saved). The two service functions have no default. The form starts with nothing
selected, and Review shows "Choose cash or UPI." and sends no request until one is picked. A stored
chat preview whose payload has no method is confirmed with the method that preview showed the
shopkeeper, and refused (`INVALID_PAYMENT_METHOD`, nothing saved) if it showed none.

**Q39.4 Were existing records changed?** No. No migration, no data change. Migration 0005 had
already given every pre-UPI repayment `"cash"`; those rows and their idempotent replays (now sent
with `"method": "cash"`) are unchanged.

**Q39.5 What is the compatibility cost?** An API client that omits `method` now gets 422 instead
of a cash repayment. That is the intended change. The bundled frontend and the chat always send
it.

**Q39.6 Why is the error a 422 with FastAPI's `detail` list, not a `DomainError` code?** Because a
missing field fails schema validation before the service runs, the same as other required
fields. The format difference was QA defect D-08, fixed on 12 December 2026:
the reply is now `VALIDATION_ERROR` in the common shape (section 45).

**Q39.7 Evidence?** 11 backend regression tests (1 old test replaced) and 3 new frontend tests;
backend **2,588 passed in 274.03s (0 failed, 0 skipped)**; frontend **216 passed, 22 files; oxlint
no warnings; tsc clean; build successful**. Manual browser check (11 December 2026): **passed**, all five checks
(nothing pre-selected, Review blocked, missing / invalid method refused by the live API, cash and UPI saved
as chosen). PENDING: native review of the Hindi and Telugu message. Details: the progress log, "Day 2, Phase 1: QA defect D-01".

## 40. The Day 2 plan (agreed 11 December 2026, not yet built)

**Q40.1 What is planned for Day 2?** Four phases in this order: Guided Voice (fix D-03 and D-09,
ambiguous phrases, correction and cancellation), SmartStock (read-only low-stock and reorder
recommendations), Business Brain (weekly summary and best sellers), and Shop-specific Memory (product
aliases learned on an explicit yes). Nothing of this is built yet; each phase is reported and approved
before the next.

**Q40.2 Why Guided Voice first?** It fixes two defects found by real QA (D-03 records money against
the wrong kind of entry; D-09 misses a Telugu expense phrase), and the other phases are answered
through the same chat.

**Q40.3 How will "Paid 200 for transport" be handled?** Planned: a payment phrase with an expense
category and no customer will be treated as ambiguous and asked about ("an expense, or a customer's
payment?"), never guessed. The approved rule that category words never start an expense on their own
stays unless the user approves a change.

**Q40.4 Will SmartStock forecast demand?** No. It will use current stock, the shop's own low-stock
threshold and recorded sale lines over a fixed window, show the figures behind each recommendation,
and say "not enough sales history" rather than produce a number. It will never create a purchase or
change stock.

**Q40.5 Why can't Business Brain show profit?** Sales do not record the cost of what was sold, and
expenses and purchases are recorded separately from the goods sold, so any profit figure would be
invented. The weekly summary will keep sales, money collected (cash and UPI apart), purchases,
expenses and outstanding balances as separate, labelled figures.

**Q40.6 What stops shop memory from authorising a write?** Memory will only resolve an exact,
verified alias for one shop, like today's customer and product aliases. Every sale, payment, purchase
or expense still needs its own preview and an explicit yes; an ambiguous name is still asked about.

**Q40.7 What is deferred?** Forecasting, profit, charts, exports, free-form learned facts, a product
management screen (D-04) and any automatic purchase.

## 41. Day 2, Phase 1: Guided Voice, D-03 and D-09 (implemented and approved by the user 11 December 2026)

**Q41.1 Why was "Paid 200 for transport" recorded as a customer's payment?** Two parser rules met.
The name rule takes the word after "for" or "to" as a customer ("sale to Ramesh"), and "transport"
was only a category word, which by the Module 3 rule never starts an expense. So the message had a
payment word and a "name", which is how Round 2 recognises a repayment. Hindi and Telugu had the
same problem.

**Q41.2 Why not just add "transport" to the expense words?** Because "paid 200 for transport" is
genuinely ambiguous: the shop may have paid for transport, or a customer may have paid the shop
(for example for a delivery). Turning it into an expense would replace one guess with another. The
chat asks one question instead, and saves nothing until the answer and an explicit yes.

**Q41.3 Then why is "I spent 200 on transport" an expense?** The speaker says the shop paid
("I", "मैंने", or a Telugu first-person verb such as "ఇచ్చాను"). A customer's repayment is never
described that way, so there is nothing to ask.

**Q41.4 How does the chat remember the question without a new framework?** One state key,
`clarify`, holds the category, amount and any stated method for exactly one turn. "expense" starts
the existing expense flow with those details, so only what is missing is asked. "customer" asks who
paid. Anything else, including cancel, drops the question. No new table, endpoint or step.
*(Superseded by the wording correction, Q41.20: the question is now three-way and "customer" is
asked again.)*

**Q41.5 Why doesn't "customer" continue with the amount automatically?** Because the customer is
not known, and the rules forbid guessing one. The shopkeeper says "Ramesh paid 200", and the normal
repayment flow runs: exact identity match, cash or UPI asked (D-01), preview, explicit yes.
*(Since the wording correction, "customer" alone is asked again; "repayment" starts the repayment
flow and asks who paid. See Q41.20–22.)*

**Q41.6 What was wrong with the Telugu electricity bill?** The lexicon knew కరెంటు ("current") but
not the loanword ఎలక్ట్రిసిటీ, so the words became a customer's name and the amount a sale. Tracing it
found two more misses: "ట్రాన్స్‌పోర్ట్" never matched (normalisation splits it at the zero-width
non-joiner), and a case suffix ("ఎలక్ట్రిసిటీకి") hid the word.

**Q41.7 How do you avoid false matches?** Category matching joins only neighbouring word pairs and
strips only the known Telugu case suffixes, and the result is compared with a fixed list. Names
keep the Round 2 rules, and a name is dropped only in a message about money whose name words are
category words. A lone "Other" stays a possible name. The 914-phrase Round 2 baseline is unchanged,
and tests check that "బిల్ 500", "Ramesh 500" and "రమేష్ 500 అప్పు" are untouched.

**Q41.8 Can a shopkeeper fix a mistake in an expense preview?** Yes, since Day 2: "300", "UPI" or
"it was electricity" makes a new preview. The old one is superseded and can never be saved (its
confirm returns 409), and the new one needs its own yes. Two amounts are not guessed.

**Q41.9 Did any approved rule change?** Two, stated openly and awaiting review: category words now
start an expense when the shop paid or spent, and expense previews accept corrections (Module 3 only
re-asked). One Module 3 test was updated to the new behaviour, not removed.

**Q41.10 Evidence?** 81 new tests (37 of the first 45 failed before the fix); backend **2669 passed
in 261.00s (0 failed, 0 skipped)**; frontend **216 passed**, lint, typecheck and build clean; a live
English check in the browser. The Hindi and Telugu wording is not reviewed by native speakers, and
voice recognition of these phrases was not tested.

**Q41.11 What regression was found before approval?** The first version dropped any customer name
containing a category word from a money message, so a registered "Auto Ramesh" or a customer "Auto"
could not be named. It was found while writing the implementation report, not by a user, and the
914-phrase baseline had no such phrase.

**Q41.12 How was it fixed without losing D-03 or D-09?** The name is now dropped only in an expense
(D-09: "ఎలక్ట్రిసిటీ బిల్ 500") or in the D-03 pattern when the name is made only of category words.
In the D-03 pattern the chat first checks the name against registered customers by exact match; a
match runs the normal repayment flow, otherwise it asks. Everywhere else the Round 2 name stays.

**Q41.13 What if two customers are called "Auto"?** The normal Round 2 identification runs: it asks
which one (surname or mobile) and never picks. A test checks there is no preview and no row.

**Q41.14 Why is "paid 200 for rent" an expense without "I", but "paid 200 for transport" asked?**
"rent" is an expense word (Module 3): a customer does not pay the shop "for rent". "transport" is
only a category word; the shop may have paid for transport, or a customer may have paid for a
delivery. Only first-person wording ("I paid") settles it.

**Q41.15 Any known reading still wrong?** "spent 200 on transport" without "I" is read as a sale to
"Spent". It is reported with a proposed change, not changed, and nothing is saved without a yes.

**Q41.16 Evidence for the correction?** 22 regression tests written first (17 failed before the fix) plus a two-category correction test; the Guided Voice test file 104 passed; backend **2692 passed in 255.10s (0 failed, 0 skipped)**; frontend 216 passed; lint, typecheck and build clean.

**Q41.17 How is "spent 200 on transport" handled now?** "spent" and "spend" are never part of a
customer's name. Without "I" or "we" the speaker is unknown, so the chat asks "expense or customer?"
and saves nothing until the answer, cash or UPI, a preview and an explicit yes. "I spent 200 on
transport" is an expense straight away; "Ramesh spent 500" keeps its Round 2 sale reading.

**Q41.18 A shop has a customer named "Transport". What does "Paid 200 for transport" do?** It asks.
An exact name match is used only when the name opens the message as the one who paid ("Transport
paid 200"); after "for", "to" or a Hindi / Telugu postposition the words describe what was paid for,
so the name alone never decides. "Transport paid 200" runs the normal repayment flow (cash or UPI
asked, preview, yes).

**Q41.19 Evidence?** 24 tests written first (15 failed before the fix); the Guided Voice test file
128 passed; backend **2716 passed in 288.02s (0:04:48), 0 failed, 0 skipped**; frontend 216 passed; lint, typecheck and build clean.

**Q41.20 What does the clarification question say now?** "Was this ₹200 for transport a sale (a
customer bought from you), a repayment (a customer paid off udhaar), or an expense (you spent it for
the shop)? Say "sale", "repayment" or "expense". Nothing has been saved." The earlier "a payment a
customer made to you" did not separate a sale from a repayment.

**Q41.21 What happens after each answer?** "expense" continues the expense flow with the amount and
category. "sale" and "repayment" start the Round 2 flow from the same message with that intent and no
customer, so the customer is always asked, then the usual amounts, cash or UPI and preview. Nothing is
saved before an explicit yes, and a second yes saves nothing more.

**Q41.22 And if the answer is "customer" or "hmm"?** It is asked again with the details kept,
because "customer" could be a sale or a repayment. After three questions in a row the chat says
"Let's start over" and keeps nothing. A new request, a question, an amount or cancel is handled as
usual.

**Q41.23 Evidence?** 16 tests failed before the change; the Guided Voice test file 146 passed;
backend **2734 passed in 264.36s (0:04:24), 0 failed, 0 skipped**; frontend 216 passed; lint, typecheck and build clean. Hindi and Telugu wording
is checked by tests for its answer words only, not reviewed by native speakers.

## 42. Day 2, Phase 2: SmartStock (implemented 11 December 2026, backend approved 12 December 2026)

**Q42.1 How is current stock calculated?** As everywhere in the app: the sum of the product's
append-only stock movements (`inventory/stock.py`). SmartStock calls the same function, so its stock
figure equals the one on `/api/products`. Nothing stores stock.

**Q42.2 How are confirmed sales identified?** A ledger sale with product lines writes one negative
`sale` stock movement per tracked line, only when the sale is confirmed. SmartStock adds up those
movements.

**Q42.3 How are pending and cancelled or reversed sales excluded?** Previews (the ledger preview
endpoint, chat `pending_actions`) never write a movement, so they cannot be counted. Reversing a sale
writes a `reversal` movement whose `reverses_id` points at the sale movement; SmartStock skips every
sale movement that has one. Purchases, opening stock and adjustments are different movement kinds.
Tests cover each case.

**Q42.4 How is average daily sales calculated?** Units sold in the last 30 business days (today
included), divided by the days observed, rounded half up to a thousandth of a unit. Days observed
start at the later of the window start and the product's first stock movement, so a product added
last week is not averaged over 30 days.

**Q42.5 How is stockout time estimated?** Days remaining = ⌊stock × days observed ÷ units sold⌋,
rounded down so it is never optimistic; the date is today plus that. For example 10 packets with 3
sold in 10 days (19–28 Nov): ⌊10 × 10 ÷ 3⌋ = ⌊33.33⌋ = 33 days, so 28 Nov + 33 = 31 December 2026. It is labelled an estimate from past sales; no lead time, season or future
demand is assumed, and its accuracy has not been validated.

**Q42.6 What happens when sales history is missing?** With fewer than 7 days of stock records, the
average is `null` and the estimate says `insufficient_history`. With 7 or more days and no sales, the
average is 0 and the estimate says `no_recent_sales`. A product never stocked says
`no_stock_history` and is out of stock. Nothing is made up.

**Q42.7 How is the reorder quantity calculated?** Only when stock is below the low-stock threshold
the shopkeeper set: threshold − stock (rounded up to a whole unit for whole-unit products). At the
threshold: nothing needed. No threshold: no quantity, and the explanation says to set one.

**Q42.8 Why is SmartStock read-only?** Stock and money change only after an explicit confirmation.
SmartStock only advises: it never records a sale or purchase, never writes a movement, and never
reorders. A test compares every business table before and after repeated calls.

**Q42.9 How is shop isolation enforced?** Both routes require a session; the shop comes from the
session, a different `X-Shop-Id` is refused (403), and every query filters by that shop. Another
shop's product is 404. The route-enumeration tests cover both new routes.

**Q42.10 Why explainable formulas rather than AI predictions?** The figures drive buying decisions
with real money, and a kirana's data is small and irregular. A formula over recorded data can be
checked by hand, every entry carries the sentence and numbers behind it, and no model sees the data.

**Q42.11 What assumptions and limitations remain?** Only sales with product lines count (no product
screen yet, D-04); the past rate is assumed to continue; days out of stock still count in the
average; sale dates are recording times; explanations are English. Evidence: 32 SmartStock tests;
full backend **2766 passed in 266.26s (0:04:26), 0 failed, 0 skipped**; frontend 216 passed; lint, typecheck and build clean. No browser or
real-shop check yet. After the reversed-sale verification (four cases: confirmed, reversed, pending,
partly reversed; a mutation check made 3 fail): 36 SmartStock tests; full backend **2770 passed in
262.33s (0 failed, 0 skipped)**.

**Q42.12 How were the SmartStock figures checked beyond the tests?** On 12 December a separate script,
with no app code, recomputed every figure from the ledger's sale lines (SmartStock itself uses stock
movements). An isolated test shop (10 products) and a copy of Test Kirana (2 products) had no mismatch.
In the browser, a preview changed nothing, confirming the sale changed the figures, and reversing it
restored them exactly. It has not been checked on a real shop's own sales.

## 43. Day 2, Phase 3: Business Brain (implemented and approved 11 December 2026)

**Q43.1 What does Business Brain do?** It answers read-only business questions: sales today or this
week, money in and out, best-selling products, how much customers owe, and whether profit can be
known. API: `GET /api/business-brain/summary?period=day|week` and `/best-sellers`. Chat: five
question types in English, Hindi and Telugu.

**Q43.2 Did you build new financial calculations?** No. Sales are the daily report run for each
day, money is the finance report, outstanding is the customer ledger. Tests compare Business Brain
with `/api/reports/daily`, `/finances` and `/outstanding` and require the same numbers.

**Q43.3 What exactly is "this week"?** Monday to today in the shop's business timezone (Asia/Kolkata).
A past week is Monday to Sunday. Dates after today are refused. A sale at 23:59 IST on Sunday belongs
to the previous week; one at 00:01 IST on Monday to this week (tested).

**Q43.4 How are pending and reversed records handled?** Previews and pending chat actions never
create ledger rows, so they cannot count. Sales and money follow the existing reports: a reversal
counts on the day it is recorded. Best sellers leave a reversed sale out entirely. A reversed
repayment collects nothing and the customer owes the full amount again (tested).

**Q43.5 How are best sellers ranked, and what about ties?** By the value of confirmed, un-reversed
sale lines in the period, because 2 kg and 10 packets cannot be added. Equal values share a rank
(1, 1, 1, 4) and the chat says it is a tie. Sales without product lines are counted and reported as
not included.

**Q43.6 Why does Business Brain refuse to give a profit figure?** Profit needs the cost of the goods
sold. The app records what was bought (purchases), not what the sold goods cost: there is no
approved costing method, opening stock has no cost, and many sales have no product lines. Using
purchases instead would be wrong (stock bought this week may be sold next month). So the answer is
"profit cannot be calculated", with the reasons: `no_costing_method`, plus `no_sales`,
`sales_without_product_lines` or `stock_without_recorded_cost` with counts.

**Q43.7 How does the chat recognise these questions without breaking entries?** A pure detector
(`nlu/brain.py`) runs first, but only for messages without an amount, and only for explicit word
combinations (profit word; most + sold; owe + all customers with no name left; expense word in a
question; sales word with "this week"). Entries always carry an amount, so "rent expense 8000 cash"
is still an expense and "How much does Ravi owe me?" is still the Round 2 balance question. The
914-phrase Round 2 intent baseline passes unchanged.

**Q43.7a Why does a Business Brain chat answer have no result card?** (changed 2026-12-11) The
frozen frontend's result card draws any type it does not know as the daily summary and threw on a
`business_brain` result, which would break the chat screen. So the chat answers in text and the figures
come from `GET /api/business-brain/summary`; a test checks the chat and the API agree, and another
checks every chat result type against the types the card file handles.

**Q43.8 Does it use AI to answer?** No model produces any figure. The LLM is never asked about these
messages (they have no amount). Voice uses the existing path: Saaras transcribes into the composer,
and Bulbul can speak the stored reply. No new provider.

**Q43.9 What happens with an unsupported question?** "Did I make a profit last month?" gets "I can
answer that for today or this week only." A question outside the list ("What will the weather be
tomorrow?") gets the existing reply and no business answer. Nothing is saved either way.

**Q43.10 How is it secured?** Both routes need a session; the shop comes from the session; another
shop's data never appears (tested with a second shop), a spoofed `X-Shop-Id` is 403 and signed-out
requests are 401. The route-enumeration tests cover both routes. A test compares every business
table before and after the API calls and seven chat questions.

**Q43.11 What are the limitations?** No profit until costing is decided; best sellers depend on
sale lines (no product screen yet, D-04); only today and this week in the chat; "yesterday" sales
keep the Round 2 reading; Hindi and Telugu need native review; no browser, real-shop or voice check
yet. Evidence: 66 Business Brain tests; full backend **2836 passed in 380.43s (0:06:20), 0 failed, 0 skipped**; frontend 216 passed; lint, tsc
and build clean.

**Q43.12 Where does the project stand at the end of Day 2?** D-01, Guided Voice, SmartStock and
the Business Brain backend are implemented with automated evidence (backend 2836 passed, frontend
216 passed, lint / tsc / build clean); Business Brain is approved. Shop-specific Memory has not been
started. No feature has a full browser, real-device, Docker or native-speaker verification yet; the
open items are in `docs/round-3/ROUND_3_FINAL_VERIFICATION_CHECKLIST.md`, and
`docs/round-3/DAY_2_SESSION_HANDOFF.md` is the handoff for the next session.

## 44. Day 2: Shop-specific Memory (implemented and approved by the user 11 December 2026)

**Q44.1 What is Shop-specific Memory?** The shop teaches DukaanSaathi its own names for products
("noodles means Maggi", "noodles matlab Maggi", "నూడుల్స్ అంటే Maggi"), asks what it remembers, and
can make it forget a name. Later stock questions, chat sales and chat purchases find the product by
that name. API: `GET /api/memory`.

**Q44.2 Did you add a table or a migration?** No. Memories are the existing confirmed
`product_aliases` (migration 0006) and verified `customer_aliases` (0003). The new code is a
request in the parser, a proposal in the dialogue, a read-only list and one GET endpoint.

**Q44.3 Can the assistant learn a name by itself?** No. Every alias needs an explicit "yes" in the
chat (or `confirmed: true` on the existing API). Nothing is saved before the yes, "no" saves nothing,
and there is no automatic or phonetic learning. Tests count the alias rows before and after each step.

**Q44.4 Does the LLM decide anything here?** No. The phrasings are recognised by fixed word lists
(`nlu/requests.py`, `nlu/lexicon.py`), only in messages without an amount; the LLM is never asked
about them (`needs_model` skips any message with a request or without an amount).

**Q44.5 What if the shop says "yes" while a sale is waiting for confirmation?** The memory question
is answered first: that yes saves the alias only, then the chat asks again about the sale. A second
yes confirms the sale. Tested: after the first yes there is no ledger row and the same pending action
is still open.

**Q44.6 How do you stop a dangerous alias?** The chat refuses an alias that is another product's name
("Rice means Maggi"), or a word it uses for answers, payments or amounts (yes, no, cash, UPI, udhaar,
numbers), and an alias another product already has. Each is rejected at once with a clear reply: no
proposal, nothing saved (the user's decision). The same rule (`products.alias_conflict`) guards the
alias API: 409 `ALIAS_TAKEN` / `ALIAS_IS_PRODUCT_NAME`, 422 `ALIAS_RESERVED_WORD`. The chat checks again
when the yes arrives. Shared aliases left in an older database are listed, never picked.

**Q44.7 How is it kept per shop?** Every query is filtered by the shop of the signed-in session;
`GET /api/memory` refuses an `X-Shop-Id` naming another shop (403) and needs a session (401). Tests:
another shop sees an empty memory, cannot find shop 1's product by its alias, cannot forget it, and
can teach its own product the same word independently.

**Q44.8 How does forgetting work, and is it audited?** "forget noodles" / "noodles भूल जाओ" /
"నూడుల్స్ మర్చిపో" lists every alias with that name, and only a yes removes them through the
existing audited delete functions. The audit log keeps both `product.alias_added` and
`product.alias_removed` (or `customer.alias_removed`). "forget" alone still means cancel.

**Q44.9 Did customer behaviour change?** No. Customer aliases are learned and used exactly as in
Round 2; they are now also listed in the memory and can be forgotten from the chat with a yes.
"Ravi Teja is also called Ravva" is still a customer alias; "remember noodles as Maggi" becomes a
product alias only when no customer is named and a product is.

**Q44.10 Why is there no Yes button for memory proposals?** The frontend is reserved for Sunday, and
the existing proposal card knows only customer aliases and registrations. So the API shows no card
for a memory proposal and the reply asks the shopkeeper to say or type "yes". The Round 2 response
is unchanged.

**Q44.11 What are its limits?** Fixed phrasings only; no editing (forget and teach again); no
supplier or expense-category aliases; no memory screen yet; Hindi and Telugu wording unreviewed by a
native speaker; no browser or voice check yet (checklist MEM-*).

**Q44.12 Can a product be created or renamed to a word that is already another product's alias?**
No. `POST /api/products` and a name change through `PATCH /api/products/{id}` answer 409
`PRODUCT_NAME_IS_ALIAS` and save nothing (no product, no field, no audit event). An inactive product's
alias reserves the name too, because reactivating it would make one name find two products. A product
may take its own alias as its name. The check runs only when the name changes, so an older database
with such a pair is never altered: its products stay editable and `resolve` lists both, never picks.
Other shops never conflict.

**Q44.13 Why does "What do you remember?" return no result card?**
The frontend is frozen until Sunday, and its result card treats any result type it does not know as
the daily summary, which would fail on a memory list. So the list is sent as reply text (10 of each
kind, then "and N more") and `GET /api/memory` carries the full data.

## 45. Error replies and input limits (12 December 2026)

**Q45.1 What does an error look like?** Always `{"error": {"code", "message", "details"}}`. The UI maps
`code` to a translated message. Invalid input is 422 `VALIDATION_ERROR`, and `details.errors` lists
where (`loc`), what kind (`type`) and why (`msg`).

**Q45.2 Why did a huge id or date cause a 500?** SQLite stores 64-bit integers, and Python raised
`OverflowError` for a larger one. The first and last calendar days cannot be shifted to UTC or to the
next day. Both are now refused before any query runs.

**Q45.3 Why not just catch the overflow?** That would also hide genuine defects. The limits live on the input
types, so bad input is refused at the edge, and an unexpected exception is still a logged 500.

**Q45.4 How could a password come back in an error?** FastAPI's default reply includes the submitted
value. A login without a username returned the whole body to the caller. The new handler copies only `loc`,
`type` and `msg`, and hides unknown field names on sign-in routes.

**Q45.5 Why does id 0 still answer 404 and not 422?** It always did, and it is true: no such record. Only
values the database cannot hold are refused.

**Q45.6 Why the years 2000 to 2100?** Wide enough for any real shop record, and it catches typing mistakes
such as the year 0202. Future purchases, expenses and Business Brain dates keep their own rules.

**Q45.7 What stops a new endpoint from bringing the problem back?** The tests read the API schema: an id
without a maximum, or a date filter that is not listed, fails. 75 of the 88 new tests fail on the old code.

**Q45.8 Did the frontend change?** One function: unexpected server errors show the existing translated
"Something went wrong" message. Results: backend 3087 passed in 502.53s, 0 failed, 0 skipped (2999 + 88 new); frontend 223 passed (23 files) (216 + 7 new), lint / tsc / build exit 0.
