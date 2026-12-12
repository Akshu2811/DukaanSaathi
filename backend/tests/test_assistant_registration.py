"""Milestone 2C: registering a new customer from the chat.

The assistant searches existing customers, asks for what is missing, shows a proposal, lets the
shopkeeper correct it, and registers only on an explicit yes, in one transaction. Duplicates
are refused (a same-name customer needs a different mobile number), and the new customer can be
used straight away, including by a sale that was waiting for its customer."""

import threading
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.modules.assistant import service
from app.modules.assistant.dialogue import Selection
from app.modules.assistant.locales import en, hi, te
from tests.assistant_helpers import Chat, business_snapshot, ledger_count, register_with_aliases
from tests.conftest import FakeClock
from tests.api import new_shop
from tests.api import headers as api_headers

TTL = 300


def customers(client: TestClient, shop: int | None = None) -> list[dict[str, Any]]:
    headers = api_headers(shop)
    return client.get("/api/customers", headers=headers).json()


def test_register_after_confirmation(client: TestClient, db: Session) -> None:
    before = business_snapshot(db)
    chat = Chat(client)
    chat.send("Add a new customer named Suresh Reddy")
    assert chat.step == "confirming_registration"
    assert chat.reply == en.reg_confirm("Suresh", "Reddy", None, None)
    proposal = chat.last["proposal"]
    assert proposal["kind"] == "registration"
    assert (proposal["first_name"], proposal["last_name"], proposal["mobile"]) == ("Suresh", "Reddy", None)
    assert chat.last["offer"]["type"] == "confirm_registration"
    assert business_snapshot(db) == before  # nothing saved before the yes

    chat.send("yes")
    assert chat.reply == en.reg_saved("Suresh Reddy", "C-0001")
    assert [(c["full_name"], c["code"]) for c in customers(client)] == [("Suresh Reddy", "C-0001")]
    assert chat.step == "idle" and chat.last["proposal"] is None


def test_new_customer_is_usable_immediately(client: TestClient) -> None:
    chat = Chat(client)
    chat.send("Add a new customer named Suresh Reddy, mobile 9876543210")
    chat.send("yes")
    chat.send("Suresh took goods worth 250 on credit")
    assert chat.action["preview"]["customer"]["full_name"] == "Suresh Reddy"
    chat.send("yes")
    assert customers(client)[0]["balance_paise"] == 25_000
    assert customers(client)[0]["mobile"] == "9876543210"


def test_registration_by_tapping_the_card(client: TestClient) -> None:
    chat = Chat(client)
    chat.send("register Suresh Reddy")
    response = client.post(
        f"/api/assistant/conversations/{chat.id}/messages",
        json={"selection": {"offer_id": chat.last["offer"]["offer_id"], "type": "confirm_registration"}},
    )
    assert response.status_code == 200, response.text
    assert [c["full_name"] for c in customers(client)] == ["Suresh Reddy"]
    assert response.json()["conversation"]["turns"][-2]["text"] == "[Register customer]"


def test_registration_cancelled(client: TestClient, db: Session) -> None:
    before = business_snapshot(db)
    chat = Chat(client)
    chat.send("Add a new customer named Suresh Reddy")
    chat.send("no")
    assert chat.reply == en.REG_CANCELLED
    assert chat.step == "idle"
    assert business_snapshot(db) == before


def test_registration_declined_by_tap(client: TestClient, db: Session) -> None:
    before = business_snapshot(db)
    chat = Chat(client)
    chat.send("Add a new customer named Suresh Reddy")
    response = client.post(
        f"/api/assistant/conversations/{chat.id}/messages",
        json={"selection": {"offer_id": chat.last["offer"]["offer_id"], "type": "decline"}},
    )
    assert response.status_code == 200
    assert business_snapshot(db) == before


def test_missing_surname_is_asked(client: TestClient) -> None:
    chat = Chat(client)
    chat.send("Add a new customer named Suresh")
    assert chat.reply == en.reg_ask_surname("Suresh")
    assert chat.step == "registering" and chat.last["proposal"]["awaiting"] == "surname"
    chat.send("Reddy")
    assert chat.step == "confirming_registration"
    chat.send("yes")
    assert [c["full_name"] for c in customers(client)] == ["Suresh Reddy"]


