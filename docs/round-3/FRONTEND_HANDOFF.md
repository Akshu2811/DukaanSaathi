# DukaanSaathi frontend handoff

For the teammate who owns the React frontend. Written 2026-12-13 after reading the backend and
frontend code and calling the API on a throwaway database. Request and response details for all 67
endpoints are in [API_REFERENCE.md](API_REFERENCE.md).

**In short:**

- The backend has 67 endpoints. The app uses 42 of them today, 23 have no screen yet, and 2 are unused.
- Products, stock, SmartStock, Business Brain and Memory have working backends and no screens. You can
  start on all of them now.
- No missing backend feature blocks this work. Three gaps limit what some screens can show (section 5).
- **The one blocker:** none of Round 3 is on GitHub yet, frontend changes included. Start from `main`
  after it is pushed. Work begun on today's GitHub version would have to be redone.

## 1. Getting started

1. Pull `main` after the Round 3 push, and make your own branch.
2. Follow "Development without Docker" in the [README](../../README.md). It creates your own local
   database and your own sign-in. Databases and keys are never in Git.
3. Open http://localhost:5173. The API's live documentation is at http://localhost:8000/docs.
4. Without a Sarvam key the microphone and spoken replies are hidden. Typing always works. For voice
   work, ask for a key and put it only in `.env`.
5. Before each merge run `npm test`, `npm run lint` and `npm run build` in `frontend`.

## 2. Readiness of each module

| Module | Status | Why, and what to know |
|---|---|---|
| Sign-in | Ready | Login, logout and "who am I" work, with a screen. Lockout and busy replies are tested |
| Customers | Ready | All 9 endpoints have screens. Customers cannot be deactivated through the API |
| Sales and payments | Ready with limitations | Screens work. A saved sale's products cannot be read back (gap G1), and the undo preview does not mention stock (G2). The sale form does not send products yet, though the API accepts them |
| Dashboard and reports | Ready with limitations | Screens work. The dashboard's "UPI sales" is gross and the chat's is net, under the same label (decision D1). The daily report accepts a past date; the screen only shows today |
| Assistant (typed) | Ready with limitations | All sale, payment, purchase and expense flows work. Some phrases are misread (section 6) |
| Voice | Ready with limitations | Both endpoints and the screens work, but need a key. Newer phrases have not been tried with a real microphone |
| Products | Ready, no screen | Add, edit, deactivate, saved names and low-stock list. Automated tests only |
| Inventory | Ready, no screen | Opening stock, corrections, undo and history. Automated tests only |
| Purchases | Ready with limitations | Form and recent list exist. Undo works in the API but has no button. Payments made to a supplier later do not exist |
| Expenses | Ready | Form, recent list and money report exist. Undo works in the API but has no button |
| SmartStock | Ready with limitations, no screen | Approved 2026-12-12. `explanation` and `notes` are English only. Not yet checked on a real shop's sales |
| Business Brain | Ready with limitations, no screen | Approved. Profit is always "not available", with reasons. `basis`, `notes` and reason messages are English only |
| Memory | Ready with limitations, no screen | Approved. One list, and removal through the alias endpoints. In the chat it is text only, with no Yes / No card |
| Activity log (audit) | Ready with limitations, no screen | Records are technical, and name a user id rather than a person |
| Settings | Backend missing | Nothing to change a password, shop name or users; that is done with a script. Language and spoken replies are remembered in the browser only |
| Profit | Needs a product decision | There is no agreed way to cost the goods sold |
| Later supplier payments | Needs a product decision | Not designed or built |

None of the modules is half-built. "Ready" means the endpoints work and have automated tests. It does
not mean every case was checked in a browser; the
[checklist](ROUND_3_FINAL_VERIFICATION_CHECKLIST.md) records that.

## 3. What must keep working

These flows exist today. A redesign may change how they look, not what they do:

1. **Sale:** find or pick the customer (or walk-in), enter total, cash, UPI and udhaar, review the
   server's preview, confirm.
