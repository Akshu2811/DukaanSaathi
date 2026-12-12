"""Day 2, Phase 3: Shop-specific Memory MVP (docs/round-3/PHASE_3_MEMORY_PLAN.md).

The chat learns product aliases ("noodles means Maggi") only after an explicit yes, lists what it
remembers ("What do you remember?", GET /api/memory), and forgets an alias only after an explicit
yes. Memory never confirms a sale or a purchase, and every shop sees only its own memories.
"""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.modules.assistant.nlu.confirm import classify
from app.modules.assistant.nlu.requests import (
    AliasRequest,
    MemoryRequest,
    ProductAliasRequest,
    understand,
)
from tests.api import create_product, error_code, headers, new_shop, opening_stock
from tests.assistant_helpers import (
    Chat,
    business_snapshot,
    credit_sale,
    ledger_count,
    legacy_product_alias,
    register_with_aliases,
)


@pytest.fixture
def shelf(client: TestClient) -> dict[str, dict]:
    maggi = create_product(client, "Maggi", "packet")
    rice = create_product(client, "Rice", "kg")
    yippee = create_product(client, "Yippee", "packet")
    opening_stock(client, maggi["id"], 20_000)
    return {"maggi": maggi, "rice": rice, "yippee": yippee}


def alias_rows(db: Session, product_id: int | None = None) -> list[tuple[int, str]]:
    try:
        sql = "SELECT product_id, alias FROM product_aliases"
        params: dict[str, Any] = {}
        if product_id is not None:
            sql += " WHERE product_id = :p"
            params["p"] = product_id
        return [tuple(r) for r in db.execute(text(sql + " ORDER BY id"), params)]
    finally:
        db.rollback()


def audit_actions(client: TestClient, shop: int | None = None) -> list[dict[str, Any]]:
    response = client.get("/api/audit-events", params={"limit": 200}, headers=headers(shop))
    assert response.status_code == 200, response.text
    return response.json()


def memory(client: TestClient, shop: int | None = None) -> dict[str, Any]:
    response = client.get("/api/memory", headers=headers(shop))
    assert response.status_code == 200, response.text
    return response.json()


# --- Understanding (pure) -------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "alias", "product"),
    [
        ("noodles means Maggi", "Noodles", ["Maggi"]),
        ("Noodles means Maggi.", "Noodles", ["Maggi"]),
        ("noodles matlab Maggi", "Noodles", ["Maggi"]),
        ("नूडल्स मतलब Maggi", "नूडल्स", ["Maggi"]),
        ("noodles yaani Maggi", "Noodles", ["Maggi"]),
        ("నూడుల్స్ అంటే Maggi", "నూడుల్స్", ["Maggi"]),
        ("noodles ante Maggi", "Noodles", ["Maggi"]),
        ("biscuit means Parle-G", "Biscuit", ["Parle-G"]),
        ("surf means Surf Excel", "Surf", ["Surf", "Excel"]),
    ],
)
def test_product_alias_phrasings_are_understood(text: str, alias: str, product: list[str]) -> None:
    parsed = understand(text)
    assert isinstance(parsed.request, ProductAliasRequest), parsed.request
    assert parsed.request.alias == alias
    assert parsed.request.product_words == product
    assert parsed.intent == "unknown"  # never a sale, never a question


@pytest.mark.parametrize(
    "text",
    [
        "noodles means Maggi 50",  # an amount: never a memory request
        "Ramesh 500",
        "means Maggi",  # nothing before the word
        "noodles means",  # nothing after it
        "Maggi ante enti?",  # a question
    ],
)
def test_other_messages_are_not_product_aliases(text: str) -> None:
    assert not isinstance(understand(text).request, ProductAliasRequest)


def test_the_round_2_alias_phrasings_keep_their_request_type() -> None:
    # The Round 2 intent baseline pins these as AliasRequest; the dialogue may still use them for a
    # product (below), but the parser's reading is unchanged.
    for text in ("remember Ravi as Ravindra Rao", "remember this spelling", "remember this name",
                 "remember noodles as Maggi", "Maggi is also called noodles"):
        assert isinstance(understand(text).request, AliasRequest), text


@pytest.mark.parametrize(
    "text",
    [
        "What do you remember?",
        "what do you remember",
        "Show memory",
        "show what you remember",
        "याद किए नाम दिखाओ",
        "kya yaad hai?",
        "గుర్తుంచుకున్న పేర్లు చూపించు",
        "ఏమి గుర్తు ఉంది?",
    ],
)
def test_memory_list_questions_are_understood(text: str) -> None:
    request = understand(text).request
    assert isinstance(request, MemoryRequest) and request.kind == "list", request


@pytest.mark.parametrize(
    ("text", "words"),
    [
        ("forget noodles", ["Noodles"]),
        ("Forget Surf Excel", ["Surf", "Excel"]),
        ("please forget noodles", ["Noodles"]),
        ("noodles भूल जाओ", ["Noodles"]),
        ("नूडल्स को भूल जाओ", ["नूडल्स"]),
        ("noodles bhool jao", ["Noodles"]),
        ("నూడుల్స్ మర్చిపో", ["నూడుల్స్"]),
        ("noodles marchipo", ["Noodles"]),
    ],
)
def test_forget_requests_are_understood(text: str, words: list[str]) -> None:
    request = understand(text).request
    assert isinstance(request, MemoryRequest) and request.kind == "forget", request
    assert request.words == words


