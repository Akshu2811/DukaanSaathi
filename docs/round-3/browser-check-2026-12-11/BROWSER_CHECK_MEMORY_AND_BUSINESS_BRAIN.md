# Browser check: Shop-specific Memory and the Business Brain chat fix (2026-12-11)

Performed by Claude Code in the Claude desktop app's built-in browser, on the local dev servers
(`.claude/launch.json` "backend" on :8000 and "frontend" on :5173), against the local database
`backend/data/dukaansaathi.db` (migrations current, 0013). Providers as configured in `.env`
(Sarvam STT / TTS / LLM active). The user signed in as `testowner1` (shop 2 "Test Kirana") and typed
the password themselves; it was not seen or recorded. Language selector: Auto-detect; all messages
typed in English. Viewport: the pane's default narrow width (about 400 px). Spoken replies stayed
Off and no "Play reply" button was pressed (no Bulbul call). No voice input was used.

Times: audit events 26–28 are 2026-12-11 13:06–13:09 UTC; the whole pass took about 10 minutes.

**Evidence types.** "Browser" = seen in the app's chat in the browser. "Browser (API)" = an API URL
opened, or a `fetch` run, in the same signed-in browser tab (there is no audit or memory screen in the
frozen frontend). "DB" = a read-only SQLite query (`mode=ro`) before and after the step. Automated
test evidence is separate (checklist MEM-01, BB-01) and is not repeated here.

Screenshots are the files in this folder (named by scenario).

## Database baseline (read-only, before the first chat message)

