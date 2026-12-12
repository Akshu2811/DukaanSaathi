# SmartStock check and backend error probe (2026-12-12)

No application code was changed. **Update:** on this evidence the user approved the SmartStock backend on 2026-12-12 (SS-04).

## What was checked, and on what data

| Part | Data | How |
|---|---|---|
| A | **Isolated throwaway shop** (temporary SQLite file outside the repository, mock providers, ports 8010 / 5174, a generated test login) | Signed in through the real frontend in the in-app browser; SmartStock JSON fetched through the browser session; a sale made in the chat and reversed in History |
| B | **Copy of the local database**, shop 2 "Test Kirana" (read-only backup copy) | SmartStock service run on the copy; not viewed in a browser |

Part A was needed because Test Kirana has no sale with product lines and only 2 days of stock history,
so averages, stockout dates and reversed sales cannot appear there. Its figures are test data, not a
real shop's. SmartStock has no screen yet (SS-03), so "browser" here means its API through the signed-in
browser, with the sale and the reversal done on the real screens.

Every figure was recomputed by `independent_recompute.py.txt`: no app code, and units sold taken from
the ledger's `sale_lines` joined to un-reversed sale transactions, where SmartStock uses
`stock_movements`. So it also checks that the two records agree.

## A. Isolated shop: 10 products, 0 mismatches

| Product | Case | Stock | Days | Sold | Average / day | Stockout | Reorder |
|---|---|---|---|---|---|---|---|
| Maggi | sales + purchase + one reversed sale | 41 | 21 | 9 | 0.429 | 95 days, 17 Mar 2027 | 4 (threshold 45) |
| Sugar (kg) | fractions, no threshold | 10.5 | 21 | 2 | 0.095 | 110 days, 1 Apr 2027 | none: no threshold |
| Salt | a 30-packet sale before the window | 64 | 30 | 6 | 0.2 | 320 days, 28 Oct 2027 | not needed |
| Soap | sale 5 min before the window (7, not counted) and 5 min into it (3, counted) | 40 | 30 | 3 | 0.1 | 400 days, 16 Jan 2028 | not needed |
| Biscuit | sold out | 0 | 9 | 12 | 1.333 | out of stock | 10 |
| Tea | 4 days of history | 6 | 4 | 2 | none | not enough history | not needed |
| Rice (kg) | exactly at the threshold, no sales | 25 | 16 | 0 | 0 | no recent sales | 0 (at threshold) |
| Candle | reversed sale, and a −4 adjustment that is not a sale | 25 | 16 | 1 | 0.063 | 400 days, 16 Jan 2028 | none: no threshold |
| Soda | its only sale reversed | 24 | 21 | 0 | 0 | no recent sales | not needed |
| Pen | never stocked | 0 | 0 | 0 | none | out of stock | 6 |

Summary counts also matched (10 tracked, 2 low, 2 out, 2 without threshold, 5 estimates, 3 reorders).
The untracked "Bag" and the inactive "Old Stock" were left out, and the other shop's "Maggi" was not
counted.

**A sale and its reversal, done on screen (Maggi):**

| Step | Stock | Sold | Average | Days left | Reorder | Evidence |
|---|---|---|---|---|---|---|
| Before | 41 | 9 | 0.429 | 95 | 4 | `S01` |
| "cash sale of 6 packets Maggi for 90", preview only | 41 | 9 | 0.429 | 95 | 4 | `S02` |
| Confirmed | 35 | 15 | 0.714 | 49 (30 Jan 2027) | 10 | `S03` |
| Reversed from History | 41 | 9 | 0.429 | 95 | 4 | `S04`–`S06` |

After the reversal the whole overview response was byte-identical to the one before the sale.

**Access:** untracked and inactive products 409 `SMARTSTOCK_NOT_ELIGIBLE`; another shop's and an unknown
product 404; `X-Shop-Id` of another shop 403; signed out 401.

## B. Test Kirana (copy): 2 products, 0 mismatches

Toor Dal 10 kg (threshold 2) and Parle-G Biscuit 20 packets (threshold 5): above threshold, no reorder,
"Not enough history for an estimate: 2 day(s)", empty state `no_sales_history`. Carry Bag (untracked) is
left out.

## Limits

- Not seen: SmartStock on a real shop's own sales, in a screen, or with Hindi / Telugu text (its
  explanations are English only).
- The average assumes the past rate continues, and days out of stock still count in it (documented).
- Slow-selling products give far dates (Soap, Candle: 400 days). Correct by the formula;
  the UI may want to show such dates as "over a year".

## Backend error probe (throwaway database)

**Update:** all four findings were fixed on 2026-12-12/13; see `docs/architecture.md`, "Error replies and
input limits". The table shows the state before the fix.

`error_probe.py.txt` calls every route (except logout) with bad ids and empty bodies, plus extreme values.

| # | Finding | Result | Severity |
|---|---|---|---|
| 1 | Ids too large for SQLite (`/api/customers/99999999999999999999`) | Plain-text **500** on 19 routes with an id in the path, on list filters (`before_id`, `customer_id`, `entity_id`) and on ids in request bodies (sale, repayment, stock adjustment, purchase, speech) | Medium: no data is written, but the server crashes the request instead of refusing it |
| 2 | Extreme dates (`0001-01-01`, `9999-12-31`) | **500** on `/api/reports/daily`, `/api/reports/finances` and the Business Brain summary | Medium, same cause: an unchecked range |
| 3 | Error shape (QA D-08, UI-08) | Business errors use `{"error": {code, message, details}}`; invalid input, unknown routes and wrong methods use FastAPI's `{"detail": …}`; crashes return plain text. Three shapes for the frontend to handle | Medium: affects every new screen |
| 4 | A login request with a missing or malformed field | The 422 reply repeats the submitted **password** back to the caller (FastAPI's `input` field) | Low: only the sender sees it, but it could reach browser or proxy logs |

All four come from missing input limits and from having no shared handler for validation errors. Amounts,
quantities and missing ids (404 with a stable code) were handled correctly.