@pytest.mark.parametrize("text", ["forget", "forget it", "forget that"])
def test_forget_alone_is_still_cancel(text: str) -> None:
    assert understand(text).request is None
    assert classify(text) == "cancel"


# --- Learning a product alias in the chat ------------------------------------------------------


def test_proposal_then_yes_saves_exactly_one_alias_with_audit(
    client: TestClient, db: Session, shelf: dict
) -> None:
    chat = Chat(client)
    chat.send("noodles means Maggi")
    assert chat.step == "confirming_memory"
    assert "Noodles" in chat.reply and "Maggi" in chat.reply
    assert '"yes"' in chat.reply  # the shopkeeper is told how to confirm
    # The frozen frontend never sees an unknown card: no proposal card, no offer.
    assert chat.last["proposal"] is None and chat.last["offer"] is None
    assert alias_rows(db) == []  # nothing before yes

    body = chat.send("yes")
    assert alias_rows(db) == [(shelf["maggi"]["id"], "Noodles")]
    assert chat.step == "idle"
    assert "remember" in chat.reply.lower()
    assert body["transaction"] is None
    added = [e for e in audit_actions(client) if e["action"] == "product.alias_added"]
    assert len(added) == 1
    assert added[0]["entity_id"] == shelf["maggi"]["id"] and added[0]["after"]["alias"] == "Noodles"
    assert added[0]["actor_user_id"] == client.get("/api/auth/me").json()["user_id"]


@pytest.mark.parametrize("answer", ["no", "cancel", "nahi", "వద్దు"])
def test_no_saves_nothing(client: TestClient, db: Session, shelf: dict, answer: str) -> None:
    chat = Chat(client)
    chat.send("noodles means Maggi")
    chat.send(answer)
    assert alias_rows(db) == []
    assert chat.step == "idle"
    assert not [e for e in audit_actions(client) if e["action"] == "product.alias_added"]


def test_an_unclear_reply_asks_again_and_saves_nothing(client: TestClient, db: Session, shelf: dict) -> None:
    chat = Chat(client)
    chat.send("noodles means Maggi")
    chat.send("hmm")
    assert chat.step == "confirming_memory" and '"yes"' in chat.reply
    assert alias_rows(db) == []
    chat.send("yes")
    assert alias_rows(db) == [(shelf["maggi"]["id"], "Noodles")]


@pytest.mark.parametrize(
    ("message", "yes", "language", "alias"),
    [
        ("noodles matlab Maggi", "haan", "hi", "Noodles"),
        ("नूडल्स मतलब Maggi", "हाँ", "hi", "नूडल्स"),
        ("నూడుల్స్ అంటే Maggi", "అవును", "te", "నూడుల్స్"),
        ("remember noodles as Maggi", "yes", "en", "Noodles"),  # the Round 2 phrasing, for a product
        ("Maggi is also called noodles", "yes", "en", "Noodles"),
        ("Maggi ko noodles bhi kehte hain", "haan", "hi", "Noodles"),
    ],
)
def test_phrasings_in_every_language(
    client: TestClient, db: Session, shelf: dict, message: str, yes: str, language: str, alias: str
) -> None:
    chat = Chat(client)
    chat.send(message, language=language)
    assert chat.step == "confirming_memory", chat.reply
    assert alias_rows(db) == []
    chat.send(yes, language=language)
    assert alias_rows(db) == [(shelf["maggi"]["id"], alias)]


def test_a_customer_alias_phrasing_still_means_the_customer(client: TestClient, db: Session, shelf: dict) -> None:
    ravi = register_with_aliases(client, "Ravi", "Teja")
    chat = Chat(client)
    chat.send("Ravi Teja is also called Ravva")
    assert chat.step == "confirming_alias"  # the Round 2 customer proposal, unchanged
    assert chat.last["proposal"]["kind"] == "alias"
    assert chat.last["proposal"]["customer"]["id"] == ravi["id"]
    assert alias_rows(db) == []


def test_unknown_product_proposes_nothing(client: TestClient, db: Session, shelf: dict) -> None:
    chat = Chat(client)
    chat.send("noodles means Magi")
    assert chat.step == "idle"
    assert "Maggi" in chat.reply  # a suggestion, never a choice
    assert alias_rows(db) == []


def test_several_matching_products_propose_nothing(client: TestClient, db: Session) -> None:
    good = create_product(client, "Good Day", "packet")
    marie = create_product(client, "Marie", "packet")
    client.post(f"/api/products/{good['id']}/aliases", json={"alias": "biscuit", "confirmed": True})
    legacy_product_alias(db, marie["id"], "biscuit")  # shared aliases exist only in older data now
    chat = Chat(client)
    chat.send("cookies means biscuit")
    assert chat.step == "idle"
    assert "Good Day" in chat.reply and "Marie" in chat.reply
    assert len(alias_rows(db)) == 2  # only the two set up above


def test_an_alias_that_is_another_products_name_is_refused(client: TestClient, db: Session, shelf: dict) -> None:
    chat = Chat(client)
    chat.send("Rice means Maggi")
    assert chat.step == "idle"
    assert "Rice" in chat.reply
    assert alias_rows(db) == []


