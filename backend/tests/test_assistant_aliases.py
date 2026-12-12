"""Milestone 2C: remembering how the shopkeeper says a customer's name.

A spelling is saved as a verified alias only after an explicit yes (typed or tapped).
Duplicates are never saved, and a spelling shared with another customer is warned about and
still asks which customer is meant: an alias never resolves an ambiguous name silently."""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.modules.assistant.locales import en, hi, te
from tests.api import error_code
from tests.assistant_helpers import Chat, business_snapshot, ledger_count, register_with_aliases
from tests.api import new_shop
from tests.api import headers as api_headers


@pytest.fixture
def ravindra(client: TestClient) -> dict[str, Any]:
    return register_with_aliases(client, "Ravindra", "Rao")


def aliases_of(client: TestClient, customer_id: int, shop: int | None = None) -> list[tuple[str, str]]:
    headers = api_headers(shop)
    body = client.get(f"/api/customers/{customer_id}", headers=headers).json()
    return [(a["name_part"], a["alias"]) for a in body["aliases"]]


def sale_for_ravindra(chat: Chat) -> None:
    chat.send("Ravindra took goods worth 100 on credit")
    chat.send("yes")


def test_alias_is_proposed_then_saved_on_yes(client: TestClient, db: Session, ravindra: dict) -> None:
    chat = Chat(client)
    sale_for_ravindra(chat)
    before = business_snapshot(db)
    chat.send("we call him Ravi anna")
    assert chat.step == "confirming_alias"
    assert chat.reply == en.ask_remember_alias("Ravi", "Ravindra Rao", "C-0001")
    proposal = chat.last["proposal"]
    assert proposal["kind"] == "alias"
    assert proposal["customer"]["id"] == ravindra["id"]
    assert proposal["aliases"] == [{"name_part": "first", "alias": "Ravi"}]  # "anna" removed
    assert chat.last["offer"]["type"] == "remember_alias"
    assert business_snapshot(db) == before  # nothing saved yet
    chat.send("yes")
    assert chat.reply == en.alias_saved("Ravi", "Ravindra Rao")
    assert aliases_of(client, ravindra["id"]) == [("first", "Ravi")]
    assert chat.step == "idle" and chat.last["proposal"] is None
    assert ledger_count(client) == 1  # the yes saved only the alias


def test_saved_alias_identifies_the_customer(client: TestClient, ravindra: dict) -> None:
    chat = Chat(client)
    sale_for_ravindra(chat)
    chat.send("we call him Ravi")
    chat.send("yes")
    chat.send("Ravi took goods worth 50 on credit")
    assert chat.action["preview"]["customer"]["id"] == ravindra["id"]


def test_alias_confirmed_by_tapping_the_card(client: TestClient, ravindra: dict) -> None:
    chat = Chat(client)
    sale_for_ravindra(chat)
    chat.send("we call him Ravi")
    body = chat.select("remember_alias", ravindra["id"])
    assert aliases_of(client, ravindra["id"]) == [("first", "Ravi")]
    assert body["conversation"]["turns"][-2]["text"] == "[Remember this spelling]"


def test_alias_declined_saves_nothing(client: TestClient, db: Session, ravindra: dict) -> None:
    chat = Chat(client)
    sale_for_ravindra(chat)
    before = business_snapshot(db)
    chat.send("we call him Ravi")
    chat.send("no")
    assert chat.reply == en.ALIAS_NOT_SAVED
    assert chat.step == "idle"
    assert business_snapshot(db) == before


def test_alias_declined_by_tapping_no(client: TestClient, db: Session, ravindra: dict) -> None:
    chat = Chat(client)
    sale_for_ravindra(chat)
    before = business_snapshot(db)
    chat.send("we call him Ravi")
    response = client.post(
        f"/api/assistant/conversations/{chat.id}/messages",
        json={"selection": {"offer_id": chat.last["offer"]["offer_id"], "type": "decline"}},
    )
    assert response.status_code == 200, response.text
    assert business_snapshot(db) == before


def test_unclear_answer_asks_again(client: TestClient, ravindra: dict) -> None:
    chat = Chat(client)
    sale_for_ravindra(chat)
    chat.send("we call him Ravi")
    chat.send("hmm maybe")
    assert chat.reply == en.ALIAS_REASK
    assert chat.step == "confirming_alias"
    assert chat.last["offer"]["type"] == "remember_alias"  # the card is offered again


def test_new_request_drops_the_unconfirmed_alias(client: TestClient, db: Session, ravindra: dict) -> None:
    chat = Chat(client)
    sale_for_ravindra(chat)
    chat.send("we call him Ravi")
    chat.send("Ravindra took goods worth 70 on credit")
    assert en.ALIAS_NOT_SAVED in chat.reply
    assert chat.action["preview"]["total_paise"] == 7_000
    assert aliases_of(client, ravindra["id"]) == []