def test_missing_name_is_asked(client: TestClient) -> None:
    chat = Chat(client)
    chat.send("add a new customer")
    assert chat.reply == en.REG_ASK_NAME
    chat.send("Suresh Reddy")
    assert chat.step == "confirming_registration"
    assert chat.last["proposal"]["first_name"] == "Suresh"


def test_corrections_before_confirmation(client: TestClient) -> None:
    chat = Chat(client)
    chat.send("Add a new customer named Suresh Reddy")
    chat.send("mobile 9876543210")
    assert chat.last["proposal"]["mobile"] == "9876543210"
    chat.send("surname Rao")
    assert chat.last["proposal"]["last_name"] == "Rao"
    chat.send("Mahesh Babu")
    proposal = chat.last["proposal"]
    assert (proposal["first_name"], proposal["last_name"], proposal["mobile"]) == ("Mahesh", "Babu", "9876543210")
    assert chat.reply == en.reg_confirm("Mahesh", "Babu", "9876543210", None)
    assert customers(client) == []
    chat.send("yes")
    assert [(c["full_name"], c["mobile"]) for c in customers(client)] == [("Mahesh Babu", "9876543210")]


def test_unclear_answer_asks_again(client: TestClient) -> None:
    chat = Chat(client)
    chat.send("Add a new customer named Suresh Reddy")
    chat.send("hmm")
    assert chat.reply == en.REG_REASK
    assert chat.step == "confirming_registration"
    assert chat.last["offer"]["type"] == "confirm_registration"


def test_existing_customer_is_found_first(client: TestClient, db: Session) -> None:
    existing = register_with_aliases(client, "Suresh", "Reddy")
    before = business_snapshot(db)
    chat = Chat(client)
    chat.send("Add a new customer named Suresh Reddy")
    assert chat.reply == en.reg_exists("Suresh Reddy", "Suresh Reddy (C-0001, -)")
    assert chat.step == "registering" and chat.last["proposal"]["awaiting"] == "mobile"
    assert [c["id"] for c in chat.last["proposal"]["same_name"]] == [existing["id"]]
    chat.send("cancel")
    assert business_snapshot(db) == before  # no duplicate


def test_same_name_with_a_different_mobile(client: TestClient) -> None:
    register_with_aliases(client, "Suresh", "Reddy", "9876543210")
    chat = Chat(client)
    chat.send("Add a new customer named Suresh Reddy")
    chat.send("9123456780")
    assert chat.step == "confirming_registration"
    chat.send("yes")
    assert sorted(c["mobile"] for c in customers(client)) == ["9123456780", "9876543210"]


def test_mobile_already_registered(client: TestClient) -> None:
    register_with_aliases(client, "Mahesh", "Babu", "9876543210")
    chat = Chat(client)
    chat.send("Add a new customer named Suresh Reddy, mobile 9876543210")
    assert chat.reply == en.reg_mobile_taken("C-0001", "Mahesh Babu")
    assert chat.last["proposal"]["awaiting"] == "mobile"
    chat.send("9123456780")
    chat.send("yes")
    assert len(customers(client)) == 2


def test_invalid_mobile_is_asked_again(client: TestClient) -> None:
    register_with_aliases(client, "Suresh", "Reddy")
    chat = Chat(client)
    chat.send("Add a new customer named Suresh Reddy")
    chat.send("12345")
    assert "10-digit" in chat.reply
    assert chat.last["proposal"]["awaiting"] == "mobile"
    assert len(customers(client)) == 1


def test_existing_customer_found_by_native_spelling(client: TestClient) -> None:
    register_with_aliases(client, "Suresh", "Reddy", aliases=[("first", "సురేష్"), ("last", "రెడ్డి")])
    chat = Chat(client)
    chat.send("కొత్త కస్టమర్ సురేష్ రెడ్డి")
    # The proposal would be "Suresh Reddi", but the Telugu spelling already belongs to C-0001.
    assert chat.last["proposal"]["awaiting"] == "mobile"
    assert "C-0001" in chat.reply