@pytest.mark.parametrize("word", ["yes", "cash", "UPI", "udhaar", "haan", "paanch"])
def test_a_command_word_is_refused_as_an_alias(client: TestClient, db: Session, shelf: dict, word: str) -> None:
    chat = Chat(client)
    chat.send(f"{word} means Maggi")
    assert chat.step == "idle", chat.reply
    assert alias_rows(db) == []


@pytest.mark.parametrize(
    ("message", "language", "words"),
    [
        ("noodles means Maggi", "en", ("Yippee", "another product")),
        ("noodles matlab Maggi", "hi", ("Yippee", "दूसरे सामान")),
        ("नूडल्स मतलब Maggi", "hi", ("Yippee", "दूसरे सामान")),
        ("నూడుల్స్ అంటే Maggi", "te", ("Yippee", "వేరే సరుకు")),
        ("remember noodles as Maggi", "en", ("Yippee", "another product")),
        ("noodle means Maggi", "en", ("Yippee", "another product")),  # singular / plural count as one
    ],
)
def test_an_alias_of_another_product_is_rejected(
    client: TestClient, db: Session, shelf: dict, message: str, language: str, words: tuple[str, str]
) -> None:
    for alias in ("noodles", "नूडल्स", "నూడుల్స్"):
        client.post(f"/api/products/{shelf['yippee']['id']}/aliases", json={"alias": alias, "confirmed": True})
    before = alias_rows(db)
    chat = Chat(client)
    chat.send(message, language=language)
    for word in words:
        assert word in chat.reply, chat.reply
    assert chat.step == "idle" and chat.last["proposal"] is None
    chat.send("yes", language=language)  # a yes afterwards confirms nothing
    assert alias_rows(db) == before
    assert len([e for e in audit_actions(client) if e["action"] == "product.alias_added"]) == 3  # the API ones


def test_an_alias_of_an_inactive_product_is_rejected_too(client: TestClient, db: Session, shelf: dict) -> None:
    client.post(f"/api/products/{shelf['yippee']['id']}/aliases", json={"alias": "noodles", "confirmed": True})
    client.patch(f"/api/products/{shelf['yippee']['id']}", json={"is_active": False})
    chat = Chat(client)
    chat.send("noodles means Maggi")
    assert chat.step == "idle" and "Yippee" in chat.reply
    assert alias_rows(db, shelf["maggi"]["id"]) == []  # it could be reactivated: never two owners


@pytest.mark.parametrize(
    ("message", "language", "word"),
    [("Rice matlab Maggi", "hi", "Rice"), ("Rice అంటే Maggi", "te", "Rice"), ("Yippee means Maggi", "en", "Yippee")],
)
def test_another_products_name_is_rejected_in_every_language(
    client: TestClient, db: Session, shelf: dict, message: str, language: str, word: str
) -> None:
    chat = Chat(client)
    chat.send(message, language=language)
    assert chat.step == "idle" and word in chat.reply
    assert alias_rows(db) == []


@pytest.mark.parametrize(
    ("message", "language"),
    [("हाँ मतलब Maggi", "hi"), ("नकद मतलब Maggi", "hi"), ("అవును అంటే Maggi", "te"), ("UPI ante Maggi", "te")],
)
def test_a_command_word_is_rejected_in_every_language(
    client: TestClient, db: Session, shelf: dict, message: str, language: str
) -> None:
    chat = Chat(client)
    chat.send(message, language=language)
    assert chat.step == "idle", chat.reply
    assert chat.last["proposal"] is None
    assert alias_rows(db) == []


def test_a_conflict_created_before_the_yes_saves_nothing(client: TestClient, db: Session, shelf: dict) -> None:
    chat = Chat(client)
    chat.send("noodles means Maggi")
    assert chat.step == "confirming_memory"
    # Meanwhile the alias is given to Yippee (through the alias API, which accepts it: Maggi does not
    # have it yet; the pending chat proposal saved nothing).
    added = client.post(f"/api/products/{shelf['yippee']['id']}/aliases", json={"alias": "noodles", "confirmed": True})
    assert added.status_code == 201
    chat.send("yes")
    assert "Yippee" in chat.reply
    assert alias_rows(db, shelf["maggi"]["id"]) == []
    assert chat.step == "idle"


def test_shared_aliases_from_older_data_are_listed_never_picked(
    client: TestClient, db: Session, shelf: dict
) -> None:
    # Since Day 2 neither the chat nor the API can give two products one alias, but a database
    # from before may hold such a pair. The chat never picks between them.
    client.post(f"/api/products/{shelf['maggi']['id']}/aliases", json={"alias": "noodles", "confirmed": True})
    legacy_product_alias(db, shelf["yippee"]["id"], "noodles")
    chat = Chat(client)
    body = chat.send("How many noodles are left?")
    assert {p["name"] for p in body["result"]["products"]} == {"Maggi", "Yippee"}
    chat.send("cash sale of 2 packets noodles for 30")
    assert not chat.action["preview"].get("lines")