2. **Payment:** the same, with cash or UPI always chosen by the shopkeeper. Nothing is pre-selected.
3. **Undo a sale or payment** from History or the customer's page, with a reason and a preview.
4. **Customers:** search, register (with the English spelling confirmed), edit, saved spellings, ledger.
5. **Same-name customers:** the `CUSTOMER_VERIFICATION_REQUIRED` error opens the "is this the right
   person?" step, then the call is repeated with `identity_confirmed: true`. Never skip that step.
6. **Chat:** previews, customer cards, proposal cards, answer cards, and the conversation kept after a
   page reload.
7. **Voice:** the recording's text goes into the message box and waits for Send.
8. **Spoken replies** are off until switched on, and never read out a preview that is waiting.
9. **Sign-in:** any 401 returns to the sign-in screen. Signing out forgets the stored conversation.
10. **Wording:** "cash collected", never "cash in hand". UPI is "declared", never "verified". Udhaar is
    never money collected. Profit is never shown.

The 223 frontend tests cover most of this. They find things by visible text, role and `data-testid`, so
a redesign will break some of them. Update a test when the look changed. Stop and ask when a test about
what was **sent or saved** fails.

### After the recent error change

Successful replies did not change. Error replies did:

| Before | Now | Effect on you |
|---|---|---|
| Invalid input gave `{"detail": [...]}` | The same `{"error": …}` shape as all other errors, with `details.errors` | `client.ts` handles both. Use `details.errors[].loc` to mark a form field. Do not read `detail` |
| Server faults, wrong addresses and wrong methods had other shapes | Same shape, with codes such as `INTERNAL_ERROR` | These codes show the general message (`useI18n.ts`). Keep that list |
| Very large ids or dates crashed the server | 422 `VALIDATION_ERROR` | None |
| Dates before 2000 were accepted | Refused, 422 | Put `min="2000-01-01"` on date boxes |

Not yet checked in a browser: these error replies on signed-in screens.

## 4. Integration rules and risks

Ordered by how much rework a mistake would cause.

**Calling port 8000 from the page.** The session cookie is not sent, so every call answers 401. Keep
calling `/api` through the Vite proxy, and keep `changeOrigin: false`.

**Two sets of stock words.** The same product can be `low` in Products and `low_stock` in SmartStock:

| Meaning | Products and chat | SmartStock |
|---|---|---|
| None left | `out` | `out_of_stock` |
| At or below the level | `low` | `low_stock` |
| Fine | `ok` | `above_threshold` |
| Fine, but no level set | `ok` | `no_threshold` |
| Stock not counted | `untracked` | not listed (409 `SMARTSTOCK_NOT_ELIGIBLE`) |

Map both to one set of labels in one place.

**Chat answer types.** `AssistantResultCard.tsx` draws any type it does not know as the daily summary,
and can crash. Make unknown types draw nothing. The backend test `test_chat_result_types.py` reads this
file to learn which types it can draw, so **do not move or rename it, or change the
`result.type === '…'` checks, without telling the backend owner.**

**A chat confirm can answer 200 without saving.** Check `transaction`, `purchase_result` or
`expense_result`. Do not show "Saved" because the status was 200. On a 409, load the conversation again.

**Three separate preview ids.** Sale and payment, purchase, and expense previews each have their own ids
and their own confirm address. The same number can exist in all three.

**Saving twice.**
- Forms: keep one `idempotency_key` per preview. Reuse it when retrying, and make a new one after any
  edit. Today's forms do this.
- A page reload loses the key. Check the recent list before entering the same thing again.
- `IDEMPOTENCY_KEY_REUSED`, `TRANSACTION_CONFLICT` and `WRITE_CONFLICT` mean: preview again.
- Adding a customer, product or saved name has no key. Disable the button while saving.

**The preview can go out of date.** The server checks again on confirm. Always show the figures from the
save reply.

**Money.** Use `parseRupeesToPaise` and `formatPaise` (`lib/money.ts`), and the same pair in
`lib/quantity.ts` for quantities. Never multiply a typed amount by 100. Never work out a balance, total
or stock level in the app.