def test_telugu_registration_with_transliteration(client: TestClient) -> None:
    chat = Chat(client)
    chat.send("కొత్త కస్టమర్ సురేష్ రెడ్డి")
    assert chat.last["language"] == "te"
    proposal = chat.last["proposal"]
    assert (proposal["first_name"], proposal["last_name"]) == ("Suresh", "Reddi")  # Latin canonical
    assert (proposal["native_first_name"], proposal["native_last_name"]) == ("సురేష్", "రెడ్డి")
    assert chat.reply == te.reg_confirm("Suresh", "Reddi", None, "సురేష్ రెడ్డి")
    chat.send("surname Reddy")  # correct the English spelling before confirming
    assert chat.last["proposal"]["last_name"] == "Reddy"
    chat.send("అవును")
    [customer] = customers(client)
    assert customer["full_name"] == "Suresh Reddy"
    detail = client.get(f"/api/customers/{customer['id']}").json()
    assert [(a["name_part"], a["alias"]) for a in detail["aliases"]] == [("first", "సురేష్")]


def test_telugu_name_finds_the_new_customer(client: TestClient) -> None:
    chat = Chat(client)
    chat.send("కొత్త కస్టమర్ సురేష్ రెడ్డి")
    chat.send("అవును")
    chat.send("సురేష్ 300 సరుకులు తీసుకున్నాడు, మొత్తం అప్పు")
    assert chat.action["preview"]["customer"]["full_name"] == "Suresh Reddi"
    assert chat.last["offer"] is None  # matched through the saved Telugu spelling, not suggested


def test_hindi_registration(client: TestClient) -> None:
    chat = Chat(client)
    chat.send("नया ग्राहक सुरेश रेड्डी जोड़ो")
    assert chat.last["language"] == "hi"
    assert chat.reply == hi.reg_confirm("Suresh", "Reddi", None, "सुरेश रेड्डी")
    chat.send("हाँ")
    assert chat.reply == hi.reg_saved("Suresh Reddi", "C-0001")


def test_romanized_hindi_registration(client: TestClient) -> None:
    chat = Chat(client)
    chat.send("naya grahak Suresh Reddy jodo")
    assert chat.last["language"] == "hi"
    chat.send("haan")
    assert [c["full_name"] for c in customers(client)] == ["Suresh Reddy"]


def test_registration_resumes_the_waiting_sale(client: TestClient) -> None:
    chat = Chat(client)
    chat.send("Mahesh took goods worth 200 on credit")
    assert "couldn't find a customer named Mahesh" in chat.reply
    chat.send("Add a new customer named Mahesh Babu")
    assert chat.step == "confirming_registration"
    assert ledger_count(client) == 0
    chat.send("yes")
    assert en.reg_saved("Mahesh Babu", "C-0001") in chat.reply
    assert en.using_new_customer("Mahesh Babu") in chat.reply
    preview = chat.action["preview"]
    assert preview["customer"]["full_name"] == "Mahesh Babu" and preview["credit_paise"] == 20_000
    assert ledger_count(client) == 0  # the sale still needs its own yes
    chat.send("yes")
    assert ledger_count(client) == 1
    assert customers(client)[0]["balance_paise"] == 20_000


def test_registration_during_a_pending_sale_keeps_it(client: TestClient) -> None:
    register_with_aliases(client, "Ramesh", "Kumar")
    chat = Chat(client)
    chat.send("Ramesh took goods worth 100 on credit")
    action_id = chat.action_id
    chat.send("Add a new customer named Suresh Reddy")
    chat.send("yes")
    assert chat.step == "awaiting_confirmation" and chat.action_id == action_id
    assert chat.action["preview"]["customer"]["full_name"] == "Ramesh Kumar"  # not switched
    assert en.CONFIRM_REASK in chat.reply
    assert ledger_count(client) == 0