@pytest.mark.parametrize(
    ("message", "cancel", "language"),
    [("noodles means Maggi", "cancel", "en"), ("noodles matlab Maggi", "रद्द", "hi"),
     ("नूडल्स मतलब Maggi", "नहीं", "hi"), ("నూడుల్స్ అంటే Maggi", "రద్దు", "te"),
     ("నూడుల్స్ అంటే Maggi", "వద్దు", "te")],
)
def test_cancelling_a_proposal_saves_nothing_in_every_language(
    client: TestClient, db: Session, shelf: dict, message: str, cancel: str, language: str
) -> None:
    chat = Chat(client)
    chat.send(message, language=language)
    assert chat.step == "confirming_memory"
    chat.send(cancel, language=language)
    assert chat.step == "idle"
    assert alias_rows(db) == []
    chat.send("yes", language=language)  # a later yes revives nothing
    assert alias_rows(db) == []
    assert not [e for e in audit_actions(client) if e["action"] == "product.alias_added"]


def test_a_duplicate_on_the_same_product_is_already_remembered(client: TestClient, db: Session, shelf: dict) -> None:
    chat = Chat(client)
    chat.send("noodles means Maggi")
    chat.send("yes")
    chat.send("noodles means Maggi")
    assert chat.step == "idle"
    assert "already" in chat.reply.lower()
    chat.send("Maggi means Maggi")
    assert chat.step == "idle"
    assert alias_rows(db) == [(shelf["maggi"]["id"], "Noodles")]
    assert len([e for e in audit_actions(client) if e["action"] == "product.alias_added"]) == 1


def test_an_inactive_product_is_not_proposed(client: TestClient, db: Session, shelf: dict) -> None:
    client.patch(f"/api/products/{shelf['maggi']['id']}", json={"is_active": False})
    chat = Chat(client)
    chat.send("noodles means Maggi")
    assert chat.step == "idle"
    assert alias_rows(db) == []


def test_a_product_deactivated_before_the_yes_saves_nothing(client: TestClient, db: Session, shelf: dict) -> None:
    chat = Chat(client)
    chat.send("noodles means Maggi")
    client.patch(f"/api/products/{shelf['maggi']['id']}", json={"is_active": False})
    chat.send("yes")
    assert alias_rows(db) == []
    assert chat.step == "idle"


# --- Reuse in later conversations --------------------------------------------------------------


def test_the_alias_is_reused_in_a_new_conversation_and_never_confirms_a_sale(
    client: TestClient, db: Session, shelf: dict
) -> None:
    chat = Chat(client)
    chat.send("noodles means Maggi")
    chat.send("yes")

    later = Chat(client)
    body = later.send("How many noodles are left?")
    assert body["result"]["products"][0]["name"] == "Maggi"
    assert body["result"]["products"][0]["stock_milli"] == 20_000

    later.send("cash sale of 2 packets noodles for 30")
    line = later.action["preview"]["lines"][0]
    assert line["product"]["name"] == "Maggi" and line["quantity_milli"] == 2_000
    assert ledger_count(client) == 0  # the preview only: nothing saved
    later.send("no")
    assert ledger_count(client) == 0
    assert later.action is None


def test_a_chat_purchase_uses_the_alias_and_still_needs_confirmation(
    client: TestClient, db: Session, shelf: dict
) -> None:
    chat = Chat(client)
    chat.send("noodles means Maggi")
    chat.send("yes")
    later = Chat(client)
    later.send("I bought 10 packets noodles from Sharma Traders for 100")
    later.send("100")
    later.send("cash")
    preview = later.last["pending_purchase"]["preview"]
    assert preview["lines"][0]["product"]["name"] == "Maggi"
    try:
        assert db.execute(text("SELECT COUNT(*) FROM purchases")).scalar_one() == 0
    finally:
        db.rollback()


# --- What do you remember? ---------------------------------------------------------------------


def test_get_memory_lists_product_and_customer_aliases(client: TestClient, shelf: dict) -> None:
    ravi = register_with_aliases(client, "Ravi", "Teja", aliases=[("first", "రవి")])
    client.post(f"/api/products/{shelf['maggi']['id']}/aliases", json={"alias": "noodles", "confirmed": True})
    body = memory(client)
    assert [(p["alias"], p["product"]["name"]) for p in body["products"]] == [("noodles", "Maggi")]
    product = body["products"][0]
    assert set(product) >= {"alias_id", "alias", "language", "product"}
    assert set(product["product"]) >= {"id", "code", "name"}
    assert [(c["alias"], c["name_part"], c["customer"]["full_name"]) for c in body["customers"]] == [
        ("రవి", "first", "Ravi Teja")
    ]
    assert body["customers"][0]["customer"]["id"] == ravi["id"]
    assert body["customers"][0]["language"] == "te"


def test_get_memory_is_empty_for_a_new_shop(client: TestClient) -> None:
    assert memory(client) == {"products": [], "customers": []}


def test_get_memory_shows_only_the_session_shop(client: TestClient, shelf: dict) -> None:
    register_with_aliases(client, "Ravi", "Teja", aliases=[("first", "రవి")])
    client.post(f"/api/products/{shelf['maggi']['id']}/aliases", json={"alias": "noodles", "confirmed": True})
    other = new_shop(client)
    assert memory(client, other) == {"products": [], "customers": []}
    assert len(memory(client)["products"]) == 1  # shop 1 still sees its own


