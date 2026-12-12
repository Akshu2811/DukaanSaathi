"""English sale conversations end to end through the API (milestone 2A)."""

import pytest
from fastapi.testclient import TestClient

from app.modules.assistant.locales import en
from tests.api import headers as api_headers
from tests.api import new_shop
from tests.api import balance, register
from tests.assistant_helpers import Chat, ledger_count


def rupees(paise: int) -> str:
    return f"₹{paise // 100}"


@pytest.fixture
def ramesh(client: TestClient) -> dict:
    return register(client, "Ramesh", "Kumar")


def test_full_english_sale_with_field_evidence(client: TestClient, ramesh: dict) -> None:
    chat = Chat(client)
    chat.send("Ramesh bought goods for 500, paid 200 cash")
    assert chat.step == "awaiting_confirmation"
    action = chat.action
    assert action["preview"]["customer"]["id"] == ramesh["id"]
    assert action["preview"]["balance_before_paise"] == 0
    assert action["preview"]["balance_after_paise"] == 30_000
    assert action["evidence"] == {
        "total": {"paise": 50_000, "source": "explicit", "text": "bought goods for 500"},
        "cash": {"paise": 20_000, "source": "explicit", "text": "paid 200 cash"},
        "upi": {"paise": 0, "source": "derived", "text": "not mentioned"},  # 2U
        "credit": {"paise": 30_000, "source": "derived", "text": "total − cash − UPI"},
    }
    assert 'from "bought goods for 500"' in chat.reply
    assert ledger_count(client) == 0  # nothing saved before confirmation

    saved = chat.confirm()
    tx = saved["transaction"]
    assert (tx["total_paise"], tx["cash_paise"], tx["credit_paise"]) == (50_000, 20_000, 30_000)
    assert tx["customer"]["id"] == ramesh["id"]
    assert saved["replayed"] is False
    assert ledger_count(client) == 1
    assert balance(client, ramesh["id"]) == 30_000
    assert saved["conversation"]["step"] == "idle"
    assert saved["conversation"]["pending_action"] is None


@pytest.mark.parametrize(
    ("text", "method_asked", "total", "cash", "credit"),
    [
        # "fully paid" and an unexplained remainder do not say cash or UPI: asked (2U).
        ("sale to Ramesh 500 fully paid", 50_000, 50_000, 50_000, 0),
        ("sale to Ramesh 500 all cash", None, 50_000, 50_000, 0),
        ("Ramesh took goods worth 500 on credit", None, 50_000, 0, 50_000),
        ("Ramesh bought for 500, 300 udhaar", 20_000, 50_000, 20_000, 30_000),
        ("Ramesh: total 500 cash 200", None, 50_000, 20_000, 30_000),
    ],
)
def test_sale_phrasings(
    client: TestClient, ramesh: dict, text: str, method_asked: int | None, total: int, cash: int, credit: int
) -> None:
    chat = Chat(client)
    chat.send(text)
    if method_asked is not None:
        assert chat.action is None and chat.reply == en.ask_method(rupees, method_asked)
        chat.send("cash")
    preview = chat.action["preview"]
    assert preview["upi_paise"] == 0
    assert (preview["total_paise"], preview["cash_paise"], preview["credit_paise"]) == (total, cash, credit)
    chat.send("yes")
    assert ledger_count(client) == 1


def test_walk_in_cash_sale(client: TestClient) -> None:
    chat = Chat(client)
    chat.send("cash sale of 120")
    assert chat.action["preview"]["customer"] is None
    assert chat.action["preview"]["cash_paise"] == 12_000
    saved = chat.send("yes")
    assert saved["transaction"]["customer"] is None
    assert ledger_count(client) == 1


def test_yes_typed_confirms(client: TestClient, ramesh: dict) -> None:
    chat = Chat(client)
    chat.send("Ramesh took goods worth 500 on credit")
    body = chat.send("Yes please")
    assert body["transaction"]["credit_paise"] == 50_000
    assert "balance is now ₹500" in chat.reply


# --- Amounts are tied to fields, never guessed ---------------------------------------------