def test_new_customer_with_a_namesake_still_needs_verification(client: TestClient) -> None:
    register_with_aliases(client, "Mahesh", "Babu", "9876543210")
    chat = Chat(client)
    chat.send("Sale of 200 on credit")
    chat.send("Mahesh Babuu")  # not found
    chat.send("Add a new customer named Mahesh Babu")
    chat.send("9123456780")
    chat.send("yes")
    assert chat.step == "verifying"  # two customers named Mahesh Babu: verify before saving
    assert chat.last["offer"]["type"] == "verify_namesake"


def test_confirmation_cannot_register_twice(client: TestClient) -> None:
    chat = Chat(client)
    chat.send("Add a new customer named Suresh Reddy")
    offer_id = chat.last["offer"]["offer_id"]
    chat.send("yes")
    chat.send("yes")
    response = client.post(
        f"/api/assistant/conversations/{chat.id}/messages",
        json={"selection": {"offer_id": offer_id, "type": "confirm_registration"}},
    )
    assert response.status_code == 409
    assert len(customers(client)) == 1


def test_concurrent_confirmations_register_once(client: TestClient, app: FastAPI, clock: FakeClock) -> None:
    chat = Chat(client)
    chat.send("Add a new customer named Suresh Reddy")
    offer_id = chat.last["offer"]["offer_id"]
    barrier = threading.Barrier(6)
    outcomes: list[str] = []

    def confirm(i: int) -> None:
        with app.state.session_factory() as db:
            barrier.wait()
            try:
                if i % 2:
                    service.handle_text(db, 1, chat.id, "yes", clock(), TTL)
                else:
                    service.handle_selection(
                        db, 1, chat.id, Selection(offer_id=offer_id, type="confirm_registration"), clock(), TTL
                    )
                outcomes.append("ok")
            except Exception as exc:  # stale taps are rejected
                outcomes.append(type(exc).__name__)

    threads = [threading.Thread(target=confirm, args=(i,)) for i in range(6)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=60)
    assert len(outcomes) == 6
    assert len(customers(client)) == 1


def test_registration_is_shop_scoped(client: TestClient) -> None:
    register_with_aliases(client, "Suresh", "Reddy", "9876543210")
    shop = new_shop(client, "Second shop")
    chat = Chat(client, shop=shop)
    chat.send("Add a new customer named Suresh Reddy, mobile 9876543210")
    assert chat.step == "confirming_registration"  # the other shop's customer is not a duplicate here
    chat.send("yes")
    assert [c["full_name"] for c in customers(client, shop)] == ["Suresh Reddy"]
    assert len(customers(client)) == 1


# --- Surname answers that are also app words (manual test, 2026-11-30) -------------------
# "Add a new customer named Demo Customer" asked for the surname, and the answer "Customer"
# was refused: the name reader skips app vocabulary ("customer"). A short, plain answer to the
# surname question is now taken as the surname; nothing is saved before the explicit yes.


def demo_waiting_for_surname(client: TestClient, first_message: str = "Add a new customer named Demo Customer") -> Chat:
    chat = Chat(client)
    chat.send(first_message)
    assert chat.reply == en.reg_ask_surname("Demo")
    assert chat.step == "registering" and chat.last["proposal"]["awaiting"] == "surname"
    return chat


def proposal_of(chat: Chat) -> tuple[Any, Any, Any]:
    p = chat.last["proposal"]
    return p["first_name"], p["last_name"], p["mobile"]


@pytest.mark.parametrize("answer", ["Customer", "customer", "The surname is Customer", "surname Customer",
                                    "His surname is Customer.", "It's Customer"])
def test_a_surname_that_is_also_an_app_word(client: TestClient, db: Session, answer: str) -> None:
    before = business_snapshot(db)
    chat = demo_waiting_for_surname(client)
    conversation_id = chat.id
    chat.send(answer)
    assert chat.id == conversation_id  # the same conversation and the same proposal, updated
    assert chat.step == "confirming_registration"
    assert proposal_of(chat) == ("Demo", "Customer", None)  # first name kept, nothing invented
    assert chat.reply == en.reg_confirm("Demo", "Customer", None, None)
    assert chat.last["offer"]["type"] == "confirm_registration"
    assert business_snapshot(db) == before  # no customer, no pending action before the yes


