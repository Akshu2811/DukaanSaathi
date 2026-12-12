# DukaanSaathi API reference (verified)

For the frontend developer. Written 2026-12-13 from the working tree on `main` (HEAD `9054c18` plus
the uncommitted Round 3 work). Read `FRONTEND_HANDOFF.md` first: it explains what to build and in
what order. This file is for looking things up.

**67 endpoints.** How each part was checked:

- **Routes, fields, types and limits** come from the running app's own schema.
- **Examples** are real replies from a throwaway database. No real shop data is used. Lists are cut
  to their first entry, and a conversation's `turns` to its last.
- **Error codes** were recorded per endpoint while the 3,087 backend tests ran. Codes the tests do not
  trigger through an endpoint were added from the code.

The same schema is in the browser at `http://localhost:8000/docs` while the backend runs. If the code
changes after this date, trust `/docs`.

## Rules for every call

**Address.** Call `/api/...` on the page's own origin. Vite forwards it to the backend. Do not call
port 8000 from the page: the session cookie would not be sent.

**Sign-in.** The browser sends the `ds_session` cookie by itself. You never handle a token. The shop
comes from the session, so never send `X-Shop-Id`.

**Money** is a whole number of paise: ₹250.50 is `25050`. Decimals and text are refused. The most one
amount can be is `1000000000` (₹1 crore).

**Quantities** are whole thousandths of the product's unit, in fields ending `_milli`: 2.5 kg is
`2500`, one packet is `1000`. Products with `whole_units_only: true` need multiples of 1000.

**Dates** are `YYYY-MM-DD` in the shop's timezone (Asia/Kolkata), between 2000-01-01 and 2100-12-31.
**Times** are UTC and end in `Z`.

**Saving money or stock** takes two calls:

1. `POST …/preview` checks everything and saves nothing. Show its answer.
2. After an explicit confirm, send the same body to `POST …` with `"confirmed": true` and an
   `idempotency_key` (8 to 64 letters, digits, `_` or `-`). Make a new key for each preview, and reuse
   it when retrying that confirm.

A first save answers 201. A repeat with the same key and body answers 200 with `replayed: true`.

**Long lists.** History, purchases, expenses and audit take `limit` and `before_id`. There is no total
count: a page shorter than `limit` is the last one. Customers, products, stock movements and a
customer's ledger always come back whole.

## Errors

Every error has this shape. Decide by `code`, never by `message` (English only):

```json
{"error": {"code": "CASH_EXCEEDS_TOTAL", "message": "…", "details": {}}}
```

These can come from any endpoint, so they are not repeated below:

| Status | Code | When | What the app should do |
|---|---|---|---|
| 401 | `NOT_AUTHENTICATED` | Not signed in, or the session ended | Show sign-in (`client.ts` already does this) |
| 403 | `SHOP_ACCESS_DENIED` | `X-Shop-Id` names another shop | Never send that header |
| 403 | `ORIGIN_NOT_ALLOWED` | A write came from another website | Use the Vite proxy with `changeOrigin: false` |
| 422 | `VALIDATION_ERROR` | A field is missing, unknown, the wrong type or out of range | `details.errors` is a list of `{loc, type, msg}`; `loc` names the field, for example `["body", "total_paise"]` |
| 400 | `BAD_REQUEST` | The body could not be read | General message |
| 404 | `ROUTE_NOT_FOUND` | Wrong address | Fix the call |
| 405 | `METHOD_NOT_ALLOWED` | Wrong method | Fix the call |
| 500 | `INTERNAL_ERROR` | Server fault | General message and a retry |

`client.ts` adds two of its own: `NETWORK_ERROR` (status 0) and `UNKNOWN`.

## All endpoints

| # | Method | Route | Does | Frontend today |
|---|---|---|---|---|
| 1 | GET | `/api/health` | Reads | Used today |
| 2 | GET | `/api/capabilities` | Reads | Used today |
| 3 | POST | `/api/auth/login` | Creates a session (and an audit event) | Used today |
| 4 | POST | `/api/auth/logout` | Updates the session | Used today |
| 5 | GET | `/api/auth/me` | Reads | Used today |
| 6 | GET | `/api/shops` | Reads | Not used; not needed |
| 7 | GET | `/api/customers` | Reads | Used today |
| 8 | POST | `/api/customers` | Creates | Used today |
| 9 | POST | `/api/customers/transliterate` | Checks only; saves nothing | Used today |
| 10 | POST | `/api/customers/identify` | Checks only; saves nothing | Used today |
| 11 | GET | `/api/customers/{customer_id}` | Reads | Used today |
| 12 | PATCH | `/api/customers/{customer_id}` | Updates | Used today |
| 13 | POST | `/api/customers/{customer_id}/aliases` | Creates | Used today |
| 14 | DELETE | `/api/customers/{customer_id}/aliases/{alias_id}` | Deletes the alias (audited) | Used today |
| 15 | GET | `/api/customers/{customer_id}/ledger` | Reads | Used today |
| 16 | POST | `/api/ledger/sales/preview` | Checks only; saves nothing | Used today (without `lines`) |
| 17 | POST | `/api/ledger/sales` | Creates | Used today (without `lines`) |
| 18 | POST | `/api/ledger/repayments/preview` | Checks only; saves nothing | Used today |
| 19 | POST | `/api/ledger/repayments` | Creates | Used today |
| 20 | POST | `/api/ledger/transactions/{transaction_id}/reversal/preview` | Checks only; saves nothing | Used today |
| 21 | POST | `/api/ledger/transactions/{transaction_id}/reversal` | Creates | Used today |
| 22 | GET | `/api/ledger/transactions` | Reads | Used today |
| 23 | GET | `/api/ledger/transactions/{transaction_id}` | Reads | Not used |
| 24 | GET | `/api/reports/daily` | Reads | Used today (today only) |
| 25 | GET | `/api/reports/outstanding` | Reads | Used today |
| 26 | GET | `/api/reports/finances` | Reads | Used today |
| 27 | POST | `/api/assistant/conversations` | Creates | Used today |
| 28 | GET | `/api/assistant/conversations/{conversation_id}` | Reads | Used today |
| 29 | POST | `/api/assistant/conversations/{conversation_id}/messages` | Adds turns. A typed "yes" also saves what is waiting (sale, payment, purchase, expense, saved name or new customer) | Used today |
| 30 | POST | `/api/assistant/actions/{action_id}/confirm` | Creates | Used today |
| 31 | POST | `/api/assistant/actions/{action_id}/cancel` | Updates the preview; saves no transaction | Used today |
| 32 | POST | `/api/assistant/purchase-actions/{action_id}/confirm` | Creates | Used today |
| 33 | POST | `/api/assistant/purchase-actions/{action_id}/cancel` | Updates the preview; saves no purchase | Used today |
| 34 | POST | `/api/assistant/expense-actions/{action_id}/confirm` | Creates | Used today |
| 35 | POST | `/api/assistant/expense-actions/{action_id}/cancel` | Updates the preview; saves no expense | Used today |
| 36 | POST | `/api/voice/transcriptions` | Checks only; saves nothing | Used today |
| 37 | POST | `/api/voice/speech` | Checks only; saves nothing | Used today |
| 38 | GET | `/api/products` | Reads | Used today (purchase form picker only) |
| 39 | POST | `/api/products` | Creates | **No UI yet** |
| 40 | GET | `/api/products/low-stock` | Reads | **No UI yet** |
| 41 | GET | `/api/products/{product_id}` | Reads | **No UI yet** |
| 42 | PATCH | `/api/products/{product_id}` | Updates | **No UI yet** |
| 43 | POST | `/api/products/{product_id}/aliases` | Creates | **No UI yet** |
| 44 | DELETE | `/api/products/{product_id}/aliases/{alias_id}` | Deletes the alias (audited) | **No UI yet** |
| 45 | GET | `/api/products/{product_id}/movements` | Reads | **No UI yet** |
| 46 | POST | `/api/inventory/adjustments/preview` | Checks only; saves nothing | **No UI yet** |
| 47 | POST | `/api/inventory/adjustments` | Creates | **No UI yet** |
| 48 | POST | `/api/inventory/movements/{movement_id}/reversal/preview` | Checks only; saves nothing | **No UI yet** |
| 49 | POST | `/api/inventory/movements/{movement_id}/reversal` | Creates | **No UI yet** |
| 50 | POST | `/api/purchases/preview` | Checks only; saves nothing | Used today |
| 51 | POST | `/api/purchases` | Creates | Used today |
| 52 | GET | `/api/purchases` | Reads | Used today (latest 20) |
| 53 | GET | `/api/purchases/{purchase_id}` | Reads | **No UI yet** |
| 54 | POST | `/api/purchases/{purchase_id}/reversal/preview` | Checks only; saves nothing | **No UI yet** |
| 55 | POST | `/api/purchases/{purchase_id}/reversal` | Creates | **No UI yet** |
| 56 | POST | `/api/expenses/preview` | Checks only; saves nothing | Used today |
| 57 | POST | `/api/expenses` | Creates | Used today |
| 58 | GET | `/api/expenses` | Reads | Used today (latest 20) |
| 59 | GET | `/api/expenses/{expense_id}` | Reads | **No UI yet** |
| 60 | POST | `/api/expenses/{expense_id}/reversal/preview` | Checks only; saves nothing | **No UI yet** |
| 61 | POST | `/api/expenses/{expense_id}/reversal` | Creates | **No UI yet** |
| 62 | GET | `/api/smartstock/overview` | Reads | **No UI yet** |
| 63 | GET | `/api/smartstock/products/{product_id}` | Reads | **No UI yet** |
| 64 | GET | `/api/business-brain/summary` | Reads | **No UI yet** |
| 65 | GET | `/api/business-brain/best-sellers` | Reads | **No UI yet** |
| 66 | GET | `/api/memory` | Reads | **No UI yet** |
| 67 | GET | `/api/audit-events` | Reads | **No UI yet** |

## System

### 1. GET /api/health

Server and database state. Answers 503 with the same body when the database is down or behind on migrations.