def test_existing_spelling_is_not_proposed_again(client: TestClient, ravindra: dict) -> None:
    chat = Chat(client)
    sale_for_ravindra(chat)
    chat.send("we call him Ravi")
    chat.send("yes")
    chat.send("we call him Ravi")
    assert chat.reply == en.alias_exists("Ravi", "Ravindra Rao")
    assert chat.step == "idle" and chat.last["proposal"] is None
    chat.send("we call him Ravindra")  # the canonical name itself
    assert chat.reply == en.alias_exists("Ravindra", "Ravindra Rao")
    assert aliases_of(client, ravindra["id"]) == [("first", "Ravi")]


def test_spelling_saved_meanwhile_is_not_duplicated(client: TestClient, ravindra: dict) -> None:
    chat = Chat(client)
    sale_for_ravindra(chat)
    chat.send("we call him Ravi")
    # The same spelling is added on the Customers screen before the shopkeeper says yes.
    added = client.post(
        f"/api/customers/{ravindra['id']}/aliases", json={"name_part": "first", "alias": "Ravi", "confirmed": True}
    )
    assert added.status_code == 201
    chat.send("yes")
    assert chat.reply == en.alias_exists("Ravi", "Ravindra Rao")
    assert aliases_of(client, ravindra["id"]) == [("first", "Ravi")]


def test_shared_alias_is_warned_and_never_resolves_silently(client: TestClient, ravindra: dict) -> None:
    other = register_with_aliases(client, "Ravi", "Kumar")
    chat = Chat(client)
    sale_for_ravindra(chat)
    chat.send("we call him Ravi")
    assert en.alias_shared("Ravi", "Ravi Kumar (C-0002)") in chat.reply
    assert [c["id"] for c in chat.last["proposal"]["shared_with"]] == [other["id"]]
    chat.send("yes")
    chat.send("How much does Ravi owe me?")
    assert chat.last["offer"]["type"] == "candidate"  # both customers answer to "Ravi"
    assert {c["id"] for c in chat.last["offer"]["customers"]} == {ravindra["id"], other["id"]}


def test_customer_named_in_the_alias_sentence(client: TestClient, ravindra: dict) -> None:
    chat = Chat(client)
    chat.send("Ravindra Rao is also called Ravi")
    assert chat.last["proposal"]["customer"]["id"] == ravindra["id"]
    chat.send("yes")
    assert aliases_of(client, ravindra["id"]) == [("first", "Ravi")]


def test_remember_x_as_customer(client: TestClient, ravindra: dict) -> None:
    chat = Chat(client)
    chat.send("remember Ravi as Ravindra Rao")
    chat.send("yes")
    assert aliases_of(client, ravindra["id"]) == [("first", "Ravi")]


def test_hindi_alias(client: TestClient, ravindra: dict) -> None:
    chat = Chat(client)
    chat.send("Ravindra Rao ko Ravi bhaiya bhi kehte hain")
    assert chat.last["language"] == "hi"
    assert chat.reply == hi.ask_remember_alias("Ravi", "Ravindra Rao", "C-0001")
    chat.send("हाँ")
    assert chat.reply == hi.alias_saved("Ravi", "Ravindra Rao")
    assert aliases_of(client, ravindra["id"]) == [("first", "Ravi")]


def test_telugu_alias_from_context(client: TestClient, ravindra: dict) -> None:
    chat = Chat(client)
    sale_for_ravindra(chat)
    chat.send("రవి అన్న అని పిలుస్తాం")
    assert chat.last["language"] == "te"
    assert chat.reply == te.ask_remember_alias("రవి", "Ravindra Rao", "C-0001")
    chat.send("అవును")
    assert aliases_of(client, ravindra["id"]) == [("first", "రవి")]
    chat.send("రవి 200 సరుకులు తీసుకున్నాడు, మొత్తం అప్పు")
    assert chat.action["preview"]["customer"]["id"] == ravindra["id"]


def test_alias_without_a_known_customer_asks_who(client: TestClient, db: Session, ravindra: dict) -> None:
    before = business_snapshot(db)
    chat = Chat(client)
    chat.send("we call him Ravi")
    assert chat.reply == en.ALIAS_WHO
    assert chat.step == "idle" and chat.last["proposal"] is None
    chat.send("Mahesh Babu is also called Ravi")  # nobody by that name
    assert chat.reply == en.ALIAS_WHO
    assert business_snapshot(db) == before


def test_alias_target_is_shop_scoped(client: TestClient, ravindra: dict) -> None:
    shop = new_shop(client, "Second shop")
    chat = Chat(client, shop=shop)
    chat.send("Ravindra Rao is also called Ravi")
    assert chat.reply == en.ALIAS_WHO
    assert aliases_of(client, ravindra["id"]) == []