def test_unlabelled_amounts_are_asked_field_by_field(client: TestClient, ramesh: dict) -> None:
    chat = Chat(client)
    chat.send("Ramesh 500 200")
    assert chat.action is None
    assert "How much was the total sale?" in chat.reply
    chat.send("500")
    assert chat.action is None
    assert chat.reply == en.ASK_PAID
    chat.send("200")
    assert chat.reply == en.ask_method(rupees, 20_000)  # cash or UPI? never assumed
    chat.send("cash")
    assert chat.action["evidence"]["total"]["source"] == "answer"
    assert chat.action["preview"]["credit_paise"] == 30_000
    assert ledger_count(client) == 0


def test_total_only_asks_what_was_paid(client: TestClient, ramesh: dict) -> None:
    chat = Chat(client)
    chat.send("Ramesh bought goods for 500")
    assert chat.reply == en.ASK_PAID
    chat.send("nothing")
    assert chat.action["preview"]["credit_paise"] == 50_000


def test_answer_that_leaves_an_amount_unexplained_is_not_previewed(client: TestClient, ramesh: dict) -> None:
    chat = Chat(client)
    chat.send("Ramesh 500 200")
    chat.send("900")
    chat.send("100")
    assert chat.action is None
    assert "not sure what ₹500 was for" in chat.reply or "not sure what ₹200 was for" in chat.reply
    assert chat.step == "idle"


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("Ramesh bought for 500 paid 600 cash", "can't be more than the total"),
        ("Ramesh total 500 cash 200 upi 200 credit 200", "doesn't equal the total"),
        ("Ramesh total 500 cash 300 upi 300", "can't be more than the total"),
        ("walk-in sale 500 paid 200 cash", "must be paid in full"),
        ("sale to Ramesh for 0", "more than zero"),
    ],
)
def test_impossible_sales_are_explained_not_saved(client: TestClient, ramesh: dict, text: str, message: str) -> None:
    chat = Chat(client)
    chat.send(text)
    assert chat.action is None
    assert message in chat.reply
    assert ledger_count(client) == 0


def test_upi_is_recorded_as_upi_never_as_cash(client: TestClient, ramesh: dict) -> None:
    chat = Chat(client)
    chat.send("Ramesh bought for 300, paid 100 by upi")
    preview = chat.action["preview"]
    assert (preview["total_paise"], preview["cash_paise"], preview["upi_paise"], preview["credit_paise"]) == (
        30_000, 0, 10_000, 20_000,
    )
    assert chat.action["evidence"]["cash"]["source"] == "derived"  # not mentioned, not converted
    assert en.UPI_NOTE in chat.reply  # declared, never claimed as verified
    tx = chat.send("yes")["transaction"]
    assert (tx["cash_paise"], tx["upi_paise"], tx["credit_paise"]) == (0, 10_000, 20_000)


# --- Customer identification ---------------------------------------------------------------


def test_missing_customer_is_asked_for(client: TestClient, ramesh: dict) -> None:
    chat = Chat(client)
    chat.send("sold goods for 500 all cash")
    assert "Who is the customer?" in chat.reply
    chat.send("Ramesh")
    assert chat.action["preview"]["customer"]["id"] == ramesh["id"]


def test_customer_question_accepts_walk_in(client: TestClient) -> None:
    chat = Chat(client)
    chat.send("sold goods for 500")
    chat.send("walk in")
    assert chat.reply == en.ask_method(rupees, 50_000)  # paid in full, but cash or UPI?
    chat.send("upi")
    assert chat.action["preview"]["customer"] is None
    assert (chat.action["preview"]["cash_paise"], chat.action["preview"]["upi_paise"]) == (0, 50_000)


def test_unknown_customer_is_never_guessed(client: TestClient, ramesh: dict) -> None:
    chat = Chat(client)
    chat.send("Rammesh bought goods for 500 all cash")
    assert chat.action is None
    assert "couldn't find a customer named Rammesh" in chat.reply
    chat.send("Ramesh")
    assert chat.action["preview"]["customer"]["id"] == ramesh["id"]


def test_shared_first_name_asks_for_surname_or_a_tap(client: TestClient) -> None:
    kumar = register(client, "Ramesh", "Kumar")
    reddy = register(client, "Ramesh", "Reddy")
    chat = Chat(client)
    chat.send("Ramesh bought goods for 500 all cash")
    assert "There are 2 customers named Ramesh" in chat.reply
    assert {c["id"] for c in chat.last["offer"]["customers"]} == {kumar["id"], reddy["id"]}
    assert chat.action is None
    chat.send("Reddy")
    assert chat.action["preview"]["customer"]["id"] == reddy["id"]