def test_get_memory_refuses_a_spoofed_shop_and_a_signed_out_client(
    client: TestClient, anonymous_client: TestClient
) -> None:
    other = new_shop(client)
    response = client.get("/api/memory", headers={"X-Shop-Id": str(other)})
    assert response.status_code == 403 and error_code(response) == "SHOP_ACCESS_DENIED"
    response = anonymous_client.get("/api/memory")
    assert response.status_code == 401 and error_code(response) == "NOT_AUTHENTICATED"


@pytest.mark.parametrize(
    ("message", "language"),
    [("What do you remember?", "en"), ("याद किए नाम दिखाओ", "hi"), ("గుర్తుంచుకున్న పేర్లు చూపించు", "te")],
)
def test_the_chat_lists_memories_and_changes_nothing(
    client: TestClient, db: Session, shelf: dict, message: str, language: str
) -> None:
    register_with_aliases(client, "Ravi", "Teja", aliases=[("first", "రవి")])
    client.post(f"/api/products/{shelf['maggi']['id']}/aliases", json={"alias": "noodles", "confirmed": True})
    db.rollback()
    before = business_snapshot(db)
    chat = Chat(client)
    body = chat.send(message, language=language)
    # The list is the reply text only: the frozen frontend would draw an unknown result as the daily
    # summary card (and fail), so no `result` is sent. GET /api/memory carries the data.
    assert body["result"] is None
    assert '"noodles" → Maggi (P-0001)' in chat.reply
    assert '"రవి" → Ravi Teja (C-0001)' in chat.reply
    assert chat.step == "idle"
    assert business_snapshot(db) == before


def test_the_chat_says_when_nothing_is_remembered(client: TestClient) -> None:
    chat = Chat(client)
    body = chat.send("What do you remember?")
    assert body["result"] is None
    assert "don't remember any names yet" in chat.reply
    assert chat.step == "idle"


# --- Forget -------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("message", "yes", "language"),
    [("forget noodles", "yes", "en"), ("noodles भूल जाओ", "हाँ", "hi"), ("noodles marchipo", "avunu", "te")],
)
def test_forget_needs_a_yes_and_keeps_the_audit(
    client: TestClient, db: Session, shelf: dict, message: str, yes: str, language: str
) -> None:
    client.post(f"/api/products/{shelf['maggi']['id']}/aliases", json={"alias": "noodles", "confirmed": True})
    chat = Chat(client)
    chat.send(message, language=language)
    assert chat.step == "confirming_memory"
    assert "Maggi" in chat.reply
    assert len(alias_rows(db)) == 1  # nothing removed before yes
    chat.send(yes, language=language)
    assert alias_rows(db) == []
    assert chat.step == "idle"
    removed = [e for e in audit_actions(client) if e["action"] == "product.alias_removed"]
    assert len(removed) == 1 and removed[0]["before"]["alias"] == "noodles"
    # The added event is still there: the audit log is append-only.
    assert [e for e in audit_actions(client) if e["action"] == "product.alias_added"]
    # It is really forgotten: a later question does not find the product by it.
    later = Chat(client)
    assert later.send("How many noodles are left?")["result"]["total_count"] == 0


def test_forget_then_no_keeps_the_alias(client: TestClient, db: Session, shelf: dict) -> None:
    client.post(f"/api/products/{shelf['maggi']['id']}/aliases", json={"alias": "noodles", "confirmed": True})
    chat = Chat(client)
    chat.send("forget noodles")
    chat.send("no")
    assert len(alias_rows(db)) == 1
    assert chat.step == "idle"
    assert not [e for e in audit_actions(client) if e["action"] == "product.alias_removed"]


def test_forget_an_unknown_alias_proposes_nothing(client: TestClient, db: Session, shelf: dict) -> None:
    chat = Chat(client)
    chat.send("forget noodles")
    assert chat.step == "idle"
    assert "noodles" in chat.reply.lower()


def test_forget_lists_every_product_with_that_alias(client: TestClient, db: Session, shelf: dict) -> None:
    client.post(f"/api/products/{shelf['maggi']['id']}/aliases", json={"alias": "noodles", "confirmed": True})
    legacy_product_alias(db, shelf["yippee"]["id"], "noodles")  # older data
    chat = Chat(client)
    chat.send("forget noodles")
    assert "Maggi" in chat.reply and "Yippee" in chat.reply
    chat.send("yes")
    assert alias_rows(db) == []


def test_forget_a_customer_alias(client: TestClient, db: Session) -> None:
    ravi = register_with_aliases(client, "Ravi", "Teja", aliases=[("first", "Ravva")])
    chat = Chat(client)
    chat.send("forget Ravva")
    assert "Ravi Teja" in chat.reply
    chat.send("yes")
    assert client.get(f"/api/customers/{ravi['id']}").json()["aliases"] == []
    removed = [e for e in audit_actions(client) if e["action"] == "customer.alias_removed"]
    assert len(removed) == 1


def test_another_shop_cannot_forget_shop_ones_alias(client: TestClient, db: Session, shelf: dict) -> None:
    client.post(f"/api/products/{shelf['maggi']['id']}/aliases", json={"alias": "noodles", "confirmed": True})
    other = new_shop(client)
    chat = Chat(client, other)
    chat.send("forget noodles")
    assert chat.step == "idle"
    chat.send("yes")
    assert len(alias_rows(db)) == 1