Shop 2: products Toor Dal (P-0001), Parle-G Biscuit (P-0002), Carry Bag (P-0003); product aliases
none; customer aliases రమేష్, కుమార్ (Ramesh Kumar); transactions 9, purchases 1, expenses 1,
stock movements 2, sale lines 0, audit events 26 (last: #26 `auth.login`, the user's sign-in).
Shop 1 "My Shop": 0 rows in products, customers, product / customer aliases, transactions,
conversations, audit events. It has no owner account.

## A. Shop-specific Memory

| # | Steps (typed in the chat) | Expected | Observed | Result | Evidence |
|---|---|---|---|---|---|
| A1 | New conversation; "What do you remember?" | Read-only list, no card, nothing saved | "I remember 0 product name(s) and 2 customer spelling(s): "రమేష్" → Ramesh Kumar (C-0001), customer; "కుమార్" → Ramesh Kumar (C-0001), customer". No result card | Pass | Browser, `A01-A02-…` |
| A2 | Compare with the database; repeat after A3 | Matches the shop's aliases | Matches the DB exactly; after A3 the list adds "Glucose" → Parle-G Biscuit (P-0002) | Pass | Browser + DB, `A02b-…` |
| A3 | "glucose means Parle-G Biscuit", then "yes" | Proposal asks for a typed yes; nothing saved before it; saved after | "Should I remember "Glucose" as a name for Parle-G Biscuit (P-0002)? Say "yes" … Nothing is saved until you say yes." DB: no alias. After "yes": "Saved. I will remember that "Glucose" means Parle-G Biscuit." DB: alias #1 `Glucose` (product 2), audit #27 `product.alias_added` | Pass | Browser + DB, `A03a`, `A03b` |
| A4 | "arhar means Toor Dal", then "no" | Nothing saved | "OK, I won't remember that. Nothing was saved." DB: still only alias #1, no audit event | Pass | Browser + DB, `A04` |
| A5 | "carry bag means Toor Dal" | Refused: another product's name | ""Carry Bag" is the name of another product (Carry Bag), so I can't use it for this one. Nothing was saved." No proposal; DB unchanged | Pass | Browser + DB, `A05` |
| A6 | "glucose means Toor Dal" | Refused: another product's alias | ""Glucose" is already a name of another product (Parle-G Biscuit), so I can't use it for this one: one name must find one product. Nothing was saved." DB unchanged | Pass | Browser + DB, `A06` |
| A7 | "cash means Toor Dal" | Refused: command word | ""Cash" is a word I use for answers, payments or amounts, so it can't be a product name. Nothing was saved." DB unchanged | Pass | Browser + DB, `A07` |
| A11a | "How many glucose are left?" | Alias finds the product (read-only) | "Parle-G Biscuit: 20 packets in stock." + Stock card | Pass | Browser, `A11a` |
| A11b | "cash sale of 1 packet glucose for 10" | Preview only; needs Confirm | "Check this sale" card: Walk-in customer, ₹10 cash, Item Parle-G Biscuit 1 packet (stock after 19), "Nothing is saved until you confirm." DB: transactions 9, sale lines 0, stock movements 2. Pressed **Cancel**: "Cancelled. Nothing was saved." | Pass | Browser + DB, `A11b`, `A11c` |
| A11c | "I bought 2 packets glucose for 16, paid 16 cash", then answered "16", then "16 cash" | Preview only; needs Confirm | The chat asked for the total, then for the amount paid now (see observation O3), then showed "Check this purchase": Parle-G Biscuit 2 packet, ₹16, paid ₹16 cash. DB: purchases 1, stock movements 2. Pressed **Cancel**: "Cancelled. Nothing was saved." | Pass | Browser + DB, `A11d`–`A11g` |
| A8 | "forget glucose", then "yes" | Asks for yes; nothing removed before it; removed after | "Should I forget "Glucose" (Parle-G Biscuit (P-0002))? Say "yes" … Nothing is removed until you say yes." DB: alias still present. After "yes": "Done. I have forgotten "Glucose"." | Pass | Browser + DB, `A08a`, `A08b` |
| A9 | Opened `/api/audit-events?limit=5` in a second tab of the signed-in browser | Removal audited | #28 `product.alias_removed`, product 2, before `{"alias_id":1,"alias":"Glucose"}`, actor user 1, right after #27 `product.alias_added` | Pass | Browser (API) + DB, `A09` |
| A10 | "How many glucose are left?"; "What do you remember?" | Alias no longer works | "I could not find a product called "Glucose"." (Stock card: "No product with that name."); list back to 0 product names and the 2 customer spellings | Pass | Browser, `A10a`, `A10b` |
| A12 | In the signed-in browser: `fetch('/api/memory')` and `fetch('/api/memory', {headers: {'X-Shop-Id': '1'}})` | Own shop only; other shop refused | 200 with only Test Kirana's 2 customer aliases and no products; 403 `SHOP_ACCESS_DENIED` "This account cannot use that shop." | **Partial** | Browser (API) |

A12 limitation: shop 1 has no aliases and no owner account, so "another shop's aliases are not
visible" could not be shown with real data in the browser without creating records in shop 1
(not allowed). Covered by automated tests (`test_memory.py`: another shop cannot see, use or forget
shop 1's aliases) and by the 403 above. Not browser-verified with data.

Not tested in the browser: a memory question in the middle of an open sale (MEM-02 lists it;
automated tests cover it); Hindi and Telugu phrasings (MEM-03); spoken phrases (MEM-04).

## B. Business Brain (chat vs `GET /api/business-brain/summary?period=week`, same browser)

API (week 07/12–11/12/2026): net sales ₹1,250 (gross ₹1,350, reversed ₹100), 4 sales, cash ₹450,
UPI ₹200, udhaar ₹600, repayments ₹220; expenses ₹500 (electricity, UPI), paid to suppliers ₹1,000
cash; outstanding ₹380, 2 customers (Suresh Rao ₹300, Ramesh Kumar ₹80); profit `available: false`
with reasons `no_costing_method` and `sales_without_product_lines` (3).

| # | Question | Observed reply (plain text, no card) | Matches API | Result | Evidence |
|---|---|---|---|---|---|
| B1/B4 weekly | "How much did I sell this week?" | "Sales this week (07/12/2026 – 11/12/2026): ₹1,250 (4 sales): cash ₹450, UPI ₹200, udhaar ₹600. Payments received ₹220. 1 reversal(s) are already subtracted." | Yes | Pass | `B01` |
| B4 outstanding | "How much do customers owe me?" | "Customers owe you ₹380 in total (2 customers). Highest: Suresh Rao ₹300, Ramesh Kumar ₹80" | Yes | Pass | `B04` |
| B5 profit | "Did I make a profit this week?" | "I can't calculate your profit this week …: the cost of the goods you sold isn't recorded reliably (no method for the cost of goods sold has been set up; 3 sale(s) were recorded without products). Purchases are stock bought, not the cost of goods sold, so I don't use them as profit." No figure | Yes (no invented profit) | Pass | `B05` |
| B extra | "What were my expenses this week?" | "Expenses this week …: ₹500 (1): cash ₹0, UPI ₹500. By category: Electricity ₹500. Paid to suppliers at purchase time ₹1,000: stock bought, not counted as an expense." | Yes | Pass | `B06` |
| B5 period | "Did I make a profit last month?" | "I can answer that for today or this week only. Nothing was saved." | — | Pass | `B07` |
| B2 | Every Business Brain answer above | Reply text only; no broken card, page kept working; console: only the 401 from before sign-in | — | Pass | screenshots above |

Daily question: "How much did I sell today?" is answered by the Round 2 summary card by design
(C1); its figures equal the API's `period=day` sales (₹1,250, cash ₹450, UPI ₹200, udhaar ₹600).

## C. Round 2 regression (browser)

| # | Steps | Observed | Result | Evidence |
|---|---|---|---|---|
| C1 | "How much did I sell today?" | Text + "Today (11/12/2026)" summary card: net ₹1,250 (4 sales), cash ₹450, UPI ₹200, udhaar ₹600, payments ₹220, cash collected ₹460, UPI collected ₹410, outstanding ₹380 | Pass | `C01` |
| C2 | "How much does Suresh Rao owe me?" | "Suresh Rao (C-0003) owes you ₹300." + Balance card | Pass | `C02` |
| C3 | "Show Suresh Rao's history" | Text + Transactions card: Sale ₹500 (cash ₹0, UPI ₹200, udhaar ₹300), balance ₹300 | Pass | `C03` |
| C4 | "Suresh Rao took goods worth 100 on credit" → **Cancel** | "Check this sale": Suresh Rao (C-0003), ₹100 udhaar, balance ₹300 → ₹400, "Nothing is saved until you confirm." Cancel: "Cancelled. Nothing was saved." | Pass | `C04a`, `C04b` |

## Observations (not defects in Memory or Business Brain; no fix attempted)

- O1: the alias is stored and shown capitalised ("glucose" → "Glucose"), like product names.
- O2: the "another product's name" reply repeats the name: ""Carry Bag" is the name of another
  product (Carry Bag)". Cosmetic wording.
- O3 (existing purchase flow, Round 3 Module 2): "I bought 2 packets glucose for 16, paid 16 cash"
  still asked "What was the total cost?" and then "How much did you pay the supplier now?" although
  both were in the message. Safe (it never guesses), but slower than needed. Worth a look.
- O4: the unsupported-period reply ends "Nothing was saved." although nothing could have been saved.
  Cosmetic wording.
- O5 (existing dashboard vs chat card): the dashboard "Today" card shows "UPI sales ₹300" (before the
  ₹100 reversal) while the chat summary card shows "UPI sales ₹200" (after it) under the same label.
  Both are internally consistent (the dashboard lists reversals separately). A possible source of
  confusion for the Sunday UI.

## Data written during this check (shop 2 only)

- Product alias #1 "Glucose" (Parle-G Biscuit) added and then removed; audit events #27
  `product.alias_added` and #28 `product.alias_removed`. Audit #26 is the user's sign-in.
- Chat history: conversations in shop 2 11 → 14 and their turns (3 new conversation rows; one is the
  "New conversation" click, the cause of the other two was not traced); 3 previews created and cancelled
  (`pending_actions` 5 → 7, `pending_purchases` 1 → 2, all new ones status `cancelled`).
- No financial write: transactions 9, purchases 1, expenses 1, stock movements 2, sale lines 0, all
  unchanged. Products and customer aliases unchanged.
- Shop 1: still 0 rows in every table checked. Nothing in `../DukaanSaathi-QA-2026-12-11/` changed
  (no file newer than the session's start).
- No application code, configuration, schema or migration was changed; nothing committed or pushed.