**Dates.** "Today" is the shop's day in India.
- `new Date().toISOString().slice(0, 10)` gives yesterday until 5:30 in the morning. Leave the date out
  (the server uses today) or use the `date` that `/reports/daily` returns.
- Times arrive in UTC. Show them with `formatDateTime`, which uses Asia/Kolkata. That zone is fixed in
  `lib/format.ts`; the server's is a setting.

**Undoing a sale with products** puts the stock back in the same save. Reload products, SmartStock and
the dashboard afterwards. Undoing a purchase can be refused with `STOCK_WOULD_GO_NEGATIVE` when the
goods were already sold.

**Voice.**
- Send the recording itself, with its own type, not a form. The limits are 28 seconds in the app and
  2 MiB on the server.
- The microphone works only on `localhost` or https, so not on a phone at `http://192.168…`.
- Voice limits are per shop, so two open devices share them. Too many calls give 429 with
  `details.retry_after_seconds`.
- A chat reply can take several seconds when Sarvam is used. Show that it is working.

**Guided questions.** "Paid 200 for transport" makes the assistant ask whether it was a sale, a
repayment or an expense. This is plain text with no card, so buttons for it would have to send the words
"sale", "repayment" or "expense" as typed text. Teaching a product name ("atta means Sugar") also waits
for a typed yes or no. There, `step` is `confirming_memory`.

**Shop separation** is done by the server. Another shop's id answers 404. Keep remounting the screens
when the user changes (`key={user_id}` in `App.tsx`), so no figures from the earlier sign-in remain.

**SmartStock.**
- `days_remaining`, `estimated_date` and `average_daily_sales_milli` are `null` until there are 7 days of
  history. `state` and `history` say why.
- `reorder.quantity_milli` only refills to the low-stock level. Without a level it is `null`.
- `empty_state` is `no_products`, `no_sales_history` or `null`.

**Business Brain.**
- Use `profit.available`; it is `false` today. Show the reasons, never ₹0.
- A quiet period returns zeros and an empty list, not an error.
- `sales_without_product_lines` explains why best sellers can be empty although there were sales.
- Dates after today are refused (`BRAIN_DATE_IN_FUTURE`). There is no `month` period.

**Loading, empty and error states.** `useApi` gives all three. Two present gaps to fix as you go:
- The recent lists in Purchases and Expenses, and the product picker in Purchases, show nothing when
  loading them fails.
- 32 error codes have no Hindi or Telugu message, so those users see English. Eight belong
  to endpoints the app already uses: `EXPENSE_DATE_IN_FUTURE`, `REPORT_RANGE_INVALID`,
  `REPORT_RANGE_TOO_LONG`, `QUANTITY_TOO_LARGE`, `PRODUCT_NOT_FOUND`, `TRANSACTION_NOT_FOUND`,
  `WRITE_CONFLICT` and `SALE_LINES_TOTAL_MISMATCH`. The rest belong to new screens; each endpoint's
  codes are in the reference.

**Merge conflicts.** `strings.ts`, `types.ts`, `client.ts` and `router.ts` are touched by every feature.
Only one person should edit them at a time, or merge often.

## 5. Backend gaps and open decisions

No screen has to wait for these. Agree on them before building the part they affect.

| ID | Gap | What it limits | Suggested handling |
|---|---|---|---|
| G1 | No endpoint returns the products of a saved sale. They come back only in the reply to the save | A sale details page, receipts, and products in History | Small backend addition. Needs approval |
| G2 | The preview for undoing a sale does not show the stock that returns | Telling the shopkeeper before they confirm | Until then, say it in words: "Stock for this sale will be put back" |
| G3 | No settings endpoints | Changing a password or the shop name in the app | Show the shop and user names only |