# --- Shop isolation ----------------------------------------------------------------------------


def test_another_shop_cannot_use_or_see_shop_ones_alias(client: TestClient, db: Session, shelf: dict) -> None:
    chat = Chat(client)
    chat.send("noodles means Maggi")
    chat.send("yes")
    other = new_shop(client)
    theirs = create_product(client, "Maggi", "packet", shop=other)
    their_chat = Chat(client, other)
    body = their_chat.send("How many noodles are left?")
    assert body["result"]["total_count"] == 0
    their_chat.send("What do you remember?")
    assert "→" not in their_chat.reply and "don't remember any names yet" in their_chat.reply
    # They can teach their own shop the same word; it belongs to their product only.
    their_chat.send("noodles means Maggi")
    their_chat.send("yes")
    rows = alias_rows(db)
    assert sorted(rows) == sorted([(shelf["maggi"]["id"], "Noodles"), (theirs["id"], "Noodles")])
    assert [p["product"]["id"] for p in memory(client, other)["products"]] == [theirs["id"]]
    assert [p["product"]["id"] for p in memory(client)["products"]] == [shelf["maggi"]["id"]]


def test_customer_aliases_are_reused_across_conversations_and_isolated(client: TestClient) -> None:
    ravi = register_with_aliases(client, "Ravi", "Teja", aliases=[("first", "రవి")])
    credit_sale(client, ravi["id"], 300)
    body = Chat(client).send("రవి బాకీ ఎంత?")
    assert body["result"]["customer"]["id"] == ravi["id"]
    assert body["result"]["balance_paise"] == 30_000
    other = new_shop(client)
    body = Chat(client, other).send("రవి బాకీ ఎంత?")
    assert body["result"] is None  # shop 2 has no such customer


# --- Memory never disturbs a sale in progress ---------------------------------------------------


def test_memory_mid_sale_keeps_the_sale_and_never_confirms_it(client: TestClient, db: Session, shelf: dict) -> None:
    chat = Chat(client)
    chat.send("cash sale of 120")
    action_id = chat.action_id
    assert chat.step == "awaiting_confirmation"

    body = chat.send("What do you remember?")
    assert body["result"] is None and "remember" in chat.reply
    assert chat.step == "awaiting_confirmation" and chat.action_id == action_id

    chat.send("noodles means Maggi")
    assert chat.step == "confirming_memory"
    body = chat.send("yes")  # this yes is for the alias only
    assert body["transaction"] is None
    assert alias_rows(db) == [(shelf["maggi"]["id"], "Noodles")]
    assert ledger_count(client) == 0
    assert chat.step == "awaiting_confirmation" and chat.action_id == action_id

    body = chat.send("yes")  # now the sale
    assert body["transaction"]["total_paise"] == 12_000
    assert ledger_count(client) == 1


def test_declining_a_memory_mid_sale_keeps_the_sale(client: TestClient, db: Session, shelf: dict) -> None:
    chat = Chat(client)
    chat.send("cash sale of 120")
    action_id = chat.action_id
    chat.send("noodles means Maggi")
    chat.send("no")  # declines the alias, not the sale
    assert alias_rows(db) == []
    assert chat.step == "awaiting_confirmation" and chat.action_id == action_id
    assert ledger_count(client) == 0


def test_an_entry_in_progress_is_asked_again_after_the_memory(client: TestClient, shelf: dict) -> None:
    ramesh = register_with_aliases(client, "Ramesh", "Kumar")
    credit_sale(client, ramesh["id"], 1000)
    chat = Chat(client)
    chat.send("Ramesh paid 800")  # cash or UPI was not said: the chat asks (D-01)
    assert chat.step == "collecting"
    before = ledger_count(client)
    chat.send("noodles means Maggi")
    chat.send("yes")
    assert chat.step == "collecting"
    assert "UPI" in chat.reply  # the method question is asked again
    assert chat.last["pending_action"] is None
    assert ledger_count(client) == before


def test_a_new_request_drops_an_unconfirmed_memory(client: TestClient, db: Session, shelf: dict) -> None:
    chat = Chat(client)
    chat.send("noodles means Maggi")
    chat.send("cash sale of 120")
    assert chat.step == "awaiting_confirmation"
    chat.send("yes")
    assert alias_rows(db) == []  # the yes confirmed the sale, never the dropped alias
    assert ledger_count(client) == 1


@pytest.mark.parametrize(
    ("text", "language"),
    [("noodles matlab Maggi hai", "hi"), ("noodles bhool jao", "hi"), ("noodles ante Maggi ivvala", "te"),
     ("Ravindra Rao ko Ravi bhaiya bhi kehte hain", "hi")],
)
def test_romanized_memory_words_choose_the_reply_language(text: str, language: str) -> None:
    from app.modules.assistant.nlu.language import detect

    assert detect(text).language == language