- **Effect:** Reads.
- **Sign-in:** not needed.
- **Confirmation:** None.
- **Screen:** Home: system status panel. Used today.
- **Success:** 200, [HealthResponse](#healthresponse).
- **Specific errors:** 503 with the normal body, not the error shape.

```http
GET /api/health
```

```json
{
 "status": "ok",
 "app": "DukaanSaathi",
 "version": "0.1.0",
 "database": {
  "ok": true,
  "revision": "0013_shop_name_keys",
  "head_revision": "0013_shop_name_keys",
  "migrations_current": true,
  "error": null
 }
}
```

### 2. GET /api/capabilities

Languages, and whether speech-to-text (`stt`), text-to-speech (`tts`) and the LLM are available.

- **Effect:** Reads.
- **Sign-in:** not needed.
- **Confirmation:** None.
- **Screen:** App start; decides whether the microphone and spoken replies are shown. Used today.
- **Success:** 200, [CapabilitiesResponse](#capabilitiesresponse).
- **Specific errors:** none beyond the common ones.

```http
GET /api/capabilities
```

```json
{
 "languages": [
  {
   "code": "te",
   "bcp47": "te-IN",
   "english_name": "Telugu",
   "native_name": "తెలుగు"
  }
 ],
 "default_language": "en",
 "typed_input": true,
 "providers": [
  {
   "kind": "stt",
   "requested": "mock",
   "active": "mock",
   "available": false,
   "reason": null
  }
 ]
}
```

## Authentication

### 3. POST /api/auth/login

Sign in. Sets the `ds_session` cookie (HttpOnly, `Path=/api`, `SameSite=Lax`, 12 hours by default). Page scripts cannot read it.

- **Effect:** Creates a session (and an audit event).
- **Sign-in:** not needed.
- **Confirmation:** None.
- **Screen:** Sign in. Used today.
- **Request body:** [LoginIn](#loginin).
- **Success:** 200, [MeOut](#meout).
- **Specific errors:** 401 `LOGIN_FAILED`; 429 `LOGIN_LOCKED`; 503 `LOGIN_BUSY`.

```http
POST /api/auth/login
{"username": "owner1", "password": "test-owner-password"}
```

```json
{"user_id": 1, "username": "owner1", "shop_id": 1, "shop_name": "My Shop"}
```

### 4. POST /api/auth/logout

Sign out: revokes the session and clears the cookie. Always 204, even when signed out.

- **Effect:** Updates the session.
- **Sign-in:** not needed.
- **Confirmation:** None.
- **Screen:** Header: sign out. Used today.
- **Request body:** none.
- **Success:** 204, no body.
- **Specific errors:** none beyond the common ones.

```http
POST /api/auth/logout
```

```text
204 (no body)
```

### 5. GET /api/auth/me

Who is signed in, and their shop.

- **Effect:** Reads.
- **Sign-in:** needed.
- **Confirmation:** None.
- **Screen:** App start. Used today.
- **Success:** 200, [MeOut](#meout).
- **Specific errors:** none beyond the common ones.

```http
GET /api/auth/me
```

```json
{"user_id": 1, "username": "owner1", "shop_id": 1, "shop_name": "My Shop"}
```

### 6. GET /api/shops

The signed-in user's shop, as a list with one entry. `/auth/me` already gives the shop's id and name.

- **Effect:** Reads.
- **Sign-in:** needed.
- **Confirmation:** None.
- **Screen:** Settings / profile (optional). Not used; not needed.
- **Success:** 200, list of [ShopOut](#shopout).
- **Specific errors:** none beyond the common ones.

```http
GET /api/shops
```

```json
[{"id": 1, "name": "My Shop", "created_at": "2026-12-12T19:02:11.798230Z"}]
```

## Customers

### 7. GET /api/customers

Customers with their balances. `q` searches. The whole list is returned; there are no pages.

- **Effect:** Reads.
- **Sign-in:** needed.
- **Confirmation:** None.
- **Screen:** Customers. Used today.
- **Query:** `q`: string, at most 100 characters, optional; `include_inactive`: boolean, default `false`, optional.
- **Success:** 200, list of [CustomerWithBalance](#customerwithbalance).
- **Specific errors:** none beyond the common ones.

```http
GET /api/customers?q=sita
```

```json
[
 {
  "id": 2,
  "code": "C-0002",
  "first_name": "Sita",
  "last_name": "Devi",
  "full_name": "Sita Devi",
  "mobile": "9876543299",
  "is_active": true,
  "created_at": "2026-12-01T05:00:00Z",
  "aliases": [
   {
    "id": 2,
    "name_part": "first",
    "alias": "Seetha",
    "normalized": "seetha",
    "script": "latin",
    "language": "en",
    "verified_at": "2026-12-01T05:00:00Z"
   }
  ],
  "name_needs_review": false,
  "balance_paise": 0
 }
]
```

### 8. POST /api/customers

Register a customer. Names must be in Latin script; a Telugu or Hindi spelling goes in `native_*` with `transliteration_confirmed: true`.

- **Effect:** Creates.
- **Sign-in:** needed.
- **Confirmation:** The shopkeeper must confirm the English spelling first when the name was typed in Telugu or Hindi. No idempotency key: disable the button while saving.
- **Screen:** Register customer. Used today.
- **Request body:** [CustomerCreate](#customercreate).
- **Success:** 201, [RegisterCustomerResponse](#registercustomerresponse).
- **Specific errors:** 409 `MOBILE_ALREADY_REGISTERED`; 422 `CANONICAL_NAME_NOT_LATIN`, `INVALID_MOBILE`, `MOBILE_REQUIRED_FOR_DUPLICATE_NAME`, `NAME_INVALID_CHARACTERS`, `NAME_REQUIRED`, `TRANSLITERATION_NOT_CONFIRMED`.

```http
POST /api/customers
{
 "first_name": "Ramesh",
 "last_name": "Kumar",
 "mobile": "9876543210",
 "native_first_name": "రమేష్",
 "transliteration_confirmed": true
}
```

```json
{
 "customer": {
  "id": 1,
  "code": "C-0001",
  "first_name": "Ramesh",
  "last_name": "Kumar",
  "full_name": "Ramesh Kumar",
  "mobile": "9876543210",
  "is_active": true,
  "created_at": "2026-12-01T05:00:00Z",
  "aliases": [
   {
    "id": 1,
    "name_part": "first",
    "alias": "రమేష్",
    "normalized": "రమేష్",
    "script": "telugu",
    "language": "te",
    "verified_at": "2026-12-01T05:00:00Z"
   }
  ],
  "name_needs_review": false
 },
 "warnings": []
}
```

### 9. POST /api/customers/transliterate

Proposes Latin spellings for names typed in Telugu or Hindi.

- **Effect:** Checks only; saves nothing.
- **Sign-in:** needed.
- **Confirmation:** None.
- **Screen:** Register customer. Used today.
- **Request body:** [TransliterateRequest](#transliteraterequest).
- **Success:** 200, [TransliterateResponse](#transliterateresponse).
- **Specific errors:** none beyond the common ones.

```http
POST /api/customers/transliterate
{"first_name": "రమేష్", "last_name": "Kumar"}
```

```json
{
 "first_name": {
  "input": "రమేష్",
  "script": "telugu",
  "language": "te",
  "proposal": "Ramesh",
  "needs_confirmation": true
 },
 "last_name": {
  "input": "Kumar",
  "script": "latin",
  "language": "en",
  "proposal": "Kumar",
  "needs_confirmation": false
 },
 "needs_confirmation": true
}
```

### 10. POST /api/customers/identify

Finds a customer step by step: first name, then surname, then mobile. Never picks one when several match.

- **Effect:** Checks only; saves nothing.
- **Sign-in:** needed.
- **Confirmation:** The shopkeeper picks when `candidates` or `suggestions` are returned.
- **Screen:** Customer finder (sale, payment). Used today.
- **Request body:** [IdentifyRequest](#identifyrequest).
- **Success:** 200, [IdentifyResponse](#identifyresponse).
- **Specific errors:** 422 `INVALID_MOBILE`, `NAME_REQUIRED`.

```http
POST /api/customers/identify
{"first_name": "Ramesh"}
```

```json
{
 "status": "needs_surname",
 "customer": null,
 "matched_via": null,
 "candidates": [
  {
   "id": 1,
   "code": "C-0001",
   "first_name": "Ramesh",
   "last_name": "Kumar",
   "full_name": "Ramesh Kumar",
   "mobile": "9876543210",
   "is_active": true,
   "created_at": "2026-12-01T05:00:00Z",
   "aliases": [
    {
     "id": 1,
     "name_part": "first",
     "alias": "రమేష్",
     "normalized": "రమేష్",
     "script": "telugu",
     "language": "te",
     "verified_at": "2026-12-01T05:00:00Z"
    }
   ],
   "name_needs_review": false
  }
 ],
 "requires_explicit_selection": false,
 "not_found_at": null,
 "suggestions": []
}
```

```http
POST /api/customers/identify
{"first_name": "Ramesh", "last_name": "Kumar", "mobile": "9876543210"}
```

```json
{
 "status": "matched",
 "customer": {
  "id": 1,
  "code": "C-0001",
  "first_name": "Ramesh",
  "last_name": "Kumar",
  "full_name": "Ramesh Kumar",
  "mobile": "9876543210",
  "is_active": true,
  "created_at": "2026-12-01T05:00:00Z",
  "aliases": [
   {
    "id": 1,
    "name_part": "first",
    "alias": "రమేష్",
    "normalized": "రమేష్",
    "script": "telugu",
    "language": "te",
    "verified_at": "2026-12-01T05:00:00Z"
   }
  ],
  "name_needs_review": false
 },
 "matched_via": "canonical",
 "candidates": [],
 "requires_explicit_selection": false,
 "not_found_at": null,
 "suggestions": []
}
```

### 11. GET /api/customers/{customer_id}

One customer with balance and saved spellings.

- **Effect:** Reads.
- **Sign-in:** needed.
- **Confirmation:** None.
- **Screen:** Customer details. Used today.
- **Success:** 200, [CustomerWithBalance](#customerwithbalance).
- **Specific errors:** 404 `CUSTOMER_NOT_FOUND`.

```http
GET /api/customers/1
```

```json
{
 "id": 1,
 "code": "C-0001",
 "first_name": "Ramesh",
 "last_name": "Kumar",
 "full_name": "Ramesh Kumar",
 "mobile": "9876543210",
 "is_active": true,
 "created_at": "2026-12-01T05:00:00Z",
 "aliases": [
  {
   "id": 1,
   "name_part": "first",
   "alias": "రమేష్",
   "normalized": "రమేష్",
   "script": "telugu",
   "language": "te",
   "verified_at": "2026-12-01T05:00:00Z"
  }
 ],
 "name_needs_review": false,
 "balance_paise": 2000
}
```

### 12. PATCH /api/customers/{customer_id}

Change a name or mobile. Only the fields sent are changed; `"mobile": null` removes it.

- **Effect:** Updates.
- **Sign-in:** needed.
- **Confirmation:** None.
- **Screen:** Customer details. Used today.
- **Request body:** [CustomerUpdate](#customerupdate).
- **Success:** 200, [CustomerWithBalance](#customerwithbalance).
- **Specific errors:** 404 `CUSTOMER_NOT_FOUND`; 409 `MOBILE_ALREADY_REGISTERED`; 422 `CANONICAL_NAME_NOT_LATIN`, `INVALID_MOBILE`, `MOBILE_REQUIRED_FOR_DUPLICATE_NAME`, `NAME_INVALID_CHARACTERS`, `NAME_REQUIRED`.

```http
PATCH /api/customers/2
{"mobile": "9876543299"}
```

```json
{
 "id": 2,
 "code": "C-0002",
 "first_name": "Sita",
 "last_name": "Devi",
 "full_name": "Sita Devi",
 "mobile": "9876543299",
 "is_active": true,
 "created_at": "2026-12-01T05:00:00Z",
 "aliases": [
  {
   "id": 2,
   "name_part": "first",
   "alias": "Seetha",
   "normalized": "seetha",
   "script": "latin",
   "language": "en",
   "verified_at": "2026-12-01T05:00:00Z"
  }
 ],
 "name_needs_review": false,
 "balance_paise": 0
}
```

### 13. POST /api/customers/{customer_id}/aliases

Save another spelling of a first name or surname.

- **Effect:** Creates.
- **Sign-in:** needed.
- **Confirmation:** `confirmed: true`, only after an explicit yes.
- **Screen:** Customer details. Used today.
- **Request body:** [AliasCreate](#aliascreate).
- **Success:** 201, [AliasOut](#aliasout).
- **Specific errors:** 404 `CUSTOMER_NOT_FOUND`; 409 `ALIAS_ALREADY_EXISTS`; 422 `ALIAS_MATCHES_CANONICAL`, `NAME_INVALID_CHARACTERS`, `NAME_REQUIRED`.

```http
POST /api/customers/2/aliases
{"name_part": "first", "alias": "Seetha", "confirmed": true}
```

```json
{
 "id": 2,
 "name_part": "first",
 "alias": "Seetha",
 "normalized": "seetha",
 "script": "latin",
 "language": "en",
 "verified_at": "2026-12-01T05:00:00Z"
}
```

### 14. DELETE /api/customers/{customer_id}/aliases/{alias_id}

Remove a saved spelling.

- **Effect:** Deletes the alias (audited).
- **Sign-in:** needed.
- **Confirmation:** Ask before calling; the API does not.
- **Screen:** Customer details; Memory. Used today.
- **Success:** 204, no body.
- **Specific errors:** 404 `ALIAS_NOT_FOUND`, `CUSTOMER_NOT_FOUND`.

```http
DELETE /api/customers/2/aliases/2
```

```text
204 (no body)
```

### 15. GET /api/customers/{customer_id}/ledger

Every transaction of one customer, newest first, with the balance after each. Not paged.

- **Effect:** Reads.
- **Sign-in:** needed.
- **Confirmation:** None.
- **Screen:** Customer ledger. Used today.
- **Success:** 200, [CustomerLedgerOut](#customerledgerout).
- **Specific errors:** 404 `CUSTOMER_NOT_FOUND`.

```http
GET /api/customers/1/ledger
```

```json
{
 "customer": {
  "id": 1,
  "code": "C-0001",
  "full_name": "Ramesh Kumar",
  "mobile": "9876543210"
 },
 "balance_paise": 2000,
 "entries": [
  {
   "id": 3,
   "kind": "repayment",
   "customer": {
    "id": 1,
    "code": "C-0001",
    "full_name": "Ramesh Kumar",
    "mobile": "9876543210"
   },
   "total_paise": 0,
   "cash_paise": 0,
   "upi_paise": 0,
   "credit_paise": 0,
   "repayment_paise": 1000,
   "repayment_method": "upi",
   "balance_delta_paise": -1000,
   "note": null,
   "reason": null,
   "reverses_id": null,
   "reversed_by_id": null,
   "occurred_at": "2026-12-10T06:00:00Z",
   "created_at": "2026-12-10T06:00:00Z",
   "balance_after_paise": 2000
  }
 ]
}
```

## Sales, payments and reversals

### 16. POST /api/ledger/sales/preview

Checks a sale and shows what would be saved. `lines` is optional; with it, the line totals must add up to `total_paise` and the stock before and after is shown.

- **Effect:** Checks only; saves nothing.
- **Sign-in:** needed.
- **Confirmation:** Step 1 of 2.
- **Screen:** Record sale. Used today (without `lines`).
- **Request body:** [SaleInput](#saleinput).
- **Success:** 200, [SalePreviewOut](#salepreviewout).
- **Specific errors:** 404 `CUSTOMER_NOT_FOUND`, `PRODUCT_NOT_FOUND`; 422 `CASH_EXCEEDS_TOTAL`, `CREDIT_MISMATCH`, `CREDIT_REQUIRES_CUSTOMER`, `CUSTOMER_VERIFICATION_REQUIRED`, `DUPLICATE_PRODUCT_LINE`, `PAID_EXCEEDS_TOTAL`, `PRODUCT_INACTIVE`, `QUANTITY_NOT_WHOLE`, `SALE_LINES_TOTAL_MISMATCH`, `SALE_TOTAL_NOT_POSITIVE`, `STOCK_INSUFFICIENT`, `UPI_EXCEEDS_TOTAL`.

```http
POST /api/ledger/sales/preview
{
 "customer_id": 1,
 "total_paise": 9000,
 "cash_paise": 4000,
 "upi_paise": 2000,
 "credit_paise": 3000,
 "note": null,
 "identity_confirmed": true,
 "lines": [
  {
   "product_id": 1,
   "quantity_milli": 6000,
   "line_total_paise": 9000
  }
 ]
}
```

```json
{
 "customer": {
  "id": 1,
  "code": "C-0001",
  "full_name": "Ramesh Kumar",
  "mobile": "9876543210"
 },
 "total_paise": 9000,
 "cash_paise": 4000,
 "upi_paise": 2000,
 "credit_paise": 3000,
 "note": null,
 "balance_before_paise": 0,
 "balance_after_paise": 3000,
 "lines": [
  {
   "product": {
    "id": 1,
    "code": "P-0001",
    "name": "Maggi",
    "unit": "packet"
   },
   "quantity_milli": 6000,
   "line_total_paise": 9000,
   "track_stock": true,
   "stock_before_milli": 50000,
   "stock_after_milli": 44000,
   "movement_id": null
  }
 ]
}
```

### 17. POST /api/ledger/sales

Save a sale. With `lines`, tracked stock goes down.

- **Effect:** Creates.
- **Sign-in:** needed.
- **Confirmation:** **Yes.** `confirmed: true` and an `idempotency_key`; call its `/preview` first. Same key and same body again: 200 with `replayed: true`.
- **Screen:** Record sale. Used today (without `lines`).
- **Request body:** [SaleCommit](#salecommit).
- **Success:** 200 or 201, [RecordResultOut](#recordresultout).
- **Specific errors:** 404 `CUSTOMER_NOT_FOUND`, `PRODUCT_NOT_FOUND`; 409 `IDEMPOTENCY_KEY_REUSED`, `TRANSACTION_CONFLICT`; 422 `CASH_EXCEEDS_TOTAL`, `CREDIT_MISMATCH`, `CREDIT_REQUIRES_CUSTOMER`, `CUSTOMER_VERIFICATION_REQUIRED`, `DUPLICATE_PRODUCT_LINE`, `PAID_EXCEEDS_TOTAL`, `PRODUCT_INACTIVE`, `QUANTITY_NOT_WHOLE`, `SALE_LINES_TOTAL_MISMATCH`, `SALE_TOTAL_NOT_POSITIVE`, `STOCK_INSUFFICIENT`, `UPI_EXCEEDS_TOTAL`.

```http
POST /api/ledger/sales
{
 "customer_id": 1,
 "total_paise": 9000,
 "cash_paise": 4000,
 "upi_paise": 2000,
 "credit_paise": 3000,
 "note": null,
 "identity_confirmed": true,
 "lines": [
  {
   "product_id": 1,
   "quantity_milli": 6000,
   "line_total_paise": 9000
  }
 ],
 "confirmed": true,
 "idempotency_key": "example-key-0005"
}
```

```json
{
 "transaction": {
  "id": 1,
  "kind": "sale",
  "customer": {
   "id": 1,
   "code": "C-0001",
   "full_name": "Ramesh Kumar",
   "mobile": "9876543210"
  },
  "total_paise": 9000,
  "cash_paise": 4000,
  "upi_paise": 2000,
  "credit_paise": 3000,
  "repayment_paise": 0,
  "repayment_method": null,
  "balance_delta_paise": 3000,
  "note": null,
  "reason": null,
  "reverses_id": null,
  "reversed_by_id": null,
  "occurred_at": "2026-12-10T06:00:00Z",
  "created_at": "2026-12-10T06:00:00Z"
 },
 "customer_balance_paise": 3000,
 "replayed": false,
 "sale_lines": [
  {
   "product": {
    "id": 1,
    "code": "P-0001",
    "name": "Maggi",
    "unit": "packet"
   },
   "quantity_milli": 6000,
   "line_total_paise": 9000,
   "track_stock": true,
   "stock_before_milli": null,
   "stock_after_milli": null,
   "movement_id": 5
  }
 ]
}
```

### 18. POST /api/ledger/repayments/preview

Checks a customer payment. `method` is always required.

- **Effect:** Checks only; saves nothing.
- **Sign-in:** needed.
- **Confirmation:** Step 1 of 2.
- **Screen:** Record payment. Used today.
- **Request body:** [RepaymentInput](#repaymentinput).
- **Success:** 200, [RepaymentPreviewOut](#repaymentpreviewout).
- **Specific errors:** 404 `CUSTOMER_NOT_FOUND`; 422 `CUSTOMER_VERIFICATION_REQUIRED`, `NO_OUTSTANDING_BALANCE`, `REPAYMENT_EXCEEDS_BALANCE`.

```http
POST /api/ledger/repayments/preview
{"customer_id": 1, "amount_paise": 1000, "method": "upi", "identity_confirmed": true}
```

```json
{
 "customer": {
  "id": 1,
  "code": "C-0001",
  "full_name": "Ramesh Kumar",
  "mobile": "9876543210"
 },
 "amount_paise": 1000,
 "method": "upi",
 "note": null,
 "balance_before_paise": 3000,
 "balance_after_paise": 2000
}
```

### 19. POST /api/ledger/repayments

Save a customer payment.

- **Effect:** Creates.
- **Sign-in:** needed.
- **Confirmation:** **Yes.** `confirmed: true` and an `idempotency_key`; call its `/preview` first. Same key and same body again: 200 with `replayed: true`.
- **Screen:** Record payment. Used today.
- **Request body:** [RepaymentCommit](#repaymentcommit).
- **Success:** 200 or 201, [RecordResultOut](#recordresultout).
- **Specific errors:** 404 `CUSTOMER_NOT_FOUND`; 409 `IDEMPOTENCY_KEY_REUSED`, `TRANSACTION_CONFLICT`; 422 `CUSTOMER_VERIFICATION_REQUIRED`, `NO_OUTSTANDING_BALANCE`, `REPAYMENT_EXCEEDS_BALANCE`.

```http
POST /api/ledger/repayments
{
 "customer_id": 1,
 "amount_paise": 1000,
 "method": "upi",
 "identity_confirmed": true,
 "confirmed": true,
 "idempotency_key": "example-key-0007"
}
```

```json
{
 "transaction": {
  "id": 3,
  "kind": "repayment",
  "customer": {
   "id": 1,
   "code": "C-0001",
   "full_name": "Ramesh Kumar",
   "mobile": "9876543210"
  },
  "total_paise": 0,
  "cash_paise": 0,
  "upi_paise": 0,
  "credit_paise": 0,
  "repayment_paise": 1000,
  "repayment_method": "upi",
  "balance_delta_paise": -1000,
  "note": null,
  "reason": null,
  "reverses_id": null,
  "reversed_by_id": null,
  "occurred_at": "2026-12-10T06:00:00Z",
  "created_at": "2026-12-10T06:00:00Z"
 },
 "customer_balance_paise": 2000,
 "replayed": false
}
```

### 20. POST /api/ledger/transactions/{transaction_id}/reversal/preview

Shows what undoing a sale or payment would do to the balance. It does **not** show the stock that a sale with products would return.

- **Effect:** Checks only; saves nothing.
- **Sign-in:** needed.
- **Confirmation:** Step 1 of 2.
- **Screen:** History; customer ledger. Used today.
- **Request body:** [ReversalInput](#reversalinput).
- **Success:** 200, [ReversalPreviewOut](#reversalpreviewout).
- **Specific errors:** 404 `TRANSACTION_NOT_FOUND`; 409 `ALREADY_REVERSED`; 422 `CANNOT_REVERSE_REVERSAL`, `REVERSAL_REASON_REQUIRED`, `REVERSAL_WOULD_CREATE_ADVANCE`.

```http
POST /api/ledger/transactions/4/reversal/preview
{"reason": "Wrong customer"}
```

```json
{
 "original": {
  "id": 4,
  "kind": "sale",
  "customer": {
   "id": 2,
   "code": "C-0002",
   "full_name": "Sita Devi",
   "mobile": "9876543299"
  },
  "total_paise": 9000,
  "cash_paise": 9000,
  "upi_paise": 0,
  "credit_paise": 0,
  "repayment_paise": 0,
  "repayment_method": null,
  "balance_delta_paise": 0,
  "note": null,
  "reason": null,
  "reverses_id": null,
  "reversed_by_id": null,
  "occurred_at": "2026-12-10T06:00:00Z",
  "created_at": "2026-12-10T06:00:00Z"
 },
 "balance_before_paise": 0,
 "balance_after_paise": 0
}
```

### 21. POST /api/ledger/transactions/{transaction_id}/reversal

Undo a sale or payment by adding a reversal. The original stays. A sale with products puts its stock back in the same save.

- **Effect:** Creates.
- **Sign-in:** needed.
- **Confirmation:** **Yes.** `confirmed: true` and an `idempotency_key`; call its `/preview` first. Same key and same body again: 200 with `replayed: true`.
- **Screen:** History; customer ledger. Used today.
- **Request body:** [ReversalCommit](#reversalcommit).
- **Success:** 201, [RecordResultOut](#recordresultout).
- **Specific errors:** 404 `TRANSACTION_NOT_FOUND`; 409 `ALREADY_REVERSED`, `IDEMPOTENCY_KEY_REUSED`, `TRANSACTION_CONFLICT`; 422 `CANNOT_REVERSE_REVERSAL`, `REVERSAL_REASON_REQUIRED`, `REVERSAL_WOULD_CREATE_ADVANCE`.

```http
POST /api/ledger/transactions/4/reversal
{"reason": "Wrong customer", "confirmed": true, "idempotency_key": "example-key-0009"}
```

```json
{
 "transaction": {
  "id": 5,
  "kind": "reversal",
  "customer": {
   "id": 2,
   "code": "C-0002",
   "full_name": "Sita Devi",
   "mobile": "9876543299"
  },
  "total_paise": -9000,
  "cash_paise": -9000,
  "upi_paise": 0,
  "credit_paise": 0,
  "repayment_paise": 0,
  "repayment_method": null,
  "balance_delta_paise": 0,
  "note": null,
  "reason": "Wrong customer",
  "reverses_id": 4,
  "reversed_by_id": null,
  "occurred_at": "2026-12-10T06:00:00Z",
  "created_at": "2026-12-10T06:00:00Z"
 },
 "customer_balance_paise": 0,
 "replayed": false
}
```

### 22. GET /api/ledger/transactions

Transactions, newest first. For the next page send the last id as `before_id`. The products of a sale are not included.

- **Effect:** Reads.
- **Sign-in:** needed.
- **Confirmation:** None.
- **Screen:** History. Used today.
- **Query:** `customer_id`: integer, optional; `kind`: `sale` / `repayment` / `reversal`, optional; `before_id`: integer, optional; `limit`: integer, ≥ 1, ≤ 200, default `50`, optional.
- **Success:** 200, list of [TransactionOut](#transactionout).
- **Specific errors:** none beyond the common ones.

```http
GET /api/ledger/transactions?limit=2
```

```json
[
 {
  "id": 2,
  "kind": "sale",
  "customer": null,
  "total_paise": 5000,
  "cash_paise": 5000,
  "upi_paise": 0,
  "credit_paise": 0,
  "repayment_paise": 0,
  "repayment_method": null,
  "balance_delta_paise": 0,
  "note": null,
  "reason": null,
  "reverses_id": null,
  "reversed_by_id": null,
  "occurred_at": "2026-12-10T06:00:00Z",
  "created_at": "2026-12-10T06:00:00Z"
 }
]
```

### 23. GET /api/ledger/transactions/{transaction_id}

One transaction. The products of a sale are **not** included.

- **Effect:** Reads.
- **Sign-in:** needed.
- **Confirmation:** None.
- **Screen:** Transaction details. Not used.
- **Success:** 200, [TransactionOut](#transactionout).
- **Specific errors:** 404 `TRANSACTION_NOT_FOUND`.

```http
GET /api/ledger/transactions/1
```

```json
{
 "id": 1,
 "kind": "sale",
 "customer": {
  "id": 1,
  "code": "C-0001",
  "full_name": "Ramesh Kumar",
  "mobile": "9876543210"
 },
 "total_paise": 9000,
 "cash_paise": 4000,
 "upi_paise": 2000,
 "credit_paise": 3000,
 "repayment_paise": 0,
 "repayment_method": null,
 "balance_delta_paise": 3000,
 "note": null,
 "reason": null,
 "reverses_id": null,
 "reversed_by_id": null,
 "occurred_at": "2026-12-10T06:00:00Z",
 "created_at": "2026-12-10T06:00:00Z"
}
```

## Reports

### 24. GET /api/reports/daily

One business day: gross, reversed and net figures, money collected, udhaar outstanding. Without `date`: today.

- **Effect:** Reads.
- **Sign-in:** needed.
- **Confirmation:** None.
- **Screen:** Dashboard. Used today (today only).
- **Query:** `date`: date (`YYYY-MM-DD`), optional.
- **Success:** 200, [DailySummaryOut](#dailysummaryout).
- **Specific errors:** none beyond the common ones.

```http
GET /api/reports/daily
```

```json
{
 "date": "2026-12-10",
 "timezone": "Asia/Kolkata",
 "total_sales_paise": 23000,
 "cash_sales_paise": 18000,
 "upi_sales_paise": 2000,
 "credit_given_paise": 3000,
 "sale_count": 3,
 "repayments_paise": 1000,
 "cash_repayments_paise": 0,
 "upi_repayments_paise": 1000,
 "repayment_count": 1,
 "reversal_count": 1,
 "reversed_sales_paise": 9000,
 "reversed_cash_sales_paise": 9000,
 "reversed_upi_sales_paise": 0,
 "reversed_credit_paise": 0,
 "reversed_repayments_paise": 0,
 "reversed_cash_repayments_paise": 0,
 "reversed_upi_repayments_paise": 0,
 "net_sales_paise": 14000,
 "net_cash_sales_paise": 9000,
 "net_upi_sales_paise": 2000,
 "net_credit_given_paise": 3000,
 "net_repayments_paise": 1000,
 "net_cash_repayments_paise": 0,
 "net_upi_repayments_paise": 1000,
 "cash_collected_paise": 9000,
 "upi_collected_paise": 3000,
 "total_collected_paise": 12000,
 "outstanding_end_of_day_paise": 2000,
 "current_outstanding_paise": 2000,
 "customers_with_outstanding": 1
}
```

### 25. GET /api/reports/outstanding

Customers who owe the most, highest first.

- **Effect:** Reads.
- **Sign-in:** needed.
- **Confirmation:** None.
- **Screen:** Dashboard. Used today.
- **Query:** `limit`: integer, ≥ 1, ≤ 100, default `10`, optional.
- **Success:** 200, list of [OutstandingCustomerOut](#outstandingcustomerout).
- **Specific errors:** none beyond the common ones.

```http
GET /api/reports/outstanding?limit=5
```

```json
[
 {
  "customer": {
   "id": 1,
   "code": "C-0001",
   "full_name": "Ramesh Kumar",
   "mobile": "9876543210"
  },
  "balance_paise": 2000
 }
]
```

### 26. GET /api/reports/finances

Money in and out over a period. Without dates: today. At most 366 days. Never call the net figures profit or cash in hand.

- **Effect:** Reads.
- **Sign-in:** needed.
- **Confirmation:** None.
- **Screen:** Expenses ("Money in and out"). Used today.
- **Query:** `from`: date (`YYYY-MM-DD`), optional; `to`: date (`YYYY-MM-DD`), optional.
- **Success:** 200, [FinancesOut](#financesout).
- **Specific errors:** 422 `REPORT_RANGE_INVALID`, `REPORT_RANGE_TOO_LONG`.

```http
GET /api/reports/finances?from=2026-12-01&to=2026-12-10
```

```json
{
 "from": "2026-12-01",
 "to": "2026-12-10",
 "timezone": "Asia/Kolkata",
 "cash_collected_paise": 9000,
 "upi_collected_paise": 3000,
 "total_collected_paise": 12000,
 "credit_given_paise": 3000,
 "cash_expenses_paise": 0,
 "upi_expenses_paise": 120000,
 "total_expenses_paise": 120000,
 "expense_count": 1,
 "expenses_by_category": {
  "rent": 0,
  "electricity": 120000,
  "salary": 0,
  "transport": 0,
  "maintenance": 0,
  "supplies": 0,
  "other": 0
 },
 "cash_paid_to_suppliers_paise": 0,
 "upi_paid_to_suppliers_paise": 15000,
 "total_paid_to_suppliers_paise": 15000,
 "purchases_total_paise": 40000,
 "purchases_unpaid_paise": 25000,
 "purchase_count": 1,
 "net_cash_movement_paise": 9000,
 "net_upi_movement_paise": -132000,
 "net_total_movement_paise": -123000,
 "customers_owe_paise": 2000,
 "customers_with_outstanding": 1,
 "owed_to_suppliers_paise": 25000
}
```

## Assistant

### 27. POST /api/assistant/conversations

Start a conversation.

- **Effect:** Creates.
- **Sign-in:** needed.
- **Confirmation:** None.
- **Screen:** Home: chat. Used today.
- **Request body:** none.
- **Success:** 201, [ConversationOut](#conversationout).
- **Specific errors:** none beyond the common ones.

```http
POST /api/assistant/conversations
```

```json
{
 "id": 1,
 "language": "en",
 "step": "idle",
 "state_version": 0,
 "turns": [],
 "pending_action": null,
 "offer": null,
 "proposal": null
}
```

### 28. GET /api/assistant/conversations/{conversation_id}

The conversation as it is now: the latest 100 turns and anything waiting for an answer. Use after a reload or a 409.

- **Effect:** Reads.
- **Sign-in:** needed.
- **Confirmation:** None.
- **Screen:** Home: chat. Used today.
- **Success:** 200, [ConversationOut](#conversationout).
- **Specific errors:** 404 `CONVERSATION_NOT_FOUND`.

```http
GET /api/assistant/conversations/1
```

```json
{
 "id": 1,
 "language": "en",
 "step": "idle",
 "state_version": 35,
 "turns": [
  {
   "id": 72,
   "role": "assistant",
   "text": "Cancelled. No customer was registered.",
   "source": "text",
   "created_at": "2026-12-10T06:00:00Z"
  }
 ],
 "pending_action": null,
 "offer": null,
 "proposal": null
}
```

### 29. POST /api/assistant/conversations/{conversation_id}/messages

Send a typed message (`text`) **or** a tapped card (`selection`), never both. See "Assistant replies" below.

- **Effect:** Adds turns. A typed "yes" also saves what is waiting (sale, payment, purchase, expense, saved name or new customer).
- **Sign-in:** needed.
- **Confirmation:** The server asks and waits; nothing is saved without a yes.
- **Screen:** Home: chat. Used today.
- **Request body:** [MessageIn](#messagein).
- **Success:** 200, [AssistantReply](#assistantreply).
- **Specific errors:** 404 `CONVERSATION_NOT_FOUND`; 409 `CONVERSATION_CHANGED`, `SELECTION_STALE`; 422 `SELECTION_NOT_OFFERED`.

```http
POST /api/assistant/conversations/1/messages
{"text": "cash sale of 2 packets noodles for 30"}
```

```json
{
 "conversation": {
  "id": 1,
  "language": "en",
  "step": "awaiting_confirmation",
  "state_version": 1,
  "turns": [
   {
    "id": 2,
    "role": "assistant",
    "text": "Please check this sale:\nCustomer: walk-in\nTotal ₹30 (from \"for 30\")\nCash paid ₹30 (from \"cash sale\")\nUPI paid ₹0 (calculated: not mentioned)\nUdhaar (credit) ₹0 (calculated: total − cash − UPI)\nItem: Maggi 2 packet (stock after 42 packet)\nSay \"yes\" to save this sale or \"no\" to cancel it. Nothing is saved until you confirm.",
    "source": "text",
    "created_at": "2026-12-10T06:00:00Z"
   }
  ],
  "pending_action": {
   "id": 1,
   "kind": "sale",
   "status": "pending",
   "preview": {
    "customer": null,
    "total_paise": 3000,
    "cash_paise": 3000,
    "upi_paise": 0,
    "credit_paise": 0,
    "balance_before_paise": null,
    "balance_after_paise": null,
    "lines": [
     {
      "product": {
       "id": 1,
       "code": "P-0001",
       "name": "Maggi",
       "unit": "packet"
      },
      "quantity_milli": 2000,
      "line_total_paise": 3000,
      "track_stock": true,
      "stock_before_milli": 44000,
      "stock_after_milli": 42000
     }
    ]
   },
   "evidence": {
    "total": {
     "paise": 3000,
     "source": "explicit",
     "text": "for 30"
    },
    "cash": {
     "paise": 3000,
     "source": "structural",
     "text": "cash sale"
    },
    "credit": {
     "paise": 0,
     "source": "derived",
     "text": "total − cash − UPI"
    },
    "upi": {
     "paise": 0,
     "source": "derived",
     "text": "not mentioned"
    }
   },
   "expires_at": "2026-12-10T06:10:00Z"
  },
  "offer": null,
  "proposal": null
 },
 "transaction": null,
 "customer_balance_paise": null,
 "replayed": false,
 "result": null
}
```

```http
POST /api/assistant/conversations/1/messages
{"text": "Ramesh bought goods for 500, paid 200 cash"}
```

```json
{
 "conversation": {
  "id": 1,
  "language": "en",
  "step": "identifying",
  "state_version": 4,
  "turns": [
   {
    "id": 8,
    "role": "assistant",
    "text": "There are 2 customers named Ramesh. What is the surname? You can also tap one below.",
    "source": "text",
    "created_at": "2026-12-10T06:00:00Z"
   }
  ],
  "pending_action": null,
  "offer": {
   "offer_id": "1-4",
   "type": "candidate",
   "customers": [
    {
     "id": 1,
     "code": "C-0001",
     "full_name": "Ramesh Kumar",
     "mobile": "9876543210"
    }
   ]
  },
  "proposal": null
 },
 "transaction": null,
 "customer_balance_paise": null,
 "replayed": false,
 "result": null
}
```

```http
POST /api/assistant/conversations/1/messages
{"selection": {"offer_id": "1-38", "type": "candidate", "customer_id": 1}}
```

```json
{
 "conversation": {
  "id": 1,
  "language": "en",
  "step": "verifying",
  "state_version": 39,
  "turns": [
   {
    "id": 80,
    "role": "assistant",
    "text": "More than one customer is named Ramesh Kumar. Is this the right one: Ramesh Kumar, C-0001, mobile 9876543210? Tap to confirm before I continue.",
    "source": "text",
    "created_at": "2026-12-10T06:11:00Z"
   }
  ],
  "pending_action": null,
  "offer": {
   "offer_id": "1-39",
   "type": "verify_namesake",
   "customers": [
    {
     "id": 1,
     "code": "C-0001",
     "full_name": "Ramesh Kumar",
     "mobile": "9876543210"
    }
   ]
  },
  "proposal": null
 },
 "transaction": null,
 "customer_balance_paise": null,
 "replayed": false,
 "result": null
}
```

### 30. POST /api/assistant/actions/{action_id}/confirm

Save the sale or payment in `pending_action`.

- **Effect:** Creates.
- **Sign-in:** needed.
- **Confirmation:** Is itself the confirmation. No key is needed: the preview can be saved only once, and confirming again answers 200 with `replayed: true`.
- **Screen:** Home: chat. Used today.
- **Request body:** none.
- **Success:** 200, [AssistantReply](#assistantreply).
- **Specific errors:** 404 `ACTION_NOT_FOUND`; 409 `ACTION_CANCELLED`, `ACTION_EXPIRED`, `ACTION_FAILED`, `ACTION_SUPERSEDED`, `CONVERSATION_CHANGED`.

```http
POST /api/assistant/actions/1/confirm
```

```json
{
 "conversation": {
  "id": 1,
  "language": "en",
  "step": "idle",
  "state_version": 2,
  "turns": [
   {
    "id": 4,
    "role": "assistant",
    "text": "Saved the walk-in sale.",
    "source": "text",
    "created_at": "2026-12-10T06:00:00Z"
   }
  ],
  "pending_action": null,
  "offer": null,
  "proposal": null
 },
 "transaction": {
  "id": 6,
  "kind": "sale",
  "customer": null,
  "total_paise": 3000,
  "cash_paise": 3000,
  "upi_paise": 0,
  "credit_paise": 0,
  "repayment_paise": 0,
  "repayment_method": null,
  "balance_delta_paise": 0,
  "note": null,
  "reason": null,
  "reverses_id": null,
  "reversed_by_id": null,
  "occurred_at": "2026-12-10T06:00:00Z",
  "created_at": "2026-12-10T06:00:00Z"
 },
 "customer_balance_paise": null,
 "replayed": false,
 "result": null
}
```

### 31. POST /api/assistant/actions/{action_id}/cancel

Drop the sale or payment in `pending_action`. Same reply shape as the purchase cancel below.

- **Effect:** Updates the preview; saves no transaction.
- **Sign-in:** needed.
- **Confirmation:** None.
- **Screen:** Home: chat. Used today.
- **Request body:** none.
- **Success:** 200, [AssistantReply](#assistantreply).
- **Specific errors:** 404 `ACTION_NOT_FOUND`; 409 `ACTION_CANCELLED`, `ACTION_CONFIRMED`, `ACTION_EXPIRED`, `ACTION_SUPERSEDED`, `CONVERSATION_CHANGED`.

### 32. POST /api/assistant/purchase-actions/{action_id}/confirm

Save the purchase in `pending_purchase`. These ids are separate from `pending_action` ids. The saved purchase comes back in `purchase_result`.

- **Effect:** Creates.
- **Sign-in:** needed.
- **Confirmation:** Is itself the confirmation. No key is needed: the preview can be saved only once, and confirming again answers 200 with `replayed: true`.
- **Screen:** Home: chat. Used today.
- **Request body:** none.
- **Success:** 200, [AssistantReply](#assistantreply).
- **Specific errors:** 404 `ACTION_NOT_FOUND`; 409 `ACTION_CANCELLED`, `ACTION_EXPIRED`, `ACTION_SUPERSEDED`, `CONVERSATION_CHANGED`.

```http
POST /api/assistant/purchase-actions/2/confirm
```

```json
{
 "conversation": {
  "id": 1,
  "language": "en",
  "step": "idle",
  "state_version": 22,
  "turns": [
   {
    "id": 46,
    "role": "assistant",
    "text": "Saved the purchase of ₹200. The stock has been added.",
    "source": "text",
    "created_at": "2026-12-10T06:00:00Z"
   }
  ],
  "pending_action": null,
  "offer": null,
  "proposal": null
 },
 "transaction": null,
 "customer_balance_paise": null,
 "replayed": false,
 "result": null,
 "purchase_result": {
  "purchase": {
   "id": 4,
   "kind": "purchase",
   "supplier_name": null,
   "purchased_on": "2026-12-10",
   "total_paise": 20000,
   "paid_paise": 20000,
   "paid_method": "cash",
   "payment_status": "paid",
   "outstanding_paise": 0,
   "note": null,
   "reverses_id": null,
   "reversed_by_id": null,
   "reason": null,
   "created_at": "2026-12-10T06:00:00Z",
   "lines": [
    {
     "id": 3,
     "product": {
      "id": 2,
      "code": "P-0002",
      "name": "Sugar",
      "unit": "kg"
     },
     "quantity_milli": 5000,
     "line_total_paise": 20000,
     "movement_id": 12
    }
   ]
  },
  "replayed": false
 }
}
```

### 33. POST /api/assistant/purchase-actions/{action_id}/cancel

Drop the purchase in `pending_purchase`.

- **Effect:** Updates the preview; saves no purchase.
- **Sign-in:** needed.
- **Confirmation:** None.
- **Screen:** Home: chat. Used today.
- **Request body:** none.
- **Success:** 200, [AssistantReply](#assistantreply).
- **Specific errors:** 404 `ACTION_NOT_FOUND`; 409 `ACTION_CANCELLED`, `ACTION_CONFIRMED`, `ACTION_EXPIRED`, `ACTION_SUPERSEDED`, `CONVERSATION_CHANGED`.

```http
POST /api/assistant/purchase-actions/1/cancel
```

```json
{
 "conversation": {
  "id": 1,
  "language": "en",
  "step": "idle",
  "state_version": 16,
  "turns": [
   {
    "id": 33,
    "role": "assistant",
    "text": "Cancelled. Nothing was saved.",
    "source": "text",
    "created_at": "2026-12-10T06:00:00Z"
   }
  ],
  "pending_action": null,
  "offer": null,
  "proposal": null
 },
 "transaction": null,
 "customer_balance_paise": null,
 "replayed": false,
 "result": null
}
```

### 34. POST /api/assistant/expense-actions/{action_id}/confirm

Save the expense in `pending_expense`. These ids are separate too. The saved expense comes back in `expense_result`.

- **Effect:** Creates.
- **Sign-in:** needed.
- **Confirmation:** Is itself the confirmation. No key is needed: the preview can be saved only once, and confirming again answers 200 with `replayed: true`.
- **Screen:** Home: chat. Used today.
- **Request body:** none.
- **Success:** 200, [AssistantReply](#assistantreply).
- **Specific errors:** 404 `ACTION_NOT_FOUND`; 409 `ACTION_CANCELLED`, `ACTION_EXPIRED`, `ACTION_SUPERSEDED`, `CONVERSATION_CHANGED`.

```http
POST /api/assistant/expense-actions/1/confirm
```

```json
{
 "conversation": {
  "id": 1,
  "language": "en",
  "step": "idle",
  "state_version": 10,
  "turns": [
   {
    "id": 20,
    "role": "assistant",
    "text": "Saved the expense: Transport, ₹200.",
    "source": "text",
    "created_at": "2026-12-10T06:00:00Z"
   }
  ],
  "pending_action": null,
  "offer": null,
  "proposal": null
 },
 "transaction": null,
 "customer_balance_paise": null,
 "replayed": false,
 "result": null,
 "expense_result": {
  "expense": {
   "id": 4,
   "kind": "expense",
   "category": "transport",
   "amount_paise": 20000,
   "paid_method": "cash",
   "spent_on": "2026-12-10",
   "note": null,
   "reverses_id": null,
   "reversed_by_id": null,
   "reason": null,
   "created_at": "2026-12-10T06:00:00Z"
  },
  "replayed": false
 }
}
```

### 35. POST /api/assistant/expense-actions/{action_id}/cancel

Drop the expense in `pending_expense`. Same reply shape as the purchase cancel above.

- **Effect:** Updates the preview; saves no expense.
- **Sign-in:** needed.
- **Confirmation:** None.
- **Screen:** Home: chat. Used today.
- **Request body:** none.
- **Success:** 200, [AssistantReply](#assistantreply).
- **Specific errors:** 404 `ACTION_NOT_FOUND`; 409 `ACTION_CANCELLED`, `ACTION_CONFIRMED`, `ACTION_EXPIRED`, `ACTION_SUPERSEDED`, `CONVERSATION_CHANGED`.

### Assistant replies

All message, confirm and cancel calls answer with the same `AssistantReply`. Replace the whole
conversation on screen with `conversation`, then look at what is filled in.

**What is waiting.** At most one preview is open at a time:

| Field in `conversation` | Show | Yes / No goes to |
|---|---|---|
| `pending_action` (`kind` is `sale` or `repayment`) | Sale or payment card | `/assistant/actions/{id}/confirm` or `/cancel` |
| `pending_purchase` | Purchase card | `/assistant/purchase-actions/{id}/…` |
| `pending_expense` | Expense card | `/assistant/expense-actions/{id}/…` |
| `offer` with `type` `candidate`, `suggestion` or `verify_namesake` | Customer cards | `selection` with the offer's `offer_id` and `type`, and the tapped `customer_id` |
| `proposal` (`alias` or `registration`) | Yes / No card | Yes: `selection` with the offer's `offer_id` and `type`, plus `customer_id` when the offer lists a customer. No: `type: "decline"` |

A preview ends after 10 minutes (`expires_at`). `state_version` changes on every turn and needs no
handling.

**What was saved.** Only these mean something was saved: `transaction`, `purchase_result` or
`expense_result`. A confirm can answer **200 with none of them**, for example when the balance has
changed since the preview. The reply text then says why. Check these fields, not the status.

**The previews are not described in the OpenAPI schema.** They are plain objects there. These are the
fields, read from the code and the recorded replies:

| Preview | Fields |
|---|---|
| Sale | `customer` (or `null` for walk-in), `total_paise`, `cash_paise`, `upi_paise`, `credit_paise`, `balance_before_paise`, `balance_after_paise`, and `lines` only when a product was named |
| Repayment | `customer`, `amount_paise`, `method`, `balance_before_paise`, `balance_after_paise` |
| Purchase | Same as the purchase preview, without `note` |
| Expense | Same as the expense preview |

`evidence` in `pending_action` says where each amount came from: keys `total`, `cash`, `upi` and
`credit` for a sale, `repayment` for a payment.

**`result`** holds a read-only answer as data. It is also not described in the schema. It can be:

| `type` | Asked by | Other fields |
|---|---|---|
| `balance` | "What is the balance of Sita?" | `customer`, `balance_paise` |
| `history` | "Show Sita history" | `customer`, `balance_paise`, `total_count`, `transactions` (the latest ones) |
| `summary` | "How much did I sell today?" | `date` and the day's **net** figures |
| `stock` | "How many Maggi are left?" | `query`, `total_count`, `products`, `suggestions` |
| `low_stock` | "Which products are running low?" | `total_count`, `products` |

Business Brain and Memory answers are text only, with `result: null`. `types.ts` (`AssistantResult`)
has the exact fields.

**`step`** is what the assistant is waiting for: `idle`, `collecting`, `identifying`, `verifying`,
`awaiting_confirmation`, `confirming_alias`, `confirming_memory`, `registering`,
`confirming_registration`. Use the fields above to decide what to show, not `step`. The one case where
only `step` helps is `confirming_memory`: a saved-name question with no card, answered by typing yes or
no.

**Taps in the turn list.** A tap is stored as a user turn with fixed English text, such as `[Confirm]`
or `Selected customer #1`. Its `source` is `button` or `selection`, so the app can show its own words.

## Voice

### 36. POST /api/voice/transcriptions

Turns a recording into text. The body is the raw audio (not a form, not JSON); `Content-Type` is the recording's type: webm, ogg, mp4, x-m4a, aac, mpeg or wav. Between 1 KiB and 2 MiB. `language` is an optional hint. 20 a minute per shop by default.

- **Effect:** Checks only; saves nothing.
- **Sign-in:** needed.
- **Confirmation:** **Never send the text to the chat automatically.** Put it in the message box for the shopkeeper to check.
- **Screen:** Home: chat microphone. Used today.
- **Query:** `language`: `en` / `hi` / `te`, optional.
- **Request body:** raw audio.
- **Success:** 200, [TranscriptionOut](#transcriptionout).
- **Specific errors:** 400 `AUDIO_INCOMPLETE`; 413 `AUDIO_TOO_LARGE`; 415 `AUDIO_FORMAT_UNSUPPORTED`; 422 `AUDIO_EMPTY`, `AUDIO_MALFORMED`, `AUDIO_REJECTED`, `NOTHING_HEARD`; 429 `VOICE_RATE_LIMITED`; 503 `VOICE_UNAVAILABLE`.

```http
POST /api/voice/transcriptions?language=en
```

```json
{"text": "Ramesh 500 cash", "language": "en", "language_probability": 0.98}
```

### 37. POST /api/voice/speech

Speaks one stored assistant reply. Send only its `turn_id`. The answer is an MP3 (`audio/mpeg`), not JSON. 30 a minute per shop by default.

- **Effect:** Checks only; saves nothing.
- **Sign-in:** needed.
- **Confirmation:** Do not speak a reply that leaves a preview waiting.
- **Screen:** Home: chat replies. Used today.
- **Request body:** [SpeechIn](#speechin).
- **Success:** 200, MP3 audio.
- **Specific errors:** 404 `TURN_NOT_FOUND`; 422 `NOTHING_TO_SPEAK`, `TURN_NOT_SPEAKABLE`; 429 `VOICE_RATE_LIMITED`; 503 `VOICE_UNAVAILABLE`.

```http
POST /api/voice/speech
{"turn_id": 80}
```

```text
200 (audio/mpeg)
```

## Products

### 38. GET /api/products

Active products with stock, by name. `q` searches names, saved names and SKU. `include_inactive=true` adds deactivated ones. Not paged.

- **Effect:** Reads.
- **Sign-in:** needed.
- **Confirmation:** None.
- **Screen:** Products; product pickers. Used today (purchase form picker only).
- **Query:** `q`: string, at most 100 characters, optional; `include_inactive`: boolean, default `false`, optional.
- **Success:** 200, list of [ProductWithStock](#productwithstock).
- **Specific errors:** none beyond the common ones.

```http
GET /api/products
```

```json
[
 {
  "id": 3,
  "code": "P-0003",
  "name": "Carry bag",
  "sku": null,
  "category": null,
  "unit": "piece",
  "whole_units_only": true,
  "selling_price_paise": null,
  "cost_price_paise": null,
  "track_stock": false,
  "low_stock_threshold_milli": null,
  "is_active": true,
  "aliases": [],
  "created_at": "2026-12-01T05:00:00Z",
  "updated_at": "2026-12-01T05:00:00Z",
  "stock_milli": null,
  "stock_status": "untracked"
 }
]
```

### 39. POST /api/products

Add a product. Opening stock is a separate step.

- **Effect:** Creates.
- **Sign-in:** needed.
- **Confirmation:** No idempotency key: disable the button while saving (a repeated name is refused with 409).
- **Screen:** Products: add. **No UI yet**.
- **Request body:** [ProductCreate](#productcreate).
- **Success:** 201, [ProductWithStock](#productwithstock).
- **Specific errors:** 409 `PRODUCT_NAME_EXISTS`, `PRODUCT_NAME_IS_ALIAS`, `SKU_EXISTS`; 422 `INVALID_SKU`, `PRODUCT_NAME_INVALID_CHARACTERS`, `PRODUCT_NAME_REQUIRED`, `PRODUCT_NAME_TOO_LONG`, `QUANTITY_NOT_WHOLE`.

```http
POST /api/products
{
 "name": "Maggi",
 "unit": "packet",
 "category": "noodles",
 "selling_price_paise": 1400,
 "low_stock_threshold_milli": 10000
}
```

```json
{
 "id": 1,
 "code": "P-0001",
 "name": "Maggi",
 "sku": null,
 "category": "noodles",
 "unit": "packet",
 "whole_units_only": true,
 "selling_price_paise": 1400,
 "cost_price_paise": null,
 "track_stock": true,
 "low_stock_threshold_milli": 10000,
 "is_active": true,
 "aliases": [],
 "created_at": "2026-12-01T05:00:00Z",
 "updated_at": "2026-12-01T05:00:00Z",
 "stock_milli": 0,
 "stock_status": "out"
}
```

### 40. GET /api/products/low-stock

Products that are out, or at or below their low-stock level. Out of stock first.

- **Effect:** Reads.
- **Sign-in:** needed.
- **Confirmation:** None.
- **Screen:** Products; dashboard alert. **No UI yet**.
- **Success:** 200, list of [ProductWithStock](#productwithstock).
- **Specific errors:** none beyond the common ones.

```http
GET /api/products/low-stock
```

```json
[]
```

### 41. GET /api/products/{product_id}

One product with its stock and saved names.

- **Effect:** Reads.
- **Sign-in:** needed.
- **Confirmation:** None.
- **Screen:** Product details. **No UI yet**.
- **Success:** 200, [ProductWithStock](#productwithstock).
- **Specific errors:** 404 `PRODUCT_NOT_FOUND`.

```http
GET /api/products/1
```

```json
{
 "id": 1,
 "code": "P-0001",
 "name": "Maggi",
 "sku": null,
 "category": "noodles",
 "unit": "packet",
 "whole_units_only": true,
 "selling_price_paise": 1500,
 "cost_price_paise": null,
 "track_stock": true,
 "low_stock_threshold_milli": 10000,
 "is_active": true,
 "aliases": [
  {
   "id": 1,
   "alias": "noodles",
   "script": "latin",
   "language": "en",
   "created_at": "2026-12-01T05:00:00Z"
  }
 ],
 "created_at": "2026-12-01T05:00:00Z",
 "updated_at": "2026-12-01T05:00:00Z",
 "stock_milli": 44000,
 "stock_status": "ok"
}
```

### 42. PATCH /api/products/{product_id}

Change a product. Only the fields sent are changed; `null` clears an optional field. There is no delete: send `is_active: false`.

- **Effect:** Updates.
- **Sign-in:** needed.
- **Confirmation:** None.
- **Screen:** Product details. **No UI yet**.
- **Request body:** [ProductUpdate](#productupdate).
- **Success:** 200, [ProductWithStock](#productwithstock).
- **Specific errors:** 404 `PRODUCT_NOT_FOUND`; 409 `PRODUCT_NAME_EXISTS`, `PRODUCT_NAME_IS_ALIAS`, `SKU_EXISTS`; 422 `INVALID_SKU`, `PRODUCT_NAME_INVALID_CHARACTERS`, `PRODUCT_NAME_REQUIRED`, `PRODUCT_NAME_TOO_LONG`, `QUANTITY_NOT_WHOLE`, `STOCK_NOT_WHOLE`, `UNIT_LOCKED`.

```http
PATCH /api/products/1
{"selling_price_paise": 1500}
```

```json
{
 "id": 1,
 "code": "P-0001",
 "name": "Maggi",
 "sku": null,
 "category": "noodles",
 "unit": "packet",
 "whole_units_only": true,
 "selling_price_paise": 1500,
 "cost_price_paise": null,
 "track_stock": true,
 "low_stock_threshold_milli": 10000,
 "is_active": true,
 "aliases": [
  {
   "id": 1,
   "alias": "noodles",
   "script": "latin",
   "language": "en",
   "created_at": "2026-12-01T05:00:00Z"
  }
 ],
 "created_at": "2026-12-01T05:00:00Z",
 "updated_at": "2026-12-01T05:00:00Z",
 "stock_milli": 0,
 "stock_status": "out"
}
```

### 43. POST /api/products/{product_id}/aliases

Save another name for a product ("noodles" for Maggi).

- **Effect:** Creates.
- **Sign-in:** needed.
- **Confirmation:** `confirmed: true`, only after an explicit yes.
- **Screen:** Product details; Memory. **No UI yet**.
- **Request body:** [ProductAliasCreate](#productaliascreate).
- **Success:** 201, [ProductAliasOut](#productaliasout).
- **Specific errors:** 404 `PRODUCT_NOT_FOUND`; 409 `ALIAS_ALREADY_KNOWN`, `ALIAS_IS_PRODUCT_NAME`, `ALIAS_TAKEN`; 422 `ALIAS_RESERVED_WORD`, `PRODUCT_NAME_INVALID_CHARACTERS`, `PRODUCT_NAME_REQUIRED`.

```http
POST /api/products/1/aliases
{"alias": "noodles", "confirmed": true}
```

```json
{"id": 1, "alias": "noodles", "script": "latin", "language": "en", "created_at": "2026-12-01T05:00:00Z"}
```

### 44. DELETE /api/products/{product_id}/aliases/{alias_id}

Remove a saved name.

- **Effect:** Deletes the alias (audited).
- **Sign-in:** needed.
- **Confirmation:** Ask before calling; the API does not.
- **Screen:** Product details; Memory. **No UI yet**.
- **Success:** 204, no body.
- **Specific errors:** 404 `ALIAS_NOT_FOUND`, `PRODUCT_NOT_FOUND`.

```http
DELETE /api/products/1/aliases/1
```

```text
204 (no body)
```

## Inventory

### 45. GET /api/products/{product_id}/movements

Every stock change of one product, newest first, with the stock after each. Not paged.

- **Effect:** Reads.
- **Sign-in:** needed.
- **Confirmation:** None.
- **Screen:** Product details: stock history. **No UI yet**.
- **Success:** 200, [MovementHistoryOut](#movementhistoryout).
- **Specific errors:** 404 `PRODUCT_NOT_FOUND`.

```http
GET /api/products/1/movements
```

```json
{
 "product": {
  "id": 1,
  "code": "P-0001",
  "name": "Maggi",
  "unit": "packet"
 },
 "stock_milli": 44000,
 "movements": [
  {
   "id": 7,
   "product_id": 1,
   "kind": "reversal",
   "quantity_delta_milli": 6000,
   "counted_milli": null,
   "reason": "Wrong customer",
   "reverses_id": 6,
   "reversed_by_id": null,
   "stock_after_milli": 44000,
   "created_at": "2026-12-10T06:00:00Z"
  }
 ]
}
```

### 46. POST /api/inventory/adjustments/preview

Checks opening stock (`kind: "opening"` + `quantity_milli`) or a correction (`kind: "adjustment"` + a reason + **one** of `delta_milli` or `counted_milli`).

- **Effect:** Checks only; saves nothing.
- **Sign-in:** needed.
- **Confirmation:** Step 1 of 2.
- **Screen:** Product details: set or correct stock. **No UI yet**.
- **Request body:** [AdjustmentInput](#adjustmentinput).
- **Success:** 200, [StockPreviewOut](#stockpreviewout).
- **Specific errors:** 404 `PRODUCT_NOT_FOUND`; 409 `OPENING_STOCK_EXISTS`; 422 `ADJUSTMENT_NO_CHANGE`, `ADJUSTMENT_REASON_REQUIRED`, `PRODUCT_INACTIVE`, `QUANTITY_NOT_WHOLE`, `QUANTITY_TOO_LARGE`, `STOCK_NOT_TRACKED`, `STOCK_WOULD_GO_NEGATIVE`.

```http
POST /api/inventory/adjustments/preview
{"product_id": 1, "kind": "opening", "quantity_milli": 50000}
```

```json
{
 "product": {
  "id": 1,
  "code": "P-0001",
  "name": "Maggi",
  "unit": "packet"
 },
 "kind": "opening",
 "delta_milli": 50000,
 "counted_milli": null,
 "stock_before_milli": 0,
 "stock_after_milli": 50000,
 "reason": null,
 "reverses_id": null
}
```

### 47. POST /api/inventory/adjustments

Save opening stock or a correction.

- **Effect:** Creates.
- **Sign-in:** needed.
- **Confirmation:** **Yes.** `confirmed: true` and an `idempotency_key`; call its `/preview` first. Same key and same body again: 200 with `replayed: true`.
- **Screen:** Product details: set or correct stock. **No UI yet**.
- **Request body:** [AdjustmentCommit](#adjustmentcommit).
- **Success:** 200 or 201, [RecordMovementOut](#recordmovementout).
- **Specific errors:** 404 `PRODUCT_NOT_FOUND`; 409 `IDEMPOTENCY_KEY_REUSED`, `OPENING_STOCK_EXISTS`, `WRITE_CONFLICT`; 422 `ADJUSTMENT_NO_CHANGE`, `ADJUSTMENT_REASON_REQUIRED`, `PRODUCT_INACTIVE`, `QUANTITY_NOT_WHOLE`, `QUANTITY_TOO_LARGE`, `STOCK_NOT_TRACKED`, `STOCK_WOULD_GO_NEGATIVE`.

```http
POST /api/inventory/adjustments
{
 "product_id": 1,
 "kind": "adjustment",
 "counted_milli": 48000,
 "reason": "2 packets damaged",
 "confirmed": true,
 "idempotency_key": "example-key-0003"
}
```

```json
{
 "movement": {
  "id": 3,
  "product_id": 1,
  "kind": "adjustment",
  "quantity_delta_milli": -2000,
  "counted_milli": 48000,
  "reason": "2 packets damaged",
  "reverses_id": null,
  "reversed_by_id": null,
  "stock_after_milli": 48000,
  "created_at": "2026-12-01T05:00:00Z"
 },
 "stock_milli": 48000,
 "replayed": false
}
```

### 48. POST /api/inventory/movements/{movement_id}/reversal/preview

Checks undoing an opening or adjustment entry. Sale and purchase movements are undone by reversing the sale or purchase.

- **Effect:** Checks only; saves nothing.
- **Sign-in:** needed.
- **Confirmation:** Step 1 of 2.
- **Screen:** Product details: stock history. **No UI yet**.
- **Request body:** [MovementReversalInput](#movementreversalinput).
- **Success:** 200, [StockPreviewOut](#stockpreviewout).
- **Specific errors:** 404 `MOVEMENT_NOT_FOUND`; 409 `ALREADY_REVERSED`; 422 `MOVEMENT_NOT_REVERSIBLE`, `PRODUCT_INACTIVE`, `QUANTITY_TOO_LARGE`, `REVERSAL_REASON_REQUIRED`, `STOCK_NOT_TRACKED`, `STOCK_WOULD_GO_NEGATIVE`.

```http
POST /api/inventory/movements/3/reversal/preview
{"reason": "Counted wrong"}
```

```json
{
 "product": {
  "id": 1,
  "code": "P-0001",
  "name": "Maggi",
  "unit": "packet"
 },
 "kind": "reversal",
 "delta_milli": 2000,
 "counted_milli": null,
 "stock_before_milli": 48000,
 "stock_after_milli": 50000,
 "reason": "Counted wrong",
 "reverses_id": 3
}
```

### 49. POST /api/inventory/movements/{movement_id}/reversal

Undo an opening or adjustment entry.

- **Effect:** Creates.
- **Sign-in:** needed.
- **Confirmation:** **Yes.** `confirmed: true` and an `idempotency_key`; call its `/preview` first. Same key and same body again: 200 with `replayed: true`.
- **Screen:** Product details: stock history. **No UI yet**.
- **Request body:** [MovementReversalCommit](#movementreversalcommit).
- **Success:** 200 or 201, [RecordMovementOut](#recordmovementout).
- **Specific errors:** 404 `MOVEMENT_NOT_FOUND`; 409 `ALREADY_REVERSED`, `IDEMPOTENCY_KEY_REUSED`, `WRITE_CONFLICT`; 422 `MOVEMENT_NOT_REVERSIBLE`, `PRODUCT_INACTIVE`, `QUANTITY_TOO_LARGE`, `REVERSAL_REASON_REQUIRED`, `STOCK_NOT_TRACKED`, `STOCK_WOULD_GO_NEGATIVE`.

```http
POST /api/inventory/movements/3/reversal
{"reason": "Counted wrong", "confirmed": true, "idempotency_key": "example-key-0004"}
```

```json
{
 "movement": {
  "id": 4,
  "product_id": 1,
  "kind": "reversal",
  "quantity_delta_milli": 2000,
  "counted_milli": null,
  "reason": "Counted wrong",
  "reverses_id": 3,
  "reversed_by_id": null,
  "stock_after_milli": 50000,
  "created_at": "2026-12-01T05:00:00Z"
 },
 "stock_milli": 50000,
 "replayed": false
}
```

## Purchases

### 50. POST /api/purchases/preview

Checks a purchase from a supplier and shows the stock and the amount still to pay. `paid_paise: 0` needs `paid_method: null`; anything more needs `cash` or `upi`.

- **Effect:** Checks only; saves nothing.
- **Sign-in:** needed.
- **Confirmation:** Step 1 of 2.
- **Screen:** Purchases. Used today.
- **Request body:** [PurchaseInput](#purchaseinput).
- **Success:** 200, [PurchasePreviewOut](#purchasepreviewout).
- **Specific errors:** 404 `PRODUCT_NOT_FOUND`; 422 `DUPLICATE_PRODUCT_LINE`, `PAYMENT_METHOD_REQUIRED`, `PAYMENT_METHOD_WITHOUT_PAYMENT`, `PRODUCT_INACTIVE`, `PURCHASE_DATE_IN_FUTURE`, `PURCHASE_PAID_EXCEEDS_TOTAL`, `PURCHASE_TOTAL_MISMATCH`, `QUANTITY_NOT_WHOLE`, `QUANTITY_TOO_LARGE`.

```http
POST /api/purchases/preview
{
 "lines": [
  {
   "product_id": 2,
   "quantity_milli": 10000,
   "line_total_paise": 40000
  }
 ],
 "paid_paise": 15000,
 "paid_method": "upi",
 "supplier_name": "Balaji Traders",
 "purchased_on": null,
 "note": null
}
```

```json
{
 "supplier_name": "Balaji Traders",
 "purchased_on": "2026-12-10",
 "total_paise": 40000,
 "paid_paise": 15000,
 "paid_method": "upi",
 "payment_status": "partial",
 "outstanding_paise": 25000,
 "note": null,
 "lines": [
  {
   "product": {
    "id": 2,
    "code": "P-0002",
    "name": "Sugar",
    "unit": "kg"
   },
   "quantity_milli": 10000,
   "line_total_paise": 40000,
   "track_stock": true,
   "stock_before_milli": 15500,
   "stock_after_milli": 25500
  }
 ]
}
```

### 51. POST /api/purchases

Save a purchase. Tracked stock goes up.

- **Effect:** Creates.
- **Sign-in:** needed.
- **Confirmation:** **Yes.** `confirmed: true` and an `idempotency_key`; call its `/preview` first. Same key and same body again: 200 with `replayed: true`.
- **Screen:** Purchases. Used today.
- **Request body:** [PurchaseCommit](#purchasecommit).
- **Success:** 200 or 201, [PurchaseResultOut (purchases)](#purchaseresultout-purchases).
- **Specific errors:** 404 `PRODUCT_NOT_FOUND`; 409 `IDEMPOTENCY_KEY_REUSED`, `WRITE_CONFLICT`; 422 `DUPLICATE_PRODUCT_LINE`, `PAYMENT_METHOD_REQUIRED`, `PAYMENT_METHOD_WITHOUT_PAYMENT`, `PRODUCT_INACTIVE`, `PURCHASE_DATE_IN_FUTURE`, `PURCHASE_PAID_EXCEEDS_TOTAL`, `PURCHASE_TOTAL_MISMATCH`, `QUANTITY_NOT_WHOLE`, `QUANTITY_TOO_LARGE`.

```http
POST /api/purchases
{
 "lines": [
  {
   "product_id": 2,
   "quantity_milli": 10000,
   "line_total_paise": 40000
  }
 ],
 "paid_paise": 15000,
 "paid_method": "upi",
 "supplier_name": "Balaji Traders",
 "purchased_on": null,
 "note": null,
 "confirmed": true,
 "idempotency_key": "example-key-0011"
}
```

```json
{
 "purchase": {
  "id": 1,
  "kind": "purchase",
  "supplier_name": "Balaji Traders",
  "purchased_on": "2026-12-10",
  "total_paise": 40000,
  "paid_paise": 15000,
  "paid_method": "upi",
  "payment_status": "partial",
  "outstanding_paise": 25000,
  "note": null,
  "reverses_id": null,
  "reversed_by_id": null,
  "reason": null,
  "created_at": "2026-12-10T06:00:00Z",
  "lines": [
   {
    "id": 1,
    "product": {
     "id": 2,
     "code": "P-0002",
     "name": "Sugar",
     "unit": "kg"
    },
    "quantity_milli": 10000,
    "line_total_paise": 40000,
    "movement_id": 8
   }
  ]
 },
 "replayed": false
}
```

### 52. GET /api/purchases

Purchases, newest first. Next page: `before_id`.

- **Effect:** Reads.
- **Sign-in:** needed.
- **Confirmation:** None.
- **Screen:** Purchases. Used today (latest 20).
- **Query:** `limit`: integer, ≥ 1, ≤ 200, default `50`, optional; `before_id`: integer, ≥ 1, optional.
- **Success:** 200, list of [PurchaseOut](#purchaseout).
- **Specific errors:** none beyond the common ones.

```http
GET /api/purchases?limit=1
```

```json
[
 {
  "id": 1,
  "kind": "purchase",
  "supplier_name": "Balaji Traders",
  "purchased_on": "2026-12-10",
  "total_paise": 40000,
  "paid_paise": 15000,
  "paid_method": "upi",
  "payment_status": "partial",
  "outstanding_paise": 25000,
  "note": null,
  "reverses_id": null,
  "reversed_by_id": null,
  "reason": null,
  "created_at": "2026-12-10T06:00:00Z",
  "lines": [
   {
    "id": 1,
    "product": {
     "id": 2,
     "code": "P-0002",
     "name": "Sugar",
     "unit": "kg"
    },
    "quantity_milli": 10000,
    "line_total_paise": 40000,
    "movement_id": 8
   }
  ]
 }
]
```

### 53. GET /api/purchases/{purchase_id}

One purchase with its lines.

- **Effect:** Reads.
- **Sign-in:** needed.
- **Confirmation:** None.
- **Screen:** Purchase details. **No UI yet**.
- **Success:** 200, [PurchaseOut](#purchaseout).
- **Specific errors:** 404 `PURCHASE_NOT_FOUND`.

```http
GET /api/purchases/1
```

```json
{
 "id": 1,
 "kind": "purchase",
 "supplier_name": "Balaji Traders",
 "purchased_on": "2026-12-10",
 "total_paise": 40000,
 "paid_paise": 15000,
 "paid_method": "upi",
 "payment_status": "partial",
 "outstanding_paise": 25000,
 "note": null,
 "reverses_id": null,
 "reversed_by_id": null,
 "reason": null,
 "created_at": "2026-12-10T06:00:00Z",
 "lines": [
  {
   "id": 1,
   "product": {
    "id": 2,
    "code": "P-0002",
    "name": "Sugar",
    "unit": "kg"
   },
   "quantity_milli": 10000,
   "line_total_paise": 40000,
   "movement_id": 8
  }
 ]
}
```

### 54. POST /api/purchases/{purchase_id}/reversal/preview

Shows the stock after the goods are taken back out.

- **Effect:** Checks only; saves nothing.
- **Sign-in:** needed.
- **Confirmation:** Step 1 of 2.
- **Screen:** Purchase details. **No UI yet**.
- **Request body:** [PurchaseReversalInput](#purchasereversalinput).
- **Success:** 200, [PurchaseReversalPreviewOut](#purchasereversalpreviewout).
- **Specific errors:** 404 `PURCHASE_NOT_FOUND`; 409 `ALREADY_REVERSED`; 422 `CANNOT_REVERSE_REVERSAL`, `REVERSAL_REASON_REQUIRED`, `STOCK_WOULD_GO_NEGATIVE`.

```http
POST /api/purchases/1/reversal/preview
{"reason": "Returned"}
```

```json
{
 "original": {
  "id": 1,
  "kind": "purchase",
  "supplier_name": "Balaji Traders",
  "purchased_on": "2026-12-10",
  "total_paise": 40000,
  "paid_paise": 15000,
  "paid_method": "upi",
  "payment_status": "partial",
  "outstanding_paise": 25000,
  "note": null,
  "reverses_id": null,
  "reversed_by_id": null,
  "reason": null,
  "created_at": "2026-12-10T06:00:00Z",
  "lines": [
   {
    "id": 1,
    "product": {
     "id": 2,
     "code": "P-0002",
     "name": "Sugar",
     "unit": "kg"
    },
    "quantity_milli": 10000,
    "line_total_paise": 40000,
    "movement_id": 8
   }
  ]
 },
 "lines": [
  {
   "product": {
    "id": 2,
    "code": "P-0002",
    "name": "Sugar",
    "unit": "kg"
   },
   "quantity_milli": 10000,
   "line_total_paise": 40000,
   "track_stock": true,
   "stock_before_milli": 25500,
   "stock_after_milli": 15500
  }
 ]
}
```

### 55. POST /api/purchases/{purchase_id}/reversal

Undo a purchase by adding a reversal. Refused if the stock would go below zero.

- **Effect:** Creates.
- **Sign-in:** needed.
- **Confirmation:** **Yes.** `confirmed: true` and an `idempotency_key`; call its `/preview` first. Same key and same body again: 200 with `replayed: true`.
- **Screen:** Purchase details. **No UI yet**.
- **Request body:** [PurchaseReversalCommit](#purchasereversalcommit).
- **Success:** 200 or 201, [PurchaseResultOut (purchases)](#purchaseresultout-purchases).
- **Specific errors:** 404 `PURCHASE_NOT_FOUND`; 409 `ALREADY_REVERSED`, `IDEMPOTENCY_KEY_REUSED`, `WRITE_CONFLICT`; 422 `CANNOT_REVERSE_REVERSAL`, `REVERSAL_REASON_REQUIRED`, `STOCK_WOULD_GO_NEGATIVE`.

```http
POST /api/purchases/2/reversal
{"reason": "Entered twice", "confirmed": true, "idempotency_key": "example-key-0013"}
```

```json
{
 "purchase": {
  "id": 3,
  "kind": "reversal",
  "supplier_name": "Balaji Traders",
  "purchased_on": "2026-12-10",
  "total_paise": -40000,
  "paid_paise": 0,
  "paid_method": null,
  "payment_status": "unpaid",
  "outstanding_paise": -40000,
  "note": null,
  "reverses_id": 2,
  "reversed_by_id": null,
  "reason": "Entered twice",
  "created_at": "2026-12-10T06:00:00Z",
  "lines": []
 },
 "replayed": false
}
```

## Expenses

### 56. POST /api/expenses/preview

Checks an expense. Category and `paid_method` are always required.

- **Effect:** Checks only; saves nothing.
- **Sign-in:** needed.
- **Confirmation:** Step 1 of 2.
- **Screen:** Expenses. Used today.
- **Request body:** [ExpenseInput](#expenseinput).
- **Success:** 200, [ExpensePreviewOut](#expensepreviewout).
- **Specific errors:** 422 `EXPENSE_DATE_IN_FUTURE`.

```http
POST /api/expenses/preview
{
 "category": "electricity",
 "amount_paise": 120000,
 "paid_method": "upi",
 "spent_on": null,
 "note": "November bill"
}
```

```json
{
 "category": "electricity",
 "amount_paise": 120000,
 "paid_method": "upi",
 "spent_on": "2026-12-10",
 "note": "November bill"
}
```

### 57. POST /api/expenses

Save an expense.

- **Effect:** Creates.
- **Sign-in:** needed.
- **Confirmation:** **Yes.** `confirmed: true` and an `idempotency_key`; call its `/preview` first. Same key and same body again: 200 with `replayed: true`.
- **Screen:** Expenses. Used today.
- **Request body:** [ExpenseCommit](#expensecommit).
- **Success:** 200 or 201, [ExpenseResultOut (expenses)](#expenseresultout-expenses).
- **Specific errors:** 409 `IDEMPOTENCY_KEY_REUSED`, `WRITE_CONFLICT`; 422 `EXPENSE_DATE_IN_FUTURE`.

```http
POST /api/expenses
{
 "category": "electricity",
 "amount_paise": 120000,
 "paid_method": "upi",
 "spent_on": null,
 "note": "November bill",
 "confirmed": true,
 "idempotency_key": "example-key-0014"
}
```

```json
{
 "expense": {
  "id": 1,
  "kind": "expense",
  "category": "electricity",
  "amount_paise": 120000,
  "paid_method": "upi",
  "spent_on": "2026-12-10",
  "note": "November bill",
  "reverses_id": null,
  "reversed_by_id": null,
  "reason": null,
  "created_at": "2026-12-10T06:00:00Z"
 },
 "replayed": false
}
```

### 58. GET /api/expenses

Expenses, newest first. Next page: `before_id`.

- **Effect:** Reads.
- **Sign-in:** needed.
- **Confirmation:** None.
- **Screen:** Expenses. Used today (latest 20).
- **Query:** `limit`: integer, ≥ 1, ≤ 200, default `50`, optional; `before_id`: integer, ≥ 1, optional.
- **Success:** 200, list of [ExpenseOut](#expenseout).
- **Specific errors:** none beyond the common ones.

```http
GET /api/expenses?limit=1
```

```json
[
 {
  "id": 1,
  "kind": "expense",
  "category": "electricity",
  "amount_paise": 120000,
  "paid_method": "upi",
  "spent_on": "2026-12-10",
  "note": "November bill",
  "reverses_id": null,
  "reversed_by_id": null,
  "reason": null,
  "created_at": "2026-12-10T06:00:00Z"
 }
]
```

### 59. GET /api/expenses/{expense_id}

One expense.

- **Effect:** Reads.
- **Sign-in:** needed.
- **Confirmation:** None.
- **Screen:** Expense details. **No UI yet**.
- **Success:** 200, [ExpenseOut](#expenseout).
- **Specific errors:** 404 `EXPENSE_NOT_FOUND`.

```http
GET /api/expenses/1
```

```json
{
 "id": 1,
 "kind": "expense",
 "category": "electricity",
 "amount_paise": 120000,
 "paid_method": "upi",
 "spent_on": "2026-12-10",
 "note": "November bill",
 "reverses_id": null,
 "reversed_by_id": null,
 "reason": null,
 "created_at": "2026-12-10T06:00:00Z"
}
```

### 60. POST /api/expenses/{expense_id}/reversal/preview

Checks undoing an expense.

- **Effect:** Checks only; saves nothing.
- **Sign-in:** needed.
- **Confirmation:** Step 1 of 2.
- **Screen:** Expense details. **No UI yet**.
- **Request body:** [ExpenseReversalInput](#expensereversalinput).
- **Success:** 200, [ExpenseReversalPreviewOut](#expensereversalpreviewout).
- **Specific errors:** 404 `EXPENSE_NOT_FOUND`; 409 `ALREADY_REVERSED`; 422 `CANNOT_REVERSE_REVERSAL`, `REVERSAL_REASON_REQUIRED`.

```http
POST /api/expenses/1/reversal/preview
{"reason": "Entered twice"}
```

```json
{
 "original": {
  "id": 1,
  "kind": "expense",
  "category": "electricity",
  "amount_paise": 120000,
  "paid_method": "upi",
  "spent_on": "2026-12-10",
  "note": "November bill",
  "reverses_id": null,
  "reversed_by_id": null,
  "reason": null,
  "created_at": "2026-12-10T06:00:00Z"
 },
 "reason": "Entered twice"
}
```

### 61. POST /api/expenses/{expense_id}/reversal

Undo an expense by adding a reversal.

- **Effect:** Creates.
- **Sign-in:** needed.
- **Confirmation:** **Yes.** `confirmed: true` and an `idempotency_key`; call its `/preview` first. Same key and same body again: 200 with `replayed: true`.
- **Screen:** Expense details. **No UI yet**.
- **Request body:** [ExpenseReversalCommit](#expensereversalcommit).
- **Success:** 200 or 201, [ExpenseResultOut (expenses)](#expenseresultout-expenses).
- **Specific errors:** 404 `EXPENSE_NOT_FOUND`; 409 `ALREADY_REVERSED`, `IDEMPOTENCY_KEY_REUSED`, `WRITE_CONFLICT`; 422 `CANNOT_REVERSE_REVERSAL`, `REVERSAL_REASON_REQUIRED`.

```http
POST /api/expenses/2/reversal
{"reason": "Entered twice", "confirmed": true, "idempotency_key": "example-key-0016"}
```

```json
{
 "expense": {
  "id": 3,
  "kind": "reversal",
  "category": "electricity",
  "amount_paise": -500,
  "paid_method": "upi",
  "spent_on": "2026-12-10",
  "note": null,
  "reverses_id": 2,
  "reversed_by_id": null,
  "reason": "Entered twice",
  "created_at": "2026-12-10T06:00:00Z"
 },
 "replayed": false
}
```

## SmartStock

### 62. GET /api/smartstock/overview

Every active, stock-tracked product: stock status, average daily sales, when it may run out, how much to reorder. Last 30 business days; at least 7 days of history are needed for an estimate.

- **Effect:** Reads.
- **Sign-in:** needed.
- **Confirmation:** None.
- **Screen:** SmartStock. **No UI yet**.
- **Success:** 200, [OverviewOut](#overviewout).
- **Specific errors:** none beyond the common ones.

```http
GET /api/smartstock/overview
```

```json
{
 "as_of": "2026-12-10",
 "timezone": "Asia/Kolkata",
 "lookback_days": 30,
 "min_history_days": 7,
 "summary": {
  "tracked_products": 2,
  "low_stock": 0,
  "out_of_stock": 0,
  "no_threshold": 0,
  "with_stockout_estimate": 1,
  "reorder_recommended": 0
 },
 "empty_state": null,
 "products": [
  {
   "product_id": 1,
   "code": "P-0001",
   "name": "Maggi",
   "unit": "packet",
   "stock_milli": 44000,
   "low_stock_threshold_milli": 10000,
   "stock_status": "above_threshold",
   "sales": {
    "window_start": "2026-11-11",
    "window_end": "2026-12-10",
    "first_stock_date": "2026-12-01",
    "days_observed": 10,
    "units_sold_milli": 6000,
    "average_daily_sales_milli": 600,
    "history": "sufficient"
   },
   "stockout": {
    "state": "estimated",
    "days_remaining": 73,
    "estimated_date": "2027-02-21",
    "is_estimate": true,
    "explanation": "Estimate: 44 packet in stock and 6 packet sold in 10 day(s) (about 0.6 packet a day) last about 73 more day(s). Based on past sales only; not a guarantee."
   },
   "reorder": {
    "state": "not_needed",
    "quantity_milli": 0,
    "explanation": "Stock of 44 packet is above the low-stock threshold of 10 packet."
   }
  }
 ],
 "notes": [
  "Read-only: SmartStock never records a sale or purchase and never changes stock."
 ]
}
```

### 63. GET /api/smartstock/products/{product_id}

The same entry for one product. Show `explanation`: every estimate is only an estimate.

- **Effect:** Reads.
- **Sign-in:** needed.
- **Confirmation:** None.
- **Screen:** SmartStock; product details. **No UI yet**.
- **Success:** 200, [ProductIntelOut](#productintelout).
- **Specific errors:** 404 `PRODUCT_NOT_FOUND`; 409 `SMARTSTOCK_NOT_ELIGIBLE`.

```http
GET /api/smartstock/products/1
```

```json
{
 "product_id": 1,
 "code": "P-0001",
 "name": "Maggi",
 "unit": "packet",
 "stock_milli": 44000,
 "low_stock_threshold_milli": 10000,
 "stock_status": "above_threshold",
 "sales": {
  "window_start": "2026-11-11",
  "window_end": "2026-12-10",
  "first_stock_date": "2026-12-01",
  "days_observed": 10,
  "units_sold_milli": 6000,
  "average_daily_sales_milli": 600,
  "history": "sufficient"
 },
 "stockout": {
  "state": "estimated",
  "days_remaining": 73,
  "estimated_date": "2027-02-21",
  "is_estimate": true,
  "explanation": "Estimate: 44 packet in stock and 6 packet sold in 10 day(s) (about 0.6 packet a day) last about 73 more day(s). Based on past sales only; not a guarantee."
 },
 "reorder": {
  "state": "not_needed",
  "quantity_milli": 0,
  "explanation": "Stock of 44 packet is above the low-stock threshold of 10 packet."
 }
}
```

## Business Brain

### 64. GET /api/business-brain/summary

Sales, money in and out, best sellers, udhaar and whether profit is available, for one `day` or the `week` (Monday to Sunday, ending today at the latest) around `date`.

- **Effect:** Reads.
- **Sign-in:** needed.
- **Confirmation:** None.
- **Screen:** Business Brain. **No UI yet**.
- **Query:** `period`: `day` / `week`, default `"day"`, optional; `date`: date (`YYYY-MM-DD`), optional.
- **Success:** 200, [SummaryOut (business_brain)](#summaryout-business_brain).
- **Specific errors:** 422 `BRAIN_DATE_IN_FUTURE`.

```http
GET /api/business-brain/summary?period=week
```

```json
{
 "period": {
  "kind": "week",
  "from": "2026-12-07",
  "to": "2026-12-10",
  "days": 4,
  "timezone": "Asia/Kolkata"
 },
 "sales": {
  "gross_sales_paise": 23000,
  "reversed_sales_paise": 9000,
  "net_sales_paise": 14000,
  "net_cash_sales_paise": 9000,
  "net_upi_sales_paise": 2000,
  "net_credit_given_paise": 3000,
  "sale_count": 3,
  "reversal_count": 1,
  "net_repayments_paise": 1000,
  "per_day": [
   {
    "date": "2026-12-07",
    "net_sales_paise": 0,
    "sale_count": 0
   }
  ],
  "source": "reports.daily_summary for each business day",
  "basis": "Net sales = sales recorded − reversals recorded in the period (same as the daily report); cash, UPI and udhaar parts are shown separately; udhaar is not money collected."
 },
 "money": {
  "cash_collected_paise": 9000,
  "upi_collected_paise": 3000,
  "total_collected_paise": 12000,
  "credit_given_paise": 3000,
  "cash_expenses_paise": 0,
  "upi_expenses_paise": 120000,
  "total_expenses_paise": 120000,
  "expense_count": 1,
  "expenses_by_category": {
   "rent": 0,
   "electricity": 120000,
   "salary": 0,
   "transport": 0,
   "maintenance": 0,
   "supplies": 0,
   "other": 0
  },
  "cash_paid_to_suppliers_paise": 0,
  "upi_paid_to_suppliers_paise": 15000,
  "total_paid_to_suppliers_paise": 15000,
  "purchases_total_paise": 40000,
  "purchase_count": 1,
  "net_cash_movement_paise": 9000,
  "net_upi_movement_paise": -132000,
  "net_total_movement_paise": -123000,
  "source": "reports.finances (GET /api/reports/finances)",
  "basis": "Recorded net movement = collected − expenses − paid to suppliers at purchase time. It is a recorded movement, not cash in hand; opening cash and unrecorded money are unknown."
 },
 "best_sellers": {
  "ranked_by": "sales_value",
  "items": [
   {
    "rank": 1,
    "tied": false,
    "product_id": 1,
    "code": "P-0001",
    "name": "Maggi",
    "unit": "packet",
    "quantity_milli": 6000,
    "sales_paise": 9000,
    "sale_count": 1
   }
  ],
  "total_products": 1,
  "sales_with_product_lines": 1,
  "sales_without_product_lines": 1,
  "source": "sale_lines of confirmed, un-reversed ledger sales recorded in the period",
  "basis": "Ranked by the value of each product's sale lines (quantities in different units are not comparable); equal values share a rank. Sales recorded without product lines cannot be attributed to a product and are only counted."
 },
 "outstanding": {
  "total_paise": 2000,
  "customers_with_outstanding": 1,
  "top": [
   {
    "customer": {
     "id": 1,
     "code": "C-0001",
     "full_name": "Ramesh Kumar",
     "mobile": "9876543210"
    },
    "balance_paise": 2000
   }
  ],
  "source": "customer ledger balances (GET /api/reports/outstanding)",
  "basis": "Each customer's balance is the sum of their ledger rows right now (sales on udhaar − repayments, reversals included); advances are not counted as money owed."
 },
 "profit": {
  "available": false,
  "profit_paise": null,
  "reasons": [
   {
    "code": "no_costing_method",
    "count": null,
    "message": "No cost-of-goods method (for example FIFO or average cost) has been approved, so the cost of the goods sold is not known."
   }
  ],
  "basis": "Profit = sales − cost of the goods sold − expenses. The cost of the goods sold is not recorded reliably, so profit is not calculated. Purchases are stock bought, not the cost of goods sold, and are never used in its place."
 },
 "notes": [
  "Read-only: Business Brain never records a sale, payment, expense, purchase or stock movement."
 ]
}
```

### 65. GET /api/business-brain/best-sellers

Products ranked by sales value between `from` and `to` (default: today). Sales saved without products are only counted.

- **Effect:** Reads.
- **Sign-in:** needed.
- **Confirmation:** None.
- **Screen:** Business Brain. **No UI yet**.
- **Query:** `from`: date (`YYYY-MM-DD`), optional; `to`: date (`YYYY-MM-DD`), optional; `limit`: integer, ≥ 1, ≤ 50, default `10`, optional.
- **Success:** 200, [BestSellersReportOut](#bestsellersreportout).
- **Specific errors:** 422 `BRAIN_DATE_IN_FUTURE`, `REPORT_RANGE_INVALID`, `REPORT_RANGE_TOO_LONG`.

```http
GET /api/business-brain/best-sellers?from=2026-12-01&to=2026-12-10&limit=5
```

```json
{
 "ranked_by": "sales_value",
 "items": [
  {
   "rank": 1,
   "tied": false,
   "product_id": 1,
   "code": "P-0001",
   "name": "Maggi",
   "unit": "packet",
   "quantity_milli": 6000,
   "sales_paise": 9000,
   "sale_count": 1
  }
 ],
 "total_products": 1,
 "sales_with_product_lines": 1,
 "sales_without_product_lines": 1,
 "source": "sale_lines of confirmed, un-reversed ledger sales recorded in the period",
 "basis": "Ranked by the value of each product's sale lines (quantities in different units are not comparable); equal values share a rank. Sales recorded without product lines cannot be attributed to a product and are only counted.",
 "period": {
  "kind": "range",
  "from": "2026-12-01",
  "to": "2026-12-10",
  "days": 10,
  "timezone": "Asia/Kolkata"
 }
}
```

## Memory

### 66. GET /api/memory

Every saved product name and customer spelling of the shop. Remove one with the matching alias DELETE.

- **Effect:** Reads.
- **Sign-in:** needed.
- **Confirmation:** None.
- **Screen:** Memory. **No UI yet**.
- **Success:** 200, [MemoryOut](#memoryout).
- **Specific errors:** none beyond the common ones.

```http
GET /api/memory
```

```json
{
 "products": [
  {
   "alias_id": 1,
   "alias": "noodles",
   "language": "en",
   "product": {
    "id": 1,
    "code": "P-0001",
    "name": "Maggi",
    "is_active": true
   }
  }
 ],
 "customers": [
  {
   "alias_id": 1,
   "alias": "రమేష్",
   "name_part": "first",
   "language": "te",
   "customer": {
    "id": 1,
    "code": "C-0001",
    "full_name": "Ramesh Kumar",
    "is_active": true
   }
  }
 ]
}
```

## Audit

### 67. GET /api/audit-events

What was changed, by whom and when, newest first. `entity_type` and `entity_id` filter; next page: `before_id`. `action`, `before` and `after` are technical records, not text for the shopkeeper.

- **Effect:** Reads.
- **Sign-in:** needed.
- **Confirmation:** None.
- **Screen:** Activity log (optional). **No UI yet**.
- **Query:** `entity_type`: string, at most 32 characters, optional; `entity_id`: integer, optional; `before_id`: integer, optional; `limit`: integer, ≥ 1, ≤ 200, default `50`, optional.
- **Success:** 200, list of [AuditEventOut](#auditeventout).
- **Specific errors:** none beyond the common ones.

```http
GET /api/audit-events?limit=3
```

```json
[
 {
  "id": 31,
  "actor_user_id": 1,
  "action": "expense.reversed",
  "entity_type": "expense",
  "entity_id": 2,
  "before": null,
  "after": {
   "reversal_id": 3,
   "reason": "Entered twice"
  },
  "created_at": "2026-12-10T06:00:00Z"
 }
]
```

## Request bodies

A field that is not listed is refused with 422 `VALIDATION_ERROR`.

### AdjustmentCommit

| Field | Type | Required | Limits / notes |
|---|---|---|---|
| `confirmed` | boolean | yes |  |
| `idempotency_key` | string | yes | at least 8 characters, at most 64 characters, pattern `^[A-Za-z0-9_-]+$` |
| `product_id` | integer | yes |  |
| `kind` | `opening` / `adjustment` | yes |  |
| `quantity_milli` | integer or null | no | > 0.0, ≤ 1000000000.0 |
| `delta_milli` | integer or null | no | ≥ -1000000000.0, ≤ 1000000000.0 |
| `counted_milli` | integer or null | no | ≥ 0.0, ≤ 1000000000.0 |
| `reason` | string or null | no | at most 200 characters |

### AdjustmentInput

| Field | Type | Required | Limits / notes |
|---|---|---|---|
| `product_id` | integer | yes |  |
| `kind` | `opening` / `adjustment` | yes |  |
| `quantity_milli` | integer or null | no | > 0.0, ≤ 1000000000.0 |
| `delta_milli` | integer or null | no | ≥ -1000000000.0, ≤ 1000000000.0 |
| `counted_milli` | integer or null | no | ≥ 0.0, ≤ 1000000000.0 |
| `reason` | string or null | no | at most 200 characters |

### AliasCreate

| Field | Type | Required | Limits / notes |
|---|---|---|---|
| `name_part` | `first` / `last` | yes |  |
| `alias` | string | yes | at most 100 characters |
| `confirmed` | boolean | yes |  |

### CustomerCreate

| Field | Type | Required | Limits / notes |
|---|---|---|---|
| `first_name` | string | yes | at most 100 characters |
| `last_name` | string | yes | at most 100 characters |
| `mobile` | string or null | no | at most 20 characters |
| `native_first_name` | string or null | no | at most 100 characters |
| `native_last_name` | string or null | no | at most 100 characters |
| `transliteration_confirmed` | boolean | no | default `false` |

### CustomerUpdate

| Field | Type | Required | Limits / notes |
|---|---|---|---|
| `first_name` | string or null | no | at most 100 characters |
| `last_name` | string or null | no | at most 100 characters |
| `mobile` | string or null | no | at most 20 characters |
| `keep_previous_name_as_alias` | boolean | no | default `false` |

### ExpenseCommit

| Field | Type | Required | Limits / notes |
|---|---|---|---|
| `confirmed` | boolean | yes |  |
| `idempotency_key` | string | yes | at least 8 characters, at most 64 characters, pattern `^[A-Za-z0-9_-]+$` |
| `category` | `rent` / `electricity` / `salary` / `transport` / `maintenance` / `supplies` / `other` | yes |  |
| `amount_paise` | integer | yes | > 0.0, ≤ 1000000000.0 |
| `paid_method` | `cash` / `upi` | yes |  |
| `spent_on` | date (`YYYY-MM-DD`) or null | no |  |
| `note` | string or null | no | at most 200 characters |

### ExpenseInput

| Field | Type | Required | Limits / notes |
|---|---|---|---|
| `category` | `rent` / `electricity` / `salary` / `transport` / `maintenance` / `supplies` / `other` | yes |  |
| `amount_paise` | integer | yes | > 0.0, ≤ 1000000000.0 |
| `paid_method` | `cash` / `upi` | yes |  |
| `spent_on` | date (`YYYY-MM-DD`) or null | no |  |
| `note` | string or null | no | at most 200 characters |

### ExpenseReversalCommit

| Field | Type | Required | Limits / notes |
|---|---|---|---|
| `confirmed` | boolean | yes |  |
| `idempotency_key` | string | yes | at least 8 characters, at most 64 characters, pattern `^[A-Za-z0-9_-]+$` |
| `reason` | string | yes | at most 200 characters |

### ExpenseReversalInput

| Field | Type | Required | Limits / notes |
|---|---|---|---|
| `reason` | string | yes | at most 200 characters |

### IdentifyRequest

| Field | Type | Required | Limits / notes |
|---|---|---|---|
| `first_name` | string | yes | at most 100 characters |
| `last_name` | string or null | no | at most 100 characters |
| `mobile` | string or null | no | at most 20 characters |

### LineIn

| Field | Type | Required | Limits / notes |
|---|---|---|---|
| `product_id` | integer | yes |  |
| `quantity_milli` | integer | yes | > 0.0, ≤ 1000000000.0 |
| `line_total_paise` | integer | yes | > 0.0, ≤ 1000000000.0 |

### LoginIn

| Field | Type | Required | Limits / notes |
|---|---|---|---|
| `username` | string | yes |  |
| `password` | string | yes |  |

### MessageIn

| Field | Type | Required | Limits / notes |
|---|---|---|---|
| `text` | string or null | no | at most 500 characters |
| `selection` | [SelectionIn](#selectionin) or null | no |  |
| `language_override` | `en` / `hi` / `te` or null | no |  |

### MovementReversalCommit

| Field | Type | Required | Limits / notes |
|---|---|---|---|
| `confirmed` | boolean | yes |  |
| `idempotency_key` | string | yes | at least 8 characters, at most 64 characters, pattern `^[A-Za-z0-9_-]+$` |
| `reason` | string | yes | at most 200 characters |

### MovementReversalInput

| Field | Type | Required | Limits / notes |
|---|---|---|---|
| `reason` | string | yes | at most 200 characters |

### ProductAliasCreate

| Field | Type | Required | Limits / notes |
|---|---|---|---|
| `alias` | string | yes | at most 200 characters |
| `confirmed` | boolean | yes |  |

### ProductCreate

| Field | Type | Required | Limits / notes |
|---|---|---|---|
| `name` | string | yes | at most 200 characters |
| `sku` | string or null | no | at most 64 characters |
| `category` | string or null | no | at most 40 characters |
| `unit` | `piece` / `packet` / `kg` / `g` / `litre` / `ml` / `dozen` / `bag` / `bottle` / `box` | yes |  |
| `whole_units_only` | boolean or null | no |  |
| `selling_price_paise` | integer or null | no | ≥ 0.0, ≤ 1000000000.0 |
| `cost_price_paise` | integer or null | no | ≥ 0.0, ≤ 1000000000.0 |
| `track_stock` | boolean | no | default `true` |
| `low_stock_threshold_milli` | integer or null | no | ≥ 0.0, ≤ 1000000000.0 |

### ProductUpdate

| Field | Type | Required | Limits / notes |
|---|---|---|---|
| `name` | string or null | no | at most 200 characters |
| `sku` | string or null | no | at most 64 characters |
| `category` | string or null | no | at most 40 characters |
| `unit` | `piece` / `packet` / `kg` / `g` / `litre` / `ml` / `dozen` / `bag` / `bottle` / `box` or null | no |  |
| `whole_units_only` | boolean or null | no |  |
| `selling_price_paise` | integer or null | no | ≥ 0.0, ≤ 1000000000.0 |
| `cost_price_paise` | integer or null | no | ≥ 0.0, ≤ 1000000000.0 |
| `track_stock` | boolean or null | no |  |
| `low_stock_threshold_milli` | integer or null | no | ≥ 0.0, ≤ 1000000000.0 |
| `is_active` | boolean or null | no |  |

### PurchaseCommit

| Field | Type | Required | Limits / notes |
|---|---|---|---|
| `confirmed` | boolean | yes |  |
| `idempotency_key` | string | yes | at least 8 characters, at most 64 characters, pattern `^[A-Za-z0-9_-]+$` |
| `lines` | list of [LineIn](#linein) | yes | at least 1, at most 50 |
| `total_paise` | integer or null | no | > 0.0, ≤ 1000000000.0 |
| `paid_paise` | integer | yes | ≥ 0.0, ≤ 1000000000.0 |
| `paid_method` | `cash` / `upi` or null | no |  |
| `supplier_name` | string or null | no | at most 80 characters |
| `purchased_on` | date (`YYYY-MM-DD`) or null | no |  |
| `note` | string or null | no | at most 200 characters |

### PurchaseInput

| Field | Type | Required | Limits / notes |
|---|---|---|---|
| `lines` | list of [LineIn](#linein) | yes | at least 1, at most 50 |
| `total_paise` | integer or null | no | > 0.0, ≤ 1000000000.0 |
| `paid_paise` | integer | yes | ≥ 0.0, ≤ 1000000000.0 |
| `paid_method` | `cash` / `upi` or null | no |  |
| `supplier_name` | string or null | no | at most 80 characters |
| `purchased_on` | date (`YYYY-MM-DD`) or null | no |  |
| `note` | string or null | no | at most 200 characters |

### PurchaseReversalCommit

| Field | Type | Required | Limits / notes |
|---|---|---|---|
| `confirmed` | boolean | yes |  |
| `idempotency_key` | string | yes | at least 8 characters, at most 64 characters, pattern `^[A-Za-z0-9_-]+$` |
| `reason` | string | yes | at most 200 characters |

### PurchaseReversalInput

| Field | Type | Required | Limits / notes |
|---|---|---|---|
| `reason` | string | yes | at most 200 characters |

### RepaymentCommit

| Field | Type | Required | Limits / notes |
|---|---|---|---|
| `confirmed` | boolean | yes |  |
| `idempotency_key` | string | yes | at least 8 characters, at most 64 characters, pattern `^[A-Za-z0-9_-]+$` |
| `customer_id` | integer | yes |  |
| `amount_paise` | integer | yes | > 0.0, ≤ 1000000000.0 |
| `method` | `cash` / `upi` | yes |  |
| `note` | string or null | no | at most 200 characters |
| `identity_confirmed` | boolean | no | default `false` |

### RepaymentInput

| Field | Type | Required | Limits / notes |
|---|---|---|---|
| `customer_id` | integer | yes |  |
| `amount_paise` | integer | yes | > 0.0, ≤ 1000000000.0 |
| `method` | `cash` / `upi` | yes |  |
| `note` | string or null | no | at most 200 characters |
| `identity_confirmed` | boolean | no | default `false` |

### ReversalCommit

| Field | Type | Required | Limits / notes |
|---|---|---|---|
| `confirmed` | boolean | yes |  |
| `idempotency_key` | string | yes | at least 8 characters, at most 64 characters, pattern `^[A-Za-z0-9_-]+$` |
| `reason` | string | yes | at most 200 characters |

### ReversalInput

| Field | Type | Required | Limits / notes |
|---|---|---|---|
| `reason` | string | yes | at most 200 characters |

### SaleCommit

| Field | Type | Required | Limits / notes |
|---|---|---|---|
| `confirmed` | boolean | yes |  |
| `idempotency_key` | string | yes | at least 8 characters, at most 64 characters, pattern `^[A-Za-z0-9_-]+$` |
| `customer_id` | integer or null | no |  |
| `total_paise` | integer | yes | ≥ 0.0, ≤ 1000000000.0 |
| `cash_paise` | integer | yes | ≥ 0.0, ≤ 1000000000.0 |
| `upi_paise` | integer | no | ≥ 0.0, ≤ 1000000000.0; default `0` |
| `credit_paise` | integer or null | no | ≥ 0.0, ≤ 1000000000.0 |
| `note` | string or null | no | at most 200 characters |
| `identity_confirmed` | boolean | no | default `false` |
| `lines` | list of [SaleLineIn](#salelinein) or null | no | at least 1, at most 50 |

### SaleInput

| Field | Type | Required | Limits / notes |
|---|---|---|---|
| `customer_id` | integer or null | no |  |
| `total_paise` | integer | yes | ≥ 0.0, ≤ 1000000000.0 |
| `cash_paise` | integer | yes | ≥ 0.0, ≤ 1000000000.0 |
| `upi_paise` | integer | no | ≥ 0.0, ≤ 1000000000.0; default `0` |
| `credit_paise` | integer or null | no | ≥ 0.0, ≤ 1000000000.0 |
| `note` | string or null | no | at most 200 characters |
| `identity_confirmed` | boolean | no | default `false` |
| `lines` | list of [SaleLineIn](#salelinein) or null | no | at least 1, at most 50 |

### SaleLineIn

| Field | Type | Required | Limits / notes |
|---|---|---|---|
| `product_id` | integer | yes |  |
| `quantity_milli` | integer | yes | > 0.0, ≤ 1000000000.0 |
| `line_total_paise` | integer | yes | > 0.0, ≤ 1000000000.0 |

### SelectionIn

| Field | Type | Required | Limits / notes |
|---|---|---|---|
| `offer_id` | string | yes | at least 1 characters, at most 64 characters |
| `type` | `candidate` / `suggestion` / `verify_namesake` / `remember_alias` / `confirm_registration` / `decline` | yes |  |
| `customer_id` | integer or null | no |  |

### SpeechIn

| Field | Type | Required | Limits / notes |
|---|---|---|---|
| `turn_id` | integer | yes | > 0.0 |

### TransliterateRequest

| Field | Type | Required | Limits / notes |
|---|---|---|---|
| `first_name` | string | yes | at most 100 characters |
| `last_name` | string | no | at most 100 characters; default `""` |

## Response types

Every field is always present (its value may be `null`) unless it says "left out when empty".

### AliasOut

| Field | Type | Notes |
|---|---|---|
| `id` | integer |  |
| `name_part` | `first` / `last` |  |
| `alias` | string |  |
| `normalized` | string |  |
| `script` | string |  |
| `language` | string or null |  |
| `verified_at` | time (UTC, ends in `Z`) |  |

### AliasProposalOut

| Field | Type | Notes |
|---|---|---|
| `name_part` | `first` / `last` |  |
| `alias` | string |  |

### AssistantReply

| Field | Type | Notes |
|---|---|---|
| `conversation` | [ConversationOut](#conversationout) |  |
| `transaction` | [TransactionOut](#transactionout) or null |  |
| `customer_balance_paise` | integer or null |  |
| `replayed` | boolean |  |
| `result` | object or null |  |
| `purchase_result` | [PurchaseResultOut (assistant)](#purchaseresultout-assistant) or null | **left out when empty** |
| `expense_result` | [ExpenseResultOut (assistant)](#expenseresultout-assistant) or null | **left out when empty** |

### AuditEventOut

| Field | Type | Notes |
|---|---|---|
| `id` | integer |  |
| `actor_user_id` | integer or null |  |
| `action` | string |  |
| `entity_type` | string |  |
| `entity_id` | integer or null |  |
| `before` | object or null |  |
| `after` | object or null |  |
| `created_at` | time (UTC, ends in `Z`) |  |

### BestSellerOut

| Field | Type | Notes |
|---|---|---|
| `rank` | integer |  |
| `tied` | boolean |  |
| `product_id` | integer |  |
| `code` | string |  |
| `name` | string |  |
| `unit` | string |  |
| `quantity_milli` | integer |  |
| `sales_paise` | integer |  |
| `sale_count` | integer |  |

### BestSellersOut

| Field | Type | Notes |
|---|---|---|
| `ranked_by` | `"sales_value"` |  |
| `items` | list of [BestSellerOut](#bestsellerout) |  |
| `total_products` | integer |  |
| `sales_with_product_lines` | integer |  |
| `sales_without_product_lines` | integer |  |
| `source` | string |  |
| `basis` | string |  |

### BestSellersReportOut

| Field | Type | Notes |
|---|---|---|
| `ranked_by` | `"sales_value"` |  |
| `items` | list of [BestSellerOut](#bestsellerout) |  |
| `total_products` | integer |  |
| `sales_with_product_lines` | integer |  |
| `sales_without_product_lines` | integer |  |
| `source` | string |  |
| `basis` | string |  |
| `period` | [PeriodOut](#periodout) |  |

### CapabilitiesResponse

| Field | Type | Notes |
|---|---|---|
| `languages` | list of [LanguageInfo](#languageinfo) |  |
| `default_language` | string |  |
| `typed_input` | boolean |  |
| `providers` | list of [ProviderInfo](#providerinfo) |  |

### ConversationOut

| Field | Type | Notes |
|---|---|---|
| `id` | integer |  |
| `language` | string |  |
| `step` | string |  |
| `state_version` | integer |  |
| `turns` | list of [TurnOut](#turnout) |  |
| `pending_action` | [PendingActionOut](#pendingactionout) or null |  |
| `offer` | [OfferOut](#offerout) or null |  |
| `proposal` | [ProposalOut](#proposalout) or null |  |
| `pending_purchase` | [PendingPurchaseOut](#pendingpurchaseout) or null | **left out when empty** |
| `pending_expense` | [PendingExpenseOut](#pendingexpenseout) or null | **left out when empty** |

### CustomerBrief

| Field | Type | Notes |
|---|---|---|
| `id` | integer |  |
| `code` | string |  |
| `full_name` | string |  |
| `mobile` | string or null |  |

### CustomerLedgerOut

| Field | Type | Notes |
|---|---|---|
| `customer` | [CustomerBrief](#customerbrief) |  |
| `balance_paise` | integer |  |
| `entries` | list of [LedgerEntryOut](#ledgerentryout) |  |

### CustomerMemoryOut

| Field | Type | Notes |
|---|---|---|
| `alias_id` | integer |  |
| `alias` | string |  |
| `name_part` | `first` / `last` |  |
| `language` | string or null |  |
| `customer` | [MemoryCustomer](#memorycustomer) |  |

### CustomerOut

| Field | Type | Notes |
|---|---|---|
| `id` | integer |  |
| `code` | string |  |
| `first_name` | string |  |
| `last_name` | string |  |
| `full_name` | string |  |
| `mobile` | string or null |  |
| `is_active` | boolean |  |
| `created_at` | time (UTC, ends in `Z`) |  |
| `aliases` | list of [AliasOut](#aliasout) |  |
| `name_needs_review` | boolean |  |

### CustomerWithBalance

| Field | Type | Notes |
|---|---|---|
| `id` | integer |  |
| `code` | string |  |
| `first_name` | string |  |
| `last_name` | string |  |
| `full_name` | string |  |
| `mobile` | string or null |  |
| `is_active` | boolean |  |
| `created_at` | time (UTC, ends in `Z`) |  |
| `aliases` | list of [AliasOut](#aliasout) |  |
| `name_needs_review` | boolean |  |
| `balance_paise` | integer |  |

### DailySummaryOut

| Field | Type | Notes |
|---|---|---|
| `date` | date (`YYYY-MM-DD`) |  |
| `timezone` | string |  |
| `total_sales_paise` | integer | Gross sales recorded that day. |
| `cash_sales_paise` | integer | Cash part of the day's gross sales. |
| `upi_sales_paise` | integer | UPI part of the day's gross sales (declared, not verified). |
| `credit_given_paise` | integer | Credit (udhaar) part of the day's gross sales. |
| `sale_count` | integer |  |
| `repayments_paise` | integer | Gross customer repayments recorded that day. |
| `cash_repayments_paise` | integer | Gross repayments received in cash. |
| `upi_repayments_paise` | integer | Gross repayments received by UPI (declared, not verified). |
| `repayment_count` | integer |  |
| `reversal_count` | integer |  |
| `reversed_sales_paise` | integer | Sales undone by reversals recorded that day. |
| `reversed_cash_sales_paise` | integer |  |
| `reversed_upi_sales_paise` | integer |  |
| `reversed_credit_paise` | integer |  |
| `reversed_repayments_paise` | integer | Repayments undone by reversals recorded that day. |
| `reversed_cash_repayments_paise` | integer |  |
| `reversed_upi_repayments_paise` | integer |  |
| `net_sales_paise` | integer | total_sales_paise − reversed_sales_paise. |
| `net_cash_sales_paise` | integer |  |
| `net_upi_sales_paise` | integer |  |
| `net_credit_given_paise` | integer |  |
| `net_repayments_paise` | integer |  |
| `net_cash_repayments_paise` | integer |  |
| `net_upi_repayments_paise` | integer |  |
| `cash_collected_paise` | integer | Net cash sales plus net cash repayments. Cash only. This is not cash in hand. |
| `upi_collected_paise` | integer | Net UPI sales plus net UPI repayments, as declared by the shopkeeper (not verified). |
| `total_collected_paise` | integer | cash_collected_paise + upi_collected_paise. Credit (udhaar) is not collected money. |
| `outstanding_end_of_day_paise` | integer | Total customer credit owed at the end of the day. |
| `current_outstanding_paise` | integer | Total customer credit owed right now. |
| `customers_with_outstanding` | integer | Customers who owe money right now. |

### DatabaseHealth

| Field | Type | Notes |
|---|---|---|
| `ok` | boolean |  |
| `revision` | string or null |  |
| `head_revision` | string or null |  |
| `migrations_current` | boolean |  |
| `error` | string or null |  |

### DaySalesOut

| Field | Type | Notes |
|---|---|---|
| `date` | date (`YYYY-MM-DD`) |  |
| `net_sales_paise` | integer |  |
| `sale_count` | integer |  |

### ErrorBody

| Field | Type | Notes |
|---|---|---|
| `code` | string | Stable code, for example VALIDATION_ERROR or CUSTOMER_NOT_FOUND. |
| `message` | string | Plain English text for developers; the UI maps the code instead. |
| `details` | object | Depends on the code. For VALIDATION_ERROR: `errors`, a list of {loc, type, msg}. |

### ErrorOut

| Field | Type | Notes |
|---|---|---|
| `error` | [ErrorBody](#errorbody) |  |

### EvidenceOut

| Field | Type | Notes |
|---|---|---|
| `paise` | integer |  |
| `source` | `explicit` / `structural` / `answer` / `derived` / `model` |  |
| `text` | string |  |

### ExpenseOut

| Field | Type | Notes |
|---|---|---|
| `id` | integer |  |
| `kind` | `expense` / `reversal` |  |
| `category` | `rent` / `electricity` / `salary` / `transport` / `maintenance` / `supplies` / `other` |  |
| `amount_paise` | integer |  |
| `paid_method` | `cash` / `upi` |  |
| `spent_on` | date (`YYYY-MM-DD`) |  |
| `note` | string or null |  |
| `reverses_id` | integer or null |  |
| `reversed_by_id` | integer or null |  |
| `reason` | string or null |  |
| `created_at` | time (UTC, ends in `Z`) |  |

### ExpensePreviewOut

| Field | Type | Notes |
|---|---|---|
| `category` | `rent` / `electricity` / `salary` / `transport` / `maintenance` / `supplies` / `other` |  |
| `amount_paise` | integer |  |
| `paid_method` | `cash` / `upi` |  |
| `spent_on` | date (`YYYY-MM-DD`) |  |
| `note` | string or null |  |

### ExpenseResultOut (assistant)

| Field | Type | Notes |
|---|---|---|
| `expense` | [ExpenseOut](#expenseout) |  |
| `replayed` | boolean |  |

### ExpenseResultOut (expenses)

| Field | Type | Notes |
|---|---|---|
| `expense` | [ExpenseOut](#expenseout) |  |
| `replayed` | boolean |  |

### ExpenseReversalPreviewOut

| Field | Type | Notes |
|---|---|---|
| `original` | [ExpenseOut](#expenseout) |  |
| `reason` | string |  |

### FinancesOut

| Field | Type | Notes |
|---|---|---|
| `from` | date (`YYYY-MM-DD`) |  |
| `to` | date (`YYYY-MM-DD`) |  |
| `timezone` | string |  |
| `cash_collected_paise` | integer | Net cash from sales and repayments (same as the daily summary). |
| `upi_collected_paise` | integer | Net UPI from sales and repayments, declared (not verified). |
| `total_collected_paise` | integer |  |
| `credit_given_paise` | integer | Net credit (udhaar) given. Not money collected. |
| `cash_expenses_paise` | integer |  |
| `upi_expenses_paise` | integer |  |
| `total_expenses_paise` | integer |  |
| `expense_count` | integer | Expenses in the period that were not reversed. |
| `expenses_by_category` | object of integer | Net expense amount per category, every category listed. |
| `cash_paid_to_suppliers_paise` | integer | Paid to suppliers in cash at purchase time. |
| `upi_paid_to_suppliers_paise` | integer | Paid to suppliers by UPI at purchase time (declared). |
| `total_paid_to_suppliers_paise` | integer |  |
| `purchases_total_paise` | integer | Value of goods bought, paid or not. |
| `purchases_unpaid_paise` | integer | Part of the period's purchases left unpaid. |
| `purchase_count` | integer | Purchases in the period that were not reversed. |
| `net_cash_movement_paise` | integer | Cash collected - cash expenses - cash paid to suppliers. Recorded movement only; not cash in hand. |
| `net_upi_movement_paise` | integer | The same for UPI (declared amounts). |
| `net_total_movement_paise` | integer |  |
| `customers_owe_paise` | integer | Total customer credit owed to the shop right now. |
| `customers_with_outstanding` | integer |  |
| `owed_to_suppliers_paise` | integer | Unpaid purchase amounts right now, as recorded at purchase time (no later supplier payments). |

### HealthResponse

| Field | Type | Notes |
|---|---|---|
| `status` | string |  |
| `app` | string |  |
| `version` | string |  |
| `database` | [DatabaseHealth](#databasehealth) |  |

### IdentifyResponse

| Field | Type | Notes |
|---|---|---|
| `status` | `matched` / `needs_surname` / `needs_mobile` / `not_found` |  |
| `customer` | [CustomerOut](#customerout) or null |  |
| `matched_via` | `canonical` / `alias` or null |  |
| `candidates` | list of [CustomerOut](#customerout) |  |
| `requires_explicit_selection` | boolean |  |
| `not_found_at` | `first_name` / `last_name` / `mobile` or null |  |
| `suggestions` | list of [CustomerOut](#customerout) |  |

### LanguageInfo

| Field | Type | Notes |
|---|---|---|
| `code` | string |  |
| `bcp47` | string |  |
| `english_name` | string |  |
| `native_name` | string |  |

### LedgerEntryOut

| Field | Type | Notes |
|---|---|---|
| `id` | integer |  |
| `kind` | string |  |
| `customer` | [CustomerBrief](#customerbrief) or null |  |
| `total_paise` | integer |  |
| `cash_paise` | integer |  |
| `upi_paise` | integer |  |
| `credit_paise` | integer |  |
| `repayment_paise` | integer |  |
| `repayment_method` | string or null |  |
| `balance_delta_paise` | integer |  |
| `note` | string or null |  |
| `reason` | string or null |  |
| `reverses_id` | integer or null |  |
| `reversed_by_id` | integer or null |  |
| `occurred_at` | time (UTC, ends in `Z`) |  |
| `created_at` | time (UTC, ends in `Z`) |  |
| `balance_after_paise` | integer |  |

### LinePreviewOut

| Field | Type | Notes |
|---|---|---|
| `product` | [ProductBrief](#productbrief) |  |
| `quantity_milli` | integer |  |
| `line_total_paise` | integer |  |
| `track_stock` | boolean |  |
| `stock_before_milli` | integer or null |  |
| `stock_after_milli` | integer or null |  |

### MeOut

| Field | Type | Notes |
|---|---|---|
| `user_id` | integer |  |
| `username` | string |  |
| `shop_id` | integer |  |
| `shop_name` | string |  |

### MemoryCustomer

| Field | Type | Notes |
|---|---|---|
| `id` | integer |  |
| `code` | string |  |
| `full_name` | string |  |
| `is_active` | boolean |  |

### MemoryOut

| Field | Type | Notes |
|---|---|---|
| `products` | list of [ProductMemoryOut](#productmemoryout) |  |
| `customers` | list of [CustomerMemoryOut](#customermemoryout) |  |

### MemoryProduct

| Field | Type | Notes |
|---|---|---|
| `id` | integer |  |
| `code` | string |  |
| `name` | string |  |
| `is_active` | boolean |  |

### MoneyOut

| Field | Type | Notes |
|---|---|---|
| `cash_collected_paise` | integer |  |
| `upi_collected_paise` | integer |  |
| `total_collected_paise` | integer |  |
| `credit_given_paise` | integer |  |
| `cash_expenses_paise` | integer |  |
| `upi_expenses_paise` | integer |  |
| `total_expenses_paise` | integer |  |
| `expense_count` | integer |  |
| `expenses_by_category` | object of integer |  |
| `cash_paid_to_suppliers_paise` | integer |  |
| `upi_paid_to_suppliers_paise` | integer |  |
| `total_paid_to_suppliers_paise` | integer |  |
| `purchases_total_paise` | integer | Value of goods bought. Not the cost of goods sold. |
| `purchase_count` | integer |  |
| `net_cash_movement_paise` | integer | Recorded movement, not cash in hand. |
| `net_upi_movement_paise` | integer |  |
| `net_total_movement_paise` | integer |  |
| `source` | string |  |
| `basis` | string |  |

### MovementHistoryOut

| Field | Type | Notes |
|---|---|---|
| `product` | [ProductBrief](#productbrief) |  |
| `stock_milli` | integer |  |
| `movements` | list of [MovementOut](#movementout) |  |

### MovementOut

| Field | Type | Notes |
|---|---|---|
| `id` | integer |  |
| `product_id` | integer |  |
| `kind` | string |  |
| `quantity_delta_milli` | integer |  |
| `counted_milli` | integer or null |  |
| `reason` | string or null |  |
| `reverses_id` | integer or null |  |
| `reversed_by_id` | integer or null |  |
| `stock_after_milli` | integer or null |  |
| `created_at` | time (UTC, ends in `Z`) |  |

### NameProposal

| Field | Type | Notes |
|---|---|---|
| `input` | string |  |
| `script` | string |  |
| `language` | string or null |  |
| `proposal` | string |  |
| `needs_confirmation` | boolean |  |

### OfferOut

| Field | Type | Notes |
|---|---|---|
| `offer_id` | string |  |
| `type` | `candidate` / `suggestion` / `verify_namesake` / `remember_alias` / `confirm_registration` |  |
| `customers` | list of [CustomerBrief](#customerbrief) |  |

### OutstandingCustomerOut

| Field | Type | Notes |
|---|---|---|
| `customer` | [CustomerBrief](#customerbrief) |  |
| `balance_paise` | integer |  |

### OutstandingOut

| Field | Type | Notes |
|---|---|---|
| `total_paise` | integer |  |
| `customers_with_outstanding` | integer |  |
| `top` | list of [OwedOut](#owedout) |  |
| `source` | string |  |
| `basis` | string |  |

### OverviewOut

| Field | Type | Notes |
|---|---|---|
| `as_of` | date (`YYYY-MM-DD`) |  |
| `timezone` | string |  |
| `lookback_days` | integer |  |
| `min_history_days` | integer |  |
| `summary` | [SummaryOut (smartstock)](#summaryout-smartstock) |  |
| `empty_state` | `no_products` / `no_sales_history` or null |  |
| `products` | list of [ProductIntelOut](#productintelout) |  |
| `notes` | list of string |  |

### OwedOut

| Field | Type | Notes |
|---|---|---|
| `customer` | [CustomerBrief](#customerbrief) |  |
| `balance_paise` | integer |  |

### PendingActionOut

| Field | Type | Notes |
|---|---|---|
| `id` | integer |  |
| `kind` | string |  |
| `status` | string |  |
| `preview` | object |  |
| `evidence` | object of [EvidenceOut](#evidenceout) |  |
| `expires_at` | time (UTC, ends in `Z`) |  |

### PendingExpenseOut

| Field | Type | Notes |
|---|---|---|
| `id` | integer |  |
| `status` | string |  |
| `preview` | object |  |
| `expires_at` | time (UTC, ends in `Z`) |  |

### PendingPurchaseOut

| Field | Type | Notes |
|---|---|---|
| `id` | integer |  |
| `status` | string |  |
| `preview` | object |  |
| `expires_at` | time (UTC, ends in `Z`) |  |

### PeriodOut

| Field | Type | Notes |
|---|---|---|
| `kind` | `day` / `week` / `range` |  |
| `from` | date (`YYYY-MM-DD`) |  |
| `to` | date (`YYYY-MM-DD`) |  |
| `days` | integer |  |
| `timezone` | string |  |

### ProductAliasOut

| Field | Type | Notes |
|---|---|---|
| `id` | integer |  |
| `alias` | string |  |
| `script` | string |  |
| `language` | string or null |  |
| `created_at` | time (UTC, ends in `Z`) |  |

### ProductBrief

| Field | Type | Notes |
|---|---|---|
| `id` | integer |  |
| `code` | string |  |
| `name` | string |  |
| `unit` | `piece` / `packet` / `kg` / `g` / `litre` / `ml` / `dozen` / `bag` / `bottle` / `box` |  |

### ProductIntelOut

| Field | Type | Notes |
|---|---|---|
| `product_id` | integer |  |
| `code` | string |  |
| `name` | string |  |
| `unit` | string |  |
| `stock_milli` | integer | Sum of the product's stock movements (the one stock figure). |
| `low_stock_threshold_milli` | integer or null |  |
| `stock_status` | `out_of_stock` / `low_stock` / `above_threshold` / `no_threshold` |  |
| `sales` | [SalesOut (smartstock)](#salesout-smartstock) |  |
| `stockout` | [StockoutOut](#stockoutout) |  |
| `reorder` | [ReorderOut](#reorderout) |  |

### ProductMemoryOut

| Field | Type | Notes |
|---|---|---|
| `alias_id` | integer |  |
| `alias` | string |  |
| `language` | string or null |  |
| `product` | [MemoryProduct](#memoryproduct) |  |

### ProductWithStock

| Field | Type | Notes |
|---|---|---|
| `id` | integer |  |
| `code` | string |  |
| `name` | string |  |
| `sku` | string or null |  |
| `category` | string or null |  |
| `unit` | `piece` / `packet` / `kg` / `g` / `litre` / `ml` / `dozen` / `bag` / `bottle` / `box` |  |
| `whole_units_only` | boolean |  |
| `selling_price_paise` | integer or null |  |
| `cost_price_paise` | integer or null |  |
| `track_stock` | boolean |  |
| `low_stock_threshold_milli` | integer or null |  |
| `is_active` | boolean |  |
| `aliases` | list of [ProductAliasOut](#productaliasout) |  |
| `created_at` | time (UTC, ends in `Z`) |  |
| `updated_at` | time (UTC, ends in `Z`) |  |
| `stock_milli` | integer or null |  |
| `stock_status` | `ok` / `low` / `out` / `untracked` |  |

### ProfitOut

| Field | Type | Notes |
|---|---|---|
| `available` | boolean | False until the cost of the goods sold is recorded reliably. |
| `profit_paise` | integer or null |  |
| `reasons` | list of [ProfitReasonOut](#profitreasonout) |  |
| `basis` | string |  |

### ProfitReasonOut

| Field | Type | Notes |
|---|---|---|
| `code` | `no_costing_method` / `no_sales` / `sales_without_product_lines` / `stock_without_recorded_cost` |  |
| `count` | integer or null |  |
| `message` | string |  |

### ProposalOut

| Field | Type | Notes |
|---|---|---|
| `kind` | `alias` / `registration` |  |
| `customer` | [CustomerBrief](#customerbrief) or null |  |
| `aliases` | list of [AliasProposalOut](#aliasproposalout) |  |
| `shared_with` | list of [CustomerBrief](#customerbrief) |  |
| `awaiting` | string or null |  |
| `first_name` | string or null |  |
| `last_name` | string or null |  |
| `mobile` | string or null |  |
| `native_first_name` | string or null |  |
| `native_last_name` | string or null |  |
| `same_name` | list of [CustomerBrief](#customerbrief) |  |

### ProviderInfo

| Field | Type | Notes |
|---|---|---|
| `kind` | string |  |
| `requested` | string |  |
| `active` | string |  |
| `available` | boolean |  |
| `reason` | string or null |  |

### PurchaseLineOut

| Field | Type | Notes |
|---|---|---|
| `id` | integer |  |
| `product` | [ProductBrief](#productbrief) |  |
| `quantity_milli` | integer |  |
| `line_total_paise` | integer |  |
| `movement_id` | integer or null |  |

### PurchaseOut

| Field | Type | Notes |
|---|---|---|
| `id` | integer |  |
| `kind` | `purchase` / `reversal` |  |
| `supplier_name` | string or null |  |
| `purchased_on` | date (`YYYY-MM-DD`) |  |
| `total_paise` | integer |  |
| `paid_paise` | integer |  |
| `paid_method` | string or null |  |
| `payment_status` | string |  |
| `outstanding_paise` | integer |  |
| `note` | string or null |  |
| `reverses_id` | integer or null |  |
| `reversed_by_id` | integer or null |  |
| `reason` | string or null |  |
| `created_at` | time (UTC, ends in `Z`) |  |
| `lines` | list of [PurchaseLineOut](#purchaselineout) |  |

### PurchasePreviewOut

| Field | Type | Notes |
|---|---|---|
| `supplier_name` | string or null |  |
| `purchased_on` | date (`YYYY-MM-DD`) |  |
| `total_paise` | integer |  |
| `paid_paise` | integer |  |
| `paid_method` | string or null |  |
| `payment_status` | `paid` / `partial` / `unpaid` |  |
| `outstanding_paise` | integer |  |
| `note` | string or null |  |
| `lines` | list of [LinePreviewOut](#linepreviewout) |  |

### PurchaseResultOut (assistant)

| Field | Type | Notes |
|---|---|---|
| `purchase` | [PurchaseOut](#purchaseout) |  |
| `replayed` | boolean |  |

### PurchaseResultOut (purchases)

| Field | Type | Notes |
|---|---|---|
| `purchase` | [PurchaseOut](#purchaseout) |  |
| `replayed` | boolean |  |

### PurchaseReversalPreviewOut

| Field | Type | Notes |
|---|---|---|
| `original` | [PurchaseOut](#purchaseout) |  |
| `lines` | list of [LinePreviewOut](#linepreviewout) |  |

### RecordMovementOut

| Field | Type | Notes |
|---|---|---|
| `movement` | [MovementOut](#movementout) |  |
| `stock_milli` | integer |  |
| `replayed` | boolean |  |

### RecordResultOut

| Field | Type | Notes |
|---|---|---|
| `transaction` | [TransactionOut](#transactionout) |  |
| `customer_balance_paise` | integer or null |  |
| `replayed` | boolean |  |
| `sale_lines` | list of [SaleLineOut](#salelineout) or null | **left out when empty** |

### RegisterCustomerResponse

| Field | Type | Notes |
|---|---|---|
| `customer` | [CustomerOut](#customerout) |  |
| `warnings` | list of string |  |

### ReorderOut

| Field | Type | Notes |
|---|---|---|
| `state` | `recommended` / `at_threshold` / `not_needed` / `no_threshold` |  |
| `quantity_milli` | integer or null | threshold − stock when below; null without a threshold. |
| `explanation` | string |  |

### RepaymentPreviewOut

| Field | Type | Notes |
|---|---|---|
| `customer` | [CustomerBrief](#customerbrief) |  |
| `amount_paise` | integer |  |
| `method` | string |  |
| `note` | string or null |  |
| `balance_before_paise` | integer |  |
| `balance_after_paise` | integer |  |

### ReversalPreviewOut

| Field | Type | Notes |
|---|---|---|
| `original` | [TransactionOut](#transactionout) |  |
| `balance_before_paise` | integer or null |  |
| `balance_after_paise` | integer or null |  |

### SaleLineOut

| Field | Type | Notes |
|---|---|---|
| `product` | [ProductBrief](#productbrief) |  |
| `quantity_milli` | integer |  |
| `line_total_paise` | integer |  |
| `track_stock` | boolean |  |
| `stock_before_milli` | integer or null |  |
| `stock_after_milli` | integer or null |  |
| `movement_id` | integer or null |  |

### SalePreviewOut

| Field | Type | Notes |
|---|---|---|
| `customer` | [CustomerBrief](#customerbrief) or null |  |
| `total_paise` | integer |  |
| `cash_paise` | integer |  |
| `upi_paise` | integer |  |
| `credit_paise` | integer |  |
| `note` | string or null |  |
| `balance_before_paise` | integer or null |  |
| `balance_after_paise` | integer or null |  |
| `lines` | list of [SaleLineOut](#salelineout) or null | **left out when empty** |

### SalesOut (business_brain)

| Field | Type | Notes |
|---|---|---|
| `gross_sales_paise` | integer |  |
| `reversed_sales_paise` | integer |  |
| `net_sales_paise` | integer |  |
| `net_cash_sales_paise` | integer |  |
| `net_upi_sales_paise` | integer | Declared by the shopkeeper, not verified. |
| `net_credit_given_paise` | integer | Udhaar given: not money collected. |
| `sale_count` | integer |  |
| `reversal_count` | integer |  |
| `net_repayments_paise` | integer |  |
| `per_day` | list of [DaySalesOut](#daysalesout) |  |
| `source` | string |  |
| `basis` | string |  |

### SalesOut (smartstock)

| Field | Type | Notes |
|---|---|---|
| `window_start` | date (`YYYY-MM-DD`) | First business day of the lookback window (today − 29). |
| `window_end` | date (`YYYY-MM-DD`) | Today, in the business timezone. |
| `first_stock_date` | date (`YYYY-MM-DD`) or null | Business date of the product's first stock movement. |
| `days_observed` | integer | Days from max(window_start, first_stock_date) to today, inclusive. |
| `units_sold_milli` | integer | Confirmed, un-reversed sale movements in those days. |
| `average_daily_sales_milli` | integer or null | units_sold / days_observed, rounded half up; null when history is insufficient. |
| `history` | `sufficient` / `insufficient_history` / `no_stock_history` |  |

### ShopOut

| Field | Type | Notes |
|---|---|---|
| `id` | integer |  |
| `name` | string |  |
| `created_at` | time (UTC, ends in `Z`) |  |

### StockPreviewOut

| Field | Type | Notes |
|---|---|---|
| `product` | [ProductBrief](#productbrief) |  |
| `kind` | string |  |
| `delta_milli` | integer |  |
| `counted_milli` | integer or null |  |
| `stock_before_milli` | integer |  |
| `stock_after_milli` | integer |  |
| `reason` | string or null |  |
| `reverses_id` | integer or null |  |

### StockoutOut

| Field | Type | Notes |
|---|---|---|
| `state` | `estimated` / `out_of_stock` / `no_recent_sales` / `insufficient_history` |  |
| `days_remaining` | integer or null | floor(stock × days_observed / units_sold); 0 when out. |
| `estimated_date` | date (`YYYY-MM-DD`) or null |  |
| `is_estimate` | boolean | Always true: based on past sales only, never a guarantee. |
| `explanation` | string |  |

### SummaryOut (business_brain)

| Field | Type | Notes |
|---|---|---|
| `period` | [PeriodOut](#periodout) |  |
| `sales` | [SalesOut (business_brain)](#salesout-business_brain) |  |
| `money` | [MoneyOut](#moneyout) |  |
| `best_sellers` | [BestSellersOut](#bestsellersout) |  |
| `outstanding` | [OutstandingOut](#outstandingout) |  |
| `profit` | [ProfitOut](#profitout) |  |
| `notes` | list of string |  |

### SummaryOut (smartstock)

| Field | Type | Notes |
|---|---|---|
| `tracked_products` | integer |  |
| `low_stock` | integer | At or below the threshold but not out of stock. |
| `out_of_stock` | integer |  |
| `no_threshold` | integer | In stock, with no low-stock threshold set. |
| `with_stockout_estimate` | integer |  |
| `reorder_recommended` | integer |  |

### TransactionOut

| Field | Type | Notes |
|---|---|---|
| `id` | integer |  |
| `kind` | string |  |
| `customer` | [CustomerBrief](#customerbrief) or null |  |
| `total_paise` | integer |  |
| `cash_paise` | integer |  |
| `upi_paise` | integer |  |
| `credit_paise` | integer |  |
| `repayment_paise` | integer |  |
| `repayment_method` | string or null |  |
| `balance_delta_paise` | integer |  |
| `note` | string or null |  |
| `reason` | string or null |  |
| `reverses_id` | integer or null |  |
| `reversed_by_id` | integer or null |  |
| `occurred_at` | time (UTC, ends in `Z`) |  |
| `created_at` | time (UTC, ends in `Z`) |  |

### TranscriptionOut

| Field | Type | Notes |
|---|---|---|
| `text` | string |  |
| `language` | `en` / `hi` / `te` or null |  |
| `language_probability` | number or null | ≥ 0.0, ≤ 1.0 |

### TransliterateResponse

| Field | Type | Notes |
|---|---|---|
| `first_name` | [NameProposal](#nameproposal) |  |
| `last_name` | [NameProposal](#nameproposal) |  |
| `needs_confirmation` | boolean |  |

### TurnOut

| Field | Type | Notes |
|---|---|---|
| `id` | integer |  |
| `role` | string |  |
| `text` | string |  |
| `source` | string |  |
| `created_at` | time (UTC, ends in `Z`) |  |