| ID | Decision for the project owner | Affects |
|---|---|---|
| D1 | Dashboard "UPI sales" is gross, the chat's is net. Which should the label mean? | Dashboard wording |
| D2 | "How much did I sell yesterday?" answers with **today's** sales | Chat; do not suggest this question in the app |
| D3 | The purchase chat asks again for amounts already given | Chat |
| D4 | Should Memory questions get a Yes / No card? It needs a backend change | Chat |
| D5 | Should SmartStock and Business Brain explanations be translated? They are English only. The app can write its own text from the codes and numbers | Hindi and Telugu users |

### To confirm before relying on them

No route or schema was unclear, but these are not firm promises:

- **Chat previews and `result`** have no types in the API schema. The reference documents them from the
  code and real replies.
- **Audit records** (`action`, `before`, `after`) are internal. Their names may change.
- **`details.reason`** in `VOICE_UNAVAILABLE` is for diagnosis. Do not show it or depend on its values.

## 6. Other known limits

- Some chat phrases are misread. All of these save nothing:
  - "Sita bought 2 Maggi for 30 cash" reads the 2 as the total. "Cash sale of 2 packets of Maggi
    for 30" works.
  - "Bought 5 kg Sugar for 200 from Balaji" is taken as a sale. "I bought 5 kg sugar for 200" works.
  - "Who owes me the most?" looks for a customer called "Who". The dashboard list answers this.
- The refusal text for a saved chat expense says to reverse it on the Expenses screen, which has no such
  button yet.
- Hindi and Telugu text has not been checked by a native speaker.
- Known layout problems: on a phone the message box is below the fold (UI-04), and some links are too
  small to tap (UI-06).
- The app is a prototype. It has no https setup, password reset screen or second sign-in step.

## 7. Suggested order of work

| # | Work | Depends on | Alone or together? |
|---|---|---|---|
| 1 | Shared base: layout, navigation, loading / empty / error pieces, missing error messages | The push | Alone, first: everything else uses it |
| 2 | Products: list, add, edit, deactivate, saved names | 1 | Alone |
| 3 | Stock: opening stock, corrections, history, undo | 2 | Alone |
| 4 | Products on the sale form (`lines`), with the stock shown in the preview | 2, 3 | **Together.** It changes a Round 2 form, so test sales without products too |
| 5 | Undo buttons for purchases and expenses | 1 | Alone |
| 6 | SmartStock | 2, 3 (it needs tracked products) | Alone; D5 for translation |
| 7 | Business Brain | 1 | Alone; D5 |
| 8 | Memory list with remove | 1 | Alone; the chat card needs D4 |
| 9 | Dashboard redesign, with low stock and links to the new screens | 2, 6, 7 | **Together:** D1 |
| 10 | Chat and voice redesign | 1 | **Together:** most rules, most tests, and the card file a backend test reads |
| 11 | Activity log, sale details page | 1; G1 for sale details | Optional |

Step 4 matters more than it looks. Until sales carry products, SmartStock and best sellers have almost
nothing to show for sales made on the form.

The bottom bar already has six items, so the new screens need a menu or a "More" page. Decide this in
step 1.

## 8. Checklist

Every screen:

- [ ] Shows loading, empty and error states, with a way to try again
- [ ] Works in English, Hindi and Telugu, errors included
- [ ] Uses the money, quantity and date helpers
- [ ] Previews and asks before saving money or stock; buttons are disabled while saving
- [ ] Never pre-selects cash or UPI
- [ ] Is usable at 375 px wide, with large tap targets and keyboard access
- [ ] Has tests, including that nothing is sent before confirming
- [ ] Passes `npm test`, `npm run lint` and `npm run build`

Features:

- [ ] Shared base and navigation
- [ ] Missing error messages (32 codes, three languages)
- [ ] Products
- [ ] Stock
- [ ] Products on the sale form; a sale without products still works
- [ ] Undo a purchase
- [ ] Undo an expense
- [ ] SmartStock: one case each for estimated, out of stock, no recent sales, too little history, no level
- [ ] Business Brain: day, week and best sellers; profit shown as not available
- [ ] Memory list and remove
- [ ] Dashboard
- [ ] Chat: unknown answer types draw nothing
- [ ] The ten flows in section 3 checked again in a browser
- [ ] A real phone checked