def test_candidate_card_tap_is_a_selection_only_request(client: TestClient) -> None:
    register(client, "Ramesh", "Kumar")
    reddy = register(client, "Ramesh", "Reddy")
    chat = Chat(client)
    chat.send("Ramesh bought goods for 500 all cash")
    chat.select("candidate", reddy["id"])
    assert chat.action["preview"]["customer"]["id"] == reddy["id"]


def test_namesake_is_blocked_until_verified(client: TestClient) -> None:
    register(client, "Ramesh", "Kumar")
    second = register(client, "Ramesh", "Kumar", "9876543210")
    chat = Chat(client)
    chat.send("Ramesh Kumar bought goods for 500 all cash")
    assert chat.action is None  # can't tell them apart yet
    chat.send("98765 43210")
    assert chat.step == "verifying"
    assert chat.action is None  # namesake: no preview before verification
    assert chat.last["offer"]["type"] == "verify_namesake"
    assert [c["id"] for c in chat.last["offer"]["customers"]] == [second["id"]]
    assert "C-0002" in chat.reply and "9876543210" in chat.reply
    chat.select("verify_namesake", second["id"])
    assert chat.action["preview"]["customer"]["id"] == second["id"]
    saved = chat.confirm()
    assert saved["transaction"]["customer"]["id"] == second["id"]


def test_namesake_picked_from_list_still_needs_verification(client: TestClient) -> None:
    first = register(client, "Ramesh", "Kumar")
    register(client, "Ramesh", "Kumar", "9876543210")
    chat = Chat(client)
    chat.send("Ramesh Kumar took goods worth 500 on credit")
    assert "can't be told apart by mobile" in chat.reply
    chat.select("candidate", first["id"])
    assert chat.step == "verifying"
    assert chat.action is None
    chat.select("verify_namesake", first["id"])
    assert chat.action["preview"]["customer"]["id"] == first["id"]


# --- Other messages ------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "message"),
    [
        # Milestone 2C answers balance questions (read-only) instead of "coming soon".
        ("what is Ramesh's balance", "Ramesh Kumar (C-0001) has no outstanding balance"),
        ("hello", "I can record sales"),
    ],
)
def test_questions_and_greetings_save_nothing(client: TestClient, ramesh: dict, text: str, message: str) -> None:
    chat = Chat(client)
    chat.send(text)
    assert message in chat.reply
    assert chat.action is None
    assert ledger_count(client) == 0


def test_cancel_by_text_at_any_step(client: TestClient, ramesh: dict) -> None:
    chat = Chat(client)
    chat.send("Ramesh 500 200")
    chat.send("cancel")
    assert chat.step == "idle"
    assert "Nothing was saved" in chat.reply
    chat.send("Ramesh bought goods for 500 all cash")
    chat.send("no")
    assert chat.step == "idle"
    assert ledger_count(client) == 0


def test_unclear_reply_while_awaiting_confirmation_asks_again(client: TestClient, ramesh: dict) -> None:
    chat = Chat(client)
    chat.send("Ramesh bought goods for 500 all cash")
    chat.send("hmm maybe")
    assert chat.step == "awaiting_confirmation"
    assert 'Say "yes" to save' in chat.reply
    assert ledger_count(client) == 0


def test_new_sale_replaces_the_pending_preview(client: TestClient, ramesh: dict) -> None:
    chat = Chat(client)
    chat.send("Ramesh bought goods for 500 all cash")
    old = chat.action_id
    chat.send("Ramesh bought goods for 700 all cash")
    assert "replaced the previous preview" in chat.reply
    assert chat.action["preview"]["total_paise"] == 70_000
    chat.confirm(old, expect=409)  # the old preview can no longer be saved
    chat.confirm()
    assert ledger_count(client) == 1


def test_conversations_are_scoped_to_a_shop(client: TestClient) -> None:
    shop = new_shop(client, "Other")
    chat = Chat(client)
    response = client.get(f"/api/assistant/conversations/{chat.id}", headers=api_headers(shop))
    assert response.status_code == 404