@pytest.mark.parametrize(
    ("message", "answer", "language"),
    [("forget noodles", "cancel", "en"), ("noodles भूल जाओ", "नहीं", "hi"), ("noodles bhool jao", "रद्द", "hi"),
     ("నూడుల్స్ మర్చిపో", "వద్దు", "te"), ("noodles marchipo", "రద్దు", "te")],
)
def test_cancelling_a_forget_keeps_the_alias_in_every_language(
    client: TestClient, db: Session, shelf: dict, message: str, answer: str, language: str
) -> None:
    for alias in ("noodles", "నూడుల్స్"):
        client.post(f"/api/products/{shelf['maggi']['id']}/aliases", json={"alias": alias, "confirmed": True})
    chat = Chat(client)
    chat.send(message, language=language)
    assert chat.step == "confirming_memory"
    chat.send(answer, language=language)
    assert chat.step == "idle"
    assert len(alias_rows(db)) == 2
    assert not [e for e in audit_actions(client) if e["action"] == "product.alias_removed"]


# --- The alias API enforces the same rule (user decision, 2026-12-11) ---------------------------


def post_alias(client: TestClient, product_id: int, alias: str, shop: int | None = None) -> Any:
    return client.post(
        f"/api/products/{product_id}/aliases", json={"alias": alias, "confirmed": True}, headers=headers(shop)
    )


@pytest.mark.parametrize("alias", ["noodles", "Noodles", "noodle", "NOODLES."])
def test_the_api_refuses_another_products_alias(client: TestClient, db: Session, shelf: dict, alias: str) -> None:
    assert post_alias(client, shelf["yippee"]["id"], "noodles").status_code == 201
    response = post_alias(client, shelf["maggi"]["id"], alias)
    assert response.status_code == 409 and error_code(response) == "ALIAS_TAKEN"
    assert "Yippee" in response.json()["error"]["message"]
    assert response.json()["error"]["details"]["other_product_id"] == shelf["yippee"]["id"]
    assert alias_rows(db, shelf["maggi"]["id"]) == []
    assert len([e for e in audit_actions(client) if e["action"] == "product.alias_added"]) == 1


@pytest.mark.parametrize("alias", ["Rice", "rice", "Yippee", "yippees"])
def test_the_api_refuses_another_products_name(client: TestClient, db: Session, shelf: dict, alias: str) -> None:
    response = post_alias(client, shelf["maggi"]["id"], alias)
    assert response.status_code == 409 and error_code(response) == "ALIAS_IS_PRODUCT_NAME"
    assert alias_rows(db) == []


def test_the_api_refuses_an_inactive_products_name_and_alias(client: TestClient, db: Session, shelf: dict) -> None:
    assert post_alias(client, shelf["yippee"]["id"], "noodles").status_code == 201
    client.patch(f"/api/products/{shelf['yippee']['id']}", json={"is_active": False})
    assert error_code(post_alias(client, shelf["maggi"]["id"], "noodles")) == "ALIAS_TAKEN"
    assert error_code(post_alias(client, shelf["maggi"]["id"], "Yippee")) == "ALIAS_IS_PRODUCT_NAME"
    assert alias_rows(db, shelf["maggi"]["id"]) == []


@pytest.mark.parametrize("alias", ["yes", "no", "cancel", "cash", "UPI", "udhaar", "500", "paanch", "हाँ", "नकद",
                                   "అవును", "రద్దు"])
def test_the_api_refuses_command_words(client: TestClient, db: Session, shelf: dict, alias: str) -> None:
    response = post_alias(client, shelf["maggi"]["id"], alias)
    assert response.status_code == 422 and error_code(response) == "ALIAS_RESERVED_WORD"
    assert alias_rows(db) == []


def test_the_api_still_accepts_a_free_alias_and_refuses_a_duplicate(client: TestClient, db: Session, shelf: dict) -> None:
    assert post_alias(client, shelf["maggi"]["id"], "noodles").status_code == 201
    assert error_code(post_alias(client, shelf["maggi"]["id"], "Noodles")) == "ALIAS_ALREADY_KNOWN"
    assert alias_rows(db) == [(shelf["maggi"]["id"], "noodles")]


def test_another_shops_alias_never_conflicts(client: TestClient, db: Session, shelf: dict) -> None:
    assert post_alias(client, shelf["yippee"]["id"], "noodles").status_code == 201
    other = new_shop(client)
    theirs = create_product(client, "Maggi", "packet", shop=other)
    assert post_alias(client, theirs["id"], "noodles", shop=other).status_code == 201
    # Nor does another shop's product name.
    assert post_alias(client, theirs["id"], "Rice", shop=other).status_code == 201



def test_the_chat_list_shows_at_most_ten_of_each_kind(client: TestClient) -> None:
    for i in range(12):
        product = create_product(client, f"Item {chr(65 + i)}", "packet")
        post_alias(client, product["id"], f"thing {chr(65 + i)}")
    chat = Chat(client)
    chat.send("What do you remember?")
    assert chat.reply.count("→") == 10
    assert "and 2 more" in chat.reply
    assert len(memory(client)["products"]) == 12  # the API lists all


# --- Product names may not be another product's alias (Day 2, user decision) -------------------


def post_product(client: TestClient, name: str, shop: int | None = None) -> Any:
    return client.post("/api/products", json={"name": name, "unit": "packet"}, headers=headers(shop))


def table_counts(db: Session) -> tuple[int, int, int]:
    try:
        return tuple(  # type: ignore[return-value]
            db.execute(text(f"SELECT COUNT(*) FROM {t}")).scalar_one()
            for t in ("products", "product_aliases", "audit_events")
        )
    finally:
        db.rollback()