# --- "remember this spelling" after a suggestion tap ------------------------------------


def test_remember_the_spelling_typed_before_a_suggestion_tap(client: TestClient) -> None:
    suresh = register_with_aliases(client, "Suresh", "Reddy")  # no Telugu spelling saved
    chat = Chat(client)
    chat.send("సురేష్ 300 సరుకులు తీసుకున్నాడు, మొత్తం అప్పు")
    assert chat.last["offer"]["type"] == "suggestion"
    chat.select("suggestion", suresh["id"])
    assert te.remember_hint("సురేష్") in chat.reply
    assert aliases_of(client, suresh["id"]) == []  # the tap saved nothing
    action_id = chat.action_id

    chat.send("ఈ పేరు గుర్తుపెట్టుకో")
    assert chat.step == "confirming_alias"
    assert chat.reply == te.ask_remember_alias("సురేష్", "Suresh Reddy", "C-0001")
    assert chat.action_id == action_id  # the sale is still waiting, untouched

    chat.send("అవును")  # this yes answers the alias question only
    assert aliases_of(client, suresh["id"]) == [("first", "సురేష్")]
    assert ledger_count(client) == 0
    assert chat.step == "awaiting_confirmation" and chat.action_id == action_id
    assert te.CONFIRM_REASK in chat.reply

    chat.send("అవును")  # now the sale
    assert ledger_count(client) == 1
    chat.send("సురేష్ 100 సరుకులు తీసుకున్నాడు, మొత్తం అప్పు")
    assert chat.action["preview"]["customer"]["id"] == suresh["id"]  # found directly now
    assert chat.last["offer"] is None


def test_remember_spelling_in_english(client: TestClient) -> None:
    suresh = register_with_aliases(client, "Suresh", "Reddy")
    chat = Chat(client)
    chat.send("Sooresh took goods worth 300 on credit")
    chat.select("suggestion", suresh["id"])
    chat.send("remember this spelling")
    assert chat.last["proposal"]["aliases"] == [{"name_part": "first", "alias": "Sooresh"}]
    chat.send("no")
    assert aliases_of(client, suresh["id"]) == []
    assert chat.step == "awaiting_confirmation"  # the sale continues


def test_nothing_to_remember_without_a_suggestion_tap(client: TestClient, ravindra: dict) -> None:
    chat = Chat(client)
    chat.send("remember this spelling")
    assert chat.reply == en.NO_SPELLING_TO_REMEMBER
    assert chat.step == "idle"


# --- Selection validation ---------------------------------------------------------------


def test_alias_card_selection_is_validated(client: TestClient, ravindra: dict) -> None:
    other = register_with_aliases(client, "Mahesh", "Babu")
    chat = Chat(client)
    sale_for_ravindra(chat)
    chat.send("we call him Ravi")
    offer_id = chat.last["offer"]["offer_id"]
    # Another customer than the one offered.
    body = chat.select("remember_alias", other["id"], expect=422)
    assert body["error"]["code"] == "SELECTION_NOT_OFFERED"
    # The wrong card type.
    chat.refresh()
    response = client.post(
        f"/api/assistant/conversations/{chat.id}/messages",
        json={"selection": {"offer_id": chat.last["offer"]["offer_id"], "type": "confirm_registration"}},
    )
    assert error_code(response) == "SELECTION_NOT_OFFERED"
    # customer_id is required for this card.
    response = client.post(
        f"/api/assistant/conversations/{chat.id}/messages",
        json={"selection": {"offer_id": offer_id, "type": "remember_alias"}},
    )
    assert response.status_code == 422
    assert aliases_of(client, ravindra["id"]) == []


def test_stale_alias_card_is_rejected(client: TestClient, ravindra: dict) -> None:
    chat = Chat(client)
    sale_for_ravindra(chat)
    chat.send("we call him Ravi")
    old_offer = chat.last["offer"]["offer_id"]
    chat.send("hmm")  # any later turn replaces the card
    body = chat.select("remember_alias", ravindra["id"], offer_id=old_offer, expect=409)
    assert body["error"]["code"] == "SELECTION_STALE"
    chat.send("no")
    assert aliases_of(client, ravindra["id"]) == []


def test_alias_card_cannot_be_used_twice(client: TestClient, ravindra: dict) -> None:
    chat = Chat(client)
    sale_for_ravindra(chat)
    chat.send("we call him Ravi")
    offer_id = chat.last["offer"]["offer_id"]
    chat.select("remember_alias", ravindra["id"], offer_id=offer_id)
    chat.select("remember_alias", ravindra["id"], offer_id=offer_id, expect=409)
    assert aliases_of(client, ravindra["id"]) == [("first", "Ravi")]
