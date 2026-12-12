# Day 2, Phase 3 (plan): Shop-specific Memory MVP

Status: **APPROVED by the user on 2026-12-11; IMPLEMENTED on 2026-12-11; implementation APPROVED by the user on 2026-12-11 ("Approve Memory")** (automated
tests passed; browser, voice and native-language checks pending: checklist MEM-01 to MEM-06). What was
built, and where it differs from this plan: `docs/architecture.md`, "Day 2: Shop-specific Memory MVP",
and the progress log section of the same name. The plan text below is kept as approved.
**Changed by the user after approval (2026-12-11):** item 3 no longer warns about a shared alias:
another product's name or alias, and command words, are rejected, in the chat and also in the
alias API ("Reject in API too"), so "the API is unchanged" no longer holds for `POST
/api/products/{id}/aliases`.

## What already exists (inspected 2026-12-11)

| Piece | Where | Notes |
|---|---|---|
| Customer aliases table | `customer_aliases` (0003), `customers/models.py` `CustomerAlias` | per shop (`shop_id`), first / last name part, script and language, confirmed-only; several customers may share an alias, identification then asks |
| Customer alias API | `POST /api/customers/{id}/aliases` (needs `confirmed: true`), `DELETE /api/customers/{id}/aliases/{alias_id}` (audited `customer.alias_removed`), listed in `GET /api/customers/{id}` | exists |
| Customer alias learning in the chat | `nlu/requests.py` `AliasRequest` ("we call him Ravi anna", "Ravi Teja ko Ravi bhi kehte hain", "రవి అని పిలుస్తాం", "remember this spelling"); `dialogue.py` `_alias_request` / `_propose_alias` / `_save_alias`: proposal kept in `state["proposal"]`, saved only on an explicit yes, inside the turn transaction | exists (Round 2, 2C) |
| Customer identification with aliases | `customers.service.identify_customer` (exact canonical or verified alias; first name → surname → mobile → explicit pick) | exists |
| Product aliases table | `product_aliases` (0006), `products/models.py` `ProductAlias` | per shop, confirmed-only; several products may share an alias |
| Product alias API | `POST /api/products/{id}/aliases` (confirmed), `DELETE /api/products/{id}/aliases/{alias_id}` (audited), listed in `GET /api/products/{id}` | exists; `add_alias` commits itself and only checks the product's OWN names |
| Product resolution | `products.service.resolve` (longest exact phrase on names and confirmed aliases; several matches are all returned, never picked; otherwise suggestions only), used by stock answers, chat sale lines and chat purchases | exists |
| Shop isolation | every query filtered by the session's shop; same-shop triggers on aliases (0006, 0012) | exists |

So no new table or migration is needed. The gap is: **learning product aliases in the chat**,
**seeing all of a shop's memories in one place**, and **forgetting one from the chat**.

## Proposed MVP (about 3 hours including tests and docs)

1. **Product alias learning in the chat** (en / hi / te). New pure request
   `ProductAliasRequest(alias, product_words)` in `nlu/requests.py`, words in `nlu/lexicon.py`:
   "noodles means Maggi", "Maggi is also called noodles", "remember noodles as Maggi",
   "noodles matlab Maggi" / "noodles को Maggi भी कहते हैं", "నూడుల్స్ అంటే Maggi". Only without an
   amount. The product must match exactly one active product (`resolve`); several → listed, nothing
   proposed; none → "not found", suggestions only.
2. **Explicit confirmation, reusing the existing side proposal**: `state["proposal"] = {"kind":
   "product_alias", ...}`; "yes" saves through `products.service.add_alias(..., commit=False)` (a new
   keyword defaulting to today's behaviour, so the API is unchanged), audited
   `product.alias_added`; "no" saves nothing. Any entry in progress is kept and re-asked.
3. **Ambiguity guards** (chat only; the API is unchanged): refuse an alias that is another product's
   name or a chat command word (yes, no, cash, UPI, numbers); if the alias already belongs to another product, say so
   and require the yes anyway (it will then be listed, never picked); a duplicate on the same product
   is "already remembered" (no row).
4. **Reuse**: nothing new: `resolve` already reads confirmed aliases, so stock questions, chat sale
   lines and chat purchases use the alias in every later conversation. A sale or purchase still
   goes through its preview and confirmation; memory never confirms anything.
5. **Inspect**: `GET /api/memory` (session shop only): `{"products": [{alias_id, alias, language,
   product: {id, code, name}}], "customers": [{alias_id, alias, name_part, language, customer: {id,
   code, full_name}}]}`. Chat: "What do you remember?" / "याद किए नाम दिखाओ" / "గుర్తుంచుకున్న పేర్లు
   చూపించు" (read-only list).
6. **Forget**: chat "forget noodles" / "noodles भूल जाओ" / "నూడుల్స్ మర్చిపో" → proposal listing the
   matching alias(es) → explicit yes → existing `delete_alias` (audited). Deleting through the
   existing DELETE endpoints stays as it is.
7. **Customer aliases**: no behaviour change; tests prove reuse across conversations, isolation, and
   that they appear in `GET /api/memory`.

## Tests to write first (`tests/test_memory.py`)

Proposal then yes saves exactly one alias (audit row); "no" saves nothing; nothing saved before yes;
en / hi / te phrasings; product not found / several products → nothing proposed; alias equal to
another product's name refused; alias shared with another product → warned, listed later, never
picked; duplicate → no row; reuse in a new conversation (stock answer; chat sale gets the product
line but still needs confirmation; pending action unconfirmed = no ledger row); `GET /api/memory`
lists both kinds, only the session's shop; another shop cannot use or see shop 1's aliases (chat and
API); spoofed header 403; signed out 401; forget with confirmation (row gone, audit kept), "no"
keeps it; a question mid-sale keeps the sale; Round 2 intent baseline (914 phrases) unchanged;
route count 66 → 67 in `test_authorization.py`.

## Out of scope

Automatic learning, phonetic auto-matching, editing aliases, aliases for suppliers or expense
categories, any frontend screen (Sunday), any change to confirmation flows.