@pytest.mark.parametrize("name", ["noodles", "Noodles", "NOODLES.", "noodle"])
def test_a_new_product_may_not_be_named_after_another_products_alias(
    client: TestClient, db: Session, shelf: dict, name: str
) -> None:
    assert post_alias(client, shelf["maggi"]["id"], "noodles").status_code == 201
    before = table_counts(db)
    response = post_product(client, name)
    assert response.status_code == 409 and error_code(response) == "PRODUCT_NAME_IS_ALIAS"
    assert "Maggi" in response.json()["error"]["message"]
    assert response.json()["error"]["details"]["product_id"] == shelf["maggi"]["id"]
    assert table_counts(db) == before  # no product, no alias, no audit event


def test_renaming_a_product_to_another_products_alias_is_refused(client: TestClient, db: Session, shelf: dict) -> None:
    assert post_alias(client, shelf["maggi"]["id"], "noodles").status_code == 201
    before = table_counts(db)
    response = client.patch(f"/api/products/{shelf['yippee']['id']}", json={"name": "Noodles", "selling_price_paise": 1500})
    assert response.status_code == 409 and error_code(response) == "PRODUCT_NAME_IS_ALIAS"
    assert table_counts(db) == before
    yippee = client.get(f"/api/products/{shelf['yippee']['id']}").json()
    assert yippee["name"] == "Yippee" and yippee["selling_price_paise"] is None  # nothing partly applied


def test_an_inactive_products_alias_also_reserves_the_name(client: TestClient, db: Session, shelf: dict) -> None:
    assert post_alias(client, shelf["yippee"]["id"], "noodles").status_code == 201
    client.patch(f"/api/products/{shelf['yippee']['id']}", json={"is_active": False})
    assert error_code(post_product(client, "Noodles")) == "PRODUCT_NAME_IS_ALIAS"


def test_valid_creation_and_rename_still_work(client: TestClient, db: Session, shelf: dict) -> None:
    assert post_alias(client, shelf["maggi"]["id"], "noodles").status_code == 201
    created = post_product(client, "Top Ramen")
    assert created.status_code == 201
    renamed = client.patch(f"/api/products/{created.json()['id']}", json={"name": "Top Ramen Curry"})
    assert renamed.status_code == 200 and renamed.json()["name"] == "Top Ramen Curry"
    # A product may take its OWN alias as its name, and a case-only rename is not a new name.
    assert client.patch(f"/api/products/{shelf['maggi']['id']}", json={"name": "Noodles"}).status_code == 200
    assert client.patch(f"/api/products/{shelf['rice']['id']}", json={"name": "RICE"}).status_code == 200
    # The existing name rule is unchanged: two products can't share a name.
    assert error_code(post_product(client, "yippee")) == "PRODUCT_NAME_EXISTS"


def test_another_shops_alias_never_blocks_a_name(client: TestClient, shelf: dict) -> None:
    assert post_alias(client, shelf["maggi"]["id"], "noodles").status_code == 201
    other = new_shop(client)
    assert post_product(client, "Noodles", shop=other).status_code == 201
    theirs = post_product(client, "Ramen", shop=other).json()
    renamed = client.patch(f"/api/products/{theirs['id']}", json={"name": "Maggi"}, headers=headers(other))
    assert renamed.status_code == 200  # shop 1's name doesn't matter either


def test_a_historical_name_and_alias_pair_stays_safe_and_editable(client: TestClient, db: Session, shelf: dict) -> None:
    # An older database may already have a product named like another product's alias.
    noodles = create_product(client, "Noodles", "packet")
    legacy_product_alias(db, shelf["maggi"]["id"], "noodles")
    # Nothing is altered or deleted; a question lists both and never picks one.
    body = Chat(client).send("How many noodles are left?")
    assert {p["name"] for p in body["result"]["products"]} == {"Maggi", "Noodles"}
    chat = Chat(client)
    chat.send("cash sale of 2 packets noodles for 30")
    assert not chat.action["preview"].get("lines")
    # Fields other than the name can still be edited on both products.
    assert client.patch(f"/api/products/{noodles['id']}", json={"selling_price_paise": 1200}).status_code == 200
    assert client.patch(f"/api/products/{shelf['maggi']['id']}", json={"low_stock_threshold_milli": 5000}).status_code == 200
    assert len(alias_rows(db, shelf["maggi"]["id"])) == 1


def test_tapping_confirm_on_the_sale_never_saves_an_open_memory(client: TestClient, db: Session, shelf: dict) -> None:
    chat = Chat(client)
    chat.send("cash sale of 120")
    action_id = chat.action_id
    chat.send("noodles means Maggi")
    assert chat.step == "confirming_memory"
    body = chat.confirm(action_id)  # an explicit tap on the sale's own Confirm button
    assert body["transaction"]["total_paise"] == 12_000
    assert alias_rows(db) == []  # the tap confirmed the sale only
    chat.refresh()
    assert chat.step == "idle"  # the tap ended the conversation's work; the memory question is dropped
    chat.send("yes")
    assert alias_rows(db) == [] and not chat.reply.startswith("Saved")
    assert ledger_count(client) == 1