def test_surname_answer_then_explicit_yes_registers_once(client: TestClient) -> None:
    chat = demo_waiting_for_surname(client)
    chat.send("Customer")
    chat.send("Customer")  # repeated follow-ups change nothing and save nothing
    chat.send("The surname is Customer")
    assert customers(client) == []
    assert proposal_of(chat) == ("Demo", "Customer", None)
    chat.send("yes")
    assert chat.reply == en.reg_saved("Demo Customer", "C-0001")
    chat.send("yes")  # nothing left to confirm
    chat.send("Customer")
    assert [(c["full_name"], c["code"], c["mobile"]) for c in customers(client)] == [("Demo Customer", "C-0001", None)]


def test_surname_answer_then_cancel_saves_nothing(client: TestClient, db: Session) -> None:
    before = business_snapshot(db)
    chat = demo_waiting_for_surname(client)
    chat.send("Customer")
    chat.send("no")
    assert chat.reply == en.REG_CANCELLED
    assert chat.step == "idle" and chat.last["proposal"] is None
    assert business_snapshot(db) == before


def test_cancel_while_the_surname_is_asked(client: TestClient, db: Session) -> None:
    before = business_snapshot(db)
    chat = demo_waiting_for_surname(client)
    chat.send("cancel")
    assert chat.reply == en.REG_CANCELLED
    assert business_snapshot(db) == before


def test_mobile_is_kept_through_the_surname_answer(client: TestClient) -> None:
    chat = demo_waiting_for_surname(client, "Add a new customer named Demo, mobile 9876543210")
    assert chat.last["proposal"]["mobile"] == "9876543210"
    chat.send("Customer")
    assert proposal_of(chat) == ("Demo", "Customer", "9876543210")
    chat.send("yes")
    assert [(c["full_name"], c["mobile"]) for c in customers(client)] == [("Demo Customer", "9876543210")]


@pytest.mark.parametrize("answer", ["500", "Cash", "UPI", "what?", "paid 200", "yes", "ok", "9"])
def test_an_unrelated_answer_is_not_taken_as_the_surname(client: TestClient, db: Session, answer: str) -> None:
    before = business_snapshot(db)
    chat = demo_waiting_for_surname(client)
    chat.send(answer)
    assert chat.step == "registering" and chat.last["proposal"]["awaiting"] == "surname"
    assert proposal_of(chat) == ("Demo", None, None)
    assert chat.reply.endswith(en.reg_ask_surname("Demo"))  # asked again, nothing guessed
    assert business_snapshot(db) == before


def test_a_question_while_the_surname_is_asked_replaces_the_registration(client: TestClient, db: Session) -> None:
    register_with_aliases(client, "Suresh", "Reddy")
    before = business_snapshot(db)
    chat = demo_waiting_for_surname(client)
    chat.send("How much does Suresh Reddy owe?")
    assert en.REG_CANCELLED in chat.reply  # the unconfirmed proposal is dropped, not completed
    assert "owe" in chat.reply or "balance" in chat.reply.lower()
    assert chat.last["proposal"] is None and chat.action is None
    assert business_snapshot(db) == before


def test_hindi_surname_that_is_also_an_app_word(client: TestClient, db: Session) -> None:
    before = business_snapshot(db)
    chat = Chat(client)
    chat.send("नया ग्राहक डेमो जोड़ो")
    assert chat.reply == hi.reg_ask_surname("डेमो")
    chat.send("कस्टमर")
    p = chat.last["proposal"]
    assert chat.step == "confirming_registration"
    assert (p["native_first_name"], p["native_last_name"]) == ("डेमो", "कस्टमर")  # a transliteration proposal
    assert business_snapshot(db) == before


def test_a_read_only_question_never_creates_a_pending_action(client: TestClient, db: Session) -> None:
    register_with_aliases(client, "Suresh", "Reddy")
    before = business_snapshot(db)
    chat = Chat(client)
    for question in ("How much does Suresh Reddy owe?", "Show Suresh Reddy's transaction history",
                     "How much did I sell today?"):
        chat.send(question)
        assert chat.action is None
    assert business_snapshot(db) == before  # includes pending_actions and transactions
