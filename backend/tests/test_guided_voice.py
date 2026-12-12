"""Day 2, Phase 1 (Guided Voice): QA defects D-03 and D-09, and the guided clarification.

D-03: "Paid 200 for transport" was read as a customer repayment, with "Transport" taken as the
customer's name. A payment word with an expense category word and no expense word is now asked
about ("an expense, or a customer's payment?"); nothing starts and nothing is saved until the
shopkeeper answers. The answer lasts one turn.

D-09: the Telugu loanword "ఎలక్ట్రిసిటీ" (electricity) was not known, so "ఎలక్ట్రిసిటీ బిల్ 500"
became a sale to a customer named "ఎలక్ట్రిసిటీ". Category words written with a zero-width
non-joiner, or with a Telugu case suffix, are matched too.

Native-language wording is unreviewed; these tests check behaviour, not fluency."""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.modules.assistant.expense_flow import categories_said
from app.modules.assistant.locales import en, hi, te
from app.modules.assistant.nlu.requests import understand
from app.modules.assistant.replies import rupees
from tests.api import balance, sale
from tests.assistant_helpers import Chat, business_snapshot, ledger_count, register_with_aliases

LOCALE = {"en": en, "hi": hi, "te": te}


def saved_expenses(db: Session) -> int:
    try:
        return int(db.execute(text("SELECT COUNT(*) FROM expenses")).scalar_one())
    finally:
        db.rollback()


def nothing_open(chat: Chat) -> bool:
    return chat.action is None and chat.last.get("pending_expense") is None and chat.last.get(
        "pending_purchase"
    ) is None


# --- D-03: the parser ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "message",
    [
        "Paid 200 for transport",
        "paid 200 for petrol",
        "gave 200 for delivery",
        "Ramesh paid 200 for transport",  # the shop may have paid Ramesh (a driver): ask
        "भाड़ा 200 दिया",
        "ट्रांसपोर्ट के लिए 200 दिए",
        "ట్రాన్స్‌పోర్ట్ కి 200 ఇచ్చారు",  # "gave" without saying who
        "ఆటో కి 200 ఇచ్చారు",
        "paid 200 cash for transport",  # a cash word does not decide it either
    ],
)
def test_a_payment_for_an_expense_category_is_ambiguous_never_a_repayment(message: str) -> None:
    p = understand(message)
    assert p.intent == "ambiguous", (message, p.intent)
    assert p.clarify == "expense_or_payment"
    assert p.first_name not in {"Transport", "Petrol", "Delivery", "भाड़ा", "ट्रांसपोर्ट", "ట్రాన్స్", "ఆటో"}
    assert len(categories_said(p)) == 1


@pytest.mark.parametrize(
    ("message", "category"),
    [("I spent 200 on transport", "transport"), ("we spent 300 on petrol", "transport"),
     ("I've spent 150 on repairs", "maintenance"), ("I paid 200 for transport", "transport"),
     ("मैंने भाड़ा 200 दिया", "transport"), ("ఆటో కి 200 ఇచ్చాను", "transport"),  # the speaker paid
     ("ట్రాన్స్‌పోర్ట్ కి 200 కట్టాను", "transport")],
)
def test_the_shop_paying_or_spending_is_an_expense(message: str, category: str) -> None:
    p = understand(message)
    assert p.intent == "expense" and categories_said(p) == {category}
    assert p.clarify is None


@pytest.mark.parametrize(
    ("message", "intent", "first_name"),
    [
        ("Ramesh paid 200", "repayment", "Ramesh"),
        ("paid 500 to Ramesh", "repayment", "Ramesh"),
        ("paid 200 for rent", "expense", None),  # rent is an expense word: unchanged
        ("paid 200 for electricity", "expense", None),
        ("Ramesh bought goods for 500", "sale", "Ramesh"),
        ("Ramesh bought 2 bags for 200", "sale", "Ramesh"),  # a sale cue wins over "bags"
        # Category words alone start no expense (Module 3), and "Auto" stays a possible customer
        # (Round 2). Corrected after review: this case first expected no name, which pinned the
        # customer-name regression in place.
        ("auto 200", "sale", "Auto"),
    ],
)
def test_clear_messages_keep_their_meaning(message: str, intent: str, first_name: str | None) -> None:
    p = understand(message)
    assert (p.intent, p.first_name) == (intent, first_name), message
    assert p.clarify is None


def test_someone_else_spending_is_not_an_expense() -> None:
    assert understand("Ramesh spent 500").intent != "expense"


# --- D-03: the chat -----------------------------------------------------------------------------

D03 = {"en": "Paid 200 for transport", "hi": "ट्रांसपोर्ट के लिए 200 दिए", "te": "ట్రాన్స్‌పోర్ట్ కి 200 ఇచ్చారు"}
EXPENSE_ANSWER = {"en": "expense", "hi": "खर्च", "te": "ఖర్చు"}
CUSTOMER_ANSWER = {"en": "customer", "hi": "ग्राहक", "te": "కస్టమర్"}
CASH = {"en": "cash", "hi": "नकद", "te": "నగదు"}
YES = {"en": "yes", "hi": "हाँ", "te": "అవును"}


@pytest.mark.parametrize("language", ["en", "hi", "te"])
def test_d03_is_asked_about_and_nothing_starts(client: TestClient, db: Session, language: str) -> None:
    t = LOCALE[language]
    before = business_snapshot(db)
    chat = Chat(client)
    body = chat.send(D03[language], language=language)
    assert chat.reply == t.expense_or_payment(rupees, 20_000, t.EXPENSE_CATEGORIES["transport"])
    assert nothing_open(chat) and chat.step == "idle" and chat.last["offer"] is None
    assert body["transaction"] is None
    assert business_snapshot(db) == before


@pytest.mark.parametrize("language", ["en", "hi", "te"])
def test_answering_expense_continues_one_question_at_a_time_and_saves_once(
    client: TestClient, db: Session, language: str
) -> None:
    t = LOCALE[language]
    chat = Chat(client)
    chat.send(D03[language], language=language)
    chat.send(EXPENSE_ANSWER[language], language=language)
    # Category and amount carry over; only the method is still missing, so it alone is asked.
    assert chat.reply == t.expense_ask_method(rupees, 20_000)
    assert saved_expenses(db) == 0
    chat.send(CASH[language], language=language)
    p = chat.last["pending_expense"]["preview"]
    assert (p["category"], p["amount_paise"], p["paid_method"]) == ("transport", 20_000, "cash")
    assert chat.reply.splitlines()[0] == t.CHECK_EXPENSE  # a summary before any write
    assert saved_expenses(db) == 0
    chat.send(YES[language], language=language)
    assert saved_expenses(db) == 1
    chat.send(YES[language], language=language)  # a second yes saves nothing more
    assert saved_expenses(db) == 1 and ledger_count(client) == 0


@pytest.mark.parametrize("language", ["en", "hi", "te"])
def test_answering_customer_is_still_ambiguous_and_asked_again(
    client: TestClient, db: Session, language: str
) -> None:
    """Clarification wording correction: "customer" could be a sale or a repayment, so the same
    question is asked again (it first asked who paid, which assumed a repayment)."""
    t = LOCALE[language]
    before = business_snapshot(db)
    chat = Chat(client)
    chat.send(D03[language], language=language)
    chat.send(CUSTOMER_ANSWER[language], language=language)
    question = t.expense_or_payment(rupees, 20_000, t.EXPENSE_CATEGORIES["transport"])
    assert chat.reply == f"{t.DIDNT_UNDERSTAND}\n{question}"
    assert nothing_open(chat) and chat.step == "idle"
    assert business_snapshot(db) == before


def test_after_the_question_a_named_repayment_runs_the_normal_flow(client: TestClient) -> None:
    ramesh = register_with_aliases(client, "Ramesh", "Kumar")
    sale(client, customer_id=ramesh["id"], total=100_000, cash=0)
    chat = Chat(client)
    chat.send("Paid 200 for transport")
    chat.send("Ramesh paid 200")  # a complete new request is handled as usual
    assert chat.reply == en.ask_method(rupees, 20_000)  # D-01: cash or UPI is asked, never assumed
    chat.send("UPI")
    assert chat.action is not None and chat.action["preview"]["method"] == "upi"
    chat.send("yes")
    assert balance(client, ramesh["id"]) == 80_000


def test_the_clarification_lasts_one_turn(client: TestClient, db: Session) -> None:
    chat = Chat(client)
    chat.send("Paid 200 for transport")
    chat.send("what are today's sales?")  # anything else: handled normally, the question dropped
    chat.send("expense")
    assert chat.reply == en.EXPENSE_ASK_CATEGORY  # a new expense; transport and 200 not carried over
    assert saved_expenses(db) == 0


def test_cancel_drops_the_clarification(client: TestClient, db: Session) -> None:
    before = business_snapshot(db)
    chat = Chat(client)
    chat.send("Paid 200 for transport")
    chat.send("cancel")
    assert nothing_open(chat) and chat.step == "idle"
    chat.send("expense")
    assert chat.reply == en.EXPENSE_ASK_CATEGORY
    assert business_snapshot(db) == before


def test_during_a_sale_question_the_old_ambiguous_reply_is_kept(client: TestClient) -> None:
    """With an entry in progress the Module 2 behaviour stays: say so, keep the entry, ask again."""
    register_with_aliases(client, "Ramesh", "Kumar")
    chat = Chat(client)
    chat.send("Ramesh bought goods")
    asked = chat.reply
    chat.send("Paid 200 for transport")
    assert chat.reply.splitlines()[0] == en.AMBIGUOUS_ENTRY.splitlines()[0]
    assert asked.splitlines()[-1] in chat.reply
    assert chat.step != "idle"


def test_an_open_preview_is_kept_when_the_clarification_is_asked(client: TestClient, db: Session) -> None:
    chat = Chat(client)
    chat.send("rent expense 8000 cash")
    assert chat.last["pending_expense"] is not None
    chat.send("Paid 200 for transport")
    assert chat.last["pending_expense"] is not None  # untouched; nothing replaced it
    assert saved_expenses(db) == 0


# --- D-09: Telugu electricity bill --------------------------------------------------------------


@pytest.mark.parametrize(
    "message",
    ["ఎలక్ట్రిసిటీ బిల్ 500 కట్టాను", "ఎలక్ట్రిసిటీ బిల్ 500", "ఎలక్ట్రిసిటీకి 500 కట్టాను", "ఎలక్ట్రిసిటీ బిల్లు 500 ఖర్చు"],
)
def test_d09_telugu_electricity_is_an_electricity_expense(message: str) -> None:
    p = understand(message)
    assert p.intent == "expense", (message, p.intent)
    assert categories_said(p) == {"electricity"}
    assert p.first_name is None  # never a customer called "ఎలక్ట్రిసిటీ"


def test_d09_chat_saves_after_method_and_yes(client: TestClient, db: Session) -> None:
    chat = Chat(client)
    chat.send("ఎలక్ట్రిసిటీ బిల్ 500 కట్టాను", language="te")
    assert chat.reply == te.expense_ask_method(rupees, 50_000)
    chat.send("UPI", language="te")
    p = chat.last["pending_expense"]["preview"]
    assert (p["category"], p["amount_paise"], p["paid_method"]) == ("electricity", 50_000, "upi")
    assert te.UPI_NOTE in chat.reply  # declared, never verified
    chat.send("అవును", language="te")
    assert saved_expenses(db) == 1


def test_d09_the_loanword_answers_the_category_question(client: TestClient) -> None:
    chat = Chat(client)
    chat.send("ఖర్చు", language="te")
    assert chat.reply == te.EXPENSE_ASK_CATEGORY
    chat.send("ఎలక్ట్రిసిటీ బిల్", language="te")
    assert chat.reply == te.EXPENSE_ASK_AMOUNT


def test_telugu_transport_written_with_a_zero_width_non_joiner_is_matched() -> None:
    assert categories_said(understand("ట్రాన్స్‌పోర్ట్ ఖర్చు 200")) == {"transport"}


def test_hindi_electricity_loanword_is_matched() -> None:
    p = understand("इलेक्ट्रिसिटी बिल 500 दिया")
    assert p.intent == "expense" and categories_said(p) == {"electricity"}


@pytest.mark.parametrize("message", ["బిల్ 500", "Ramesh 500", "రమేష్ 500 అప్పు"])
def test_no_false_electricity_matches(message: str) -> None:
    p = understand(message)
    assert "electricity" not in categories_said(p)
    assert p.intent != "expense"


def test_a_customer_named_like_a_suffixed_word_is_still_a_customer() -> None:
    """Suffix stripping is used for category words only; names keep Round 2 handling."""
    p: Any = understand("రమేష్‌కి 500 అప్పు")
    assert p.intent == "sale" and p.first_name is not None


# --- Guided Voice: corrections to an expense preview -------------------------------------------


def saved_rows(db: Session) -> tuple[int, int, int]:
    try:
        return tuple(  # type: ignore[return-value]
            int(db.execute(text(f"SELECT COUNT(*) FROM {t}")).scalar_one())
            for t in ("transactions", "purchases", "expenses")
        )
    finally:
        db.rollback()


@pytest.mark.parametrize(
    ("language", "start", "correction", "expected"),
    [
        ("en", "rent expense 8000 cash", "9000", ("rent", 900_000, "cash")),
        ("en", "rent expense 8000 cash", "UPI", ("rent", 800_000, "upi")),
        ("en", "rent expense 8000 cash", "it was electricity", ("electricity", 800_000, "cash")),
        ("en", "rent expense 8000 cash", "UPI 7500", ("rent", 750_000, "upi")),
        ("hi", "किराया 5000 दिया नकद", "6000", ("rent", 600_000, "cash")),
        ("hi", "किराया 5000 दिया नकद", "UPI", ("rent", 500_000, "upi")),
        ("te", "అద్దె 5000 కట్టాను నగదు", "6000", ("rent", 600_000, "cash")),
        ("te", "ఎలక్ట్రిసిటీ బిల్ 500 నగదు", "UPI", ("electricity", 50_000, "upi")),
    ],
)
def test_an_expense_preview_can_be_corrected_and_only_the_new_one_is_saved(
    client: TestClient, db: Session, language: str, start: str, correction: str, expected: tuple
) -> None:
    t = LOCALE[language]
    chat = Chat(client)
    chat.send(start, language=language)
    first = chat.last["pending_expense"]
    assert first is not None, chat.reply
    chat.send(correction, language=language)
    second = chat.last["pending_expense"]
    assert second is not None and second["id"] != first["id"]
    p = second["preview"]
    assert (p["category"], p["amount_paise"], p["paid_method"]) == expected
    assert chat.reply.splitlines()[0] == t.CORRECTED  # the old preview was not saved
    assert t.CHECK_EXPENSE in chat.reply
    assert saved_expenses(db) == 0
    old = client.post(f"/api/assistant/expense-actions/{first['id']}/confirm")
    assert old.status_code == 409  # the replaced preview can never be saved
    chat.send(YES[language], language=language)
    assert saved_expenses(db) == 1
    chat.send(YES[language], language=language)
    assert saved_expenses(db) == 1


def test_two_amounts_in_a_correction_are_not_guessed(client: TestClient, db: Session) -> None:
    chat = Chat(client)
    chat.send("rent expense 8000 cash")
    first = chat.last["pending_expense"]
    chat.send("9000 or 9500")
    assert chat.reply == en.CORRECTION_HINT_EXPENSE
    assert chat.last["pending_expense"]["id"] == first["id"]  # unchanged
    assert saved_expenses(db) == 0


def test_two_categories_in_a_correction_are_not_guessed(client: TestClient, db: Session) -> None:
    chat = Chat(client)
    chat.send("rent expense 8000 cash")
    first = chat.last["pending_expense"]
    chat.send("it was transport or electricity")
    assert chat.reply == en.CORRECTION_HINT_EXPENSE
    kept = chat.last["pending_expense"]
    assert kept["id"] == first["id"] and kept["preview"] == first["preview"]  # nothing changed
    assert saved_expenses(db) == 0
    chat.send("yes")
    assert saved_expenses(db) == 1  # the original preview, unchanged, after its own yes


def test_a_message_that_changes_nothing_asks_yes_or_no_again(client: TestClient) -> None:
    chat = Chat(client)
    chat.send("rent expense 8000 cash")
    first = chat.last["pending_expense"]
    chat.send("hmm")
    assert chat.reply == en.CONFIRM_REASK_EXPENSE
    assert chat.last["pending_expense"]["id"] == first["id"]


# --- Guided Voice: cancellation at every stage ---------------------------------------------------

CANCEL = {"en": "cancel", "hi": "रद्द", "te": "రద్దు"}


@pytest.mark.parametrize("language", ["en", "hi", "te"])
@pytest.mark.parametrize(
    "stage",
    ["expense_category", "expense_amount", "expense_method", "expense_preview", "payment_method", "sale_preview",
     "clarification"],
)
def test_cancel_at_any_stage_saves_nothing(client: TestClient, db: Session, language: str, stage: str) -> None:
    ramesh = register_with_aliases(client, "Ramesh", "Kumar")
    sale(client, customer_id=ramesh["id"], total=100_000, cash=0)
    before = saved_rows(db)
    steps = {
        "expense_category": {"en": ["I want to record an expense"], "hi": ["खर्च"], "te": ["ఖర్చు"]},
        "expense_amount": {"en": ["transport expense"], "hi": ["भाड़ा खर्च"], "te": ["రవాణా ఖర్చు"]},
        "expense_method": {"en": ["rent expense 8000"], "hi": ["किराया 5000 दिया"], "te": ["అద్దె 5000 కట్టాను"]},
        "expense_preview": {"en": ["rent expense 8000 cash"], "hi": ["किराया 5000 दिया नकद"],
                            "te": ["అద్దె 5000 కట్టాను నగదు"]},
        "payment_method": {"en": ["Ramesh paid 200"], "hi": ["रमेश ने 200 दिए"], "te": ["రమేష్ 200 ఇచ్చాడు"]},
        "sale_preview": {"en": ["Ramesh bought goods for 500, paid 200 cash"],
                         "hi": ["रमेश ने 500 का सामान लिया, 200 नकद दिए"],
                         "te": ["రమేష్ 500 సరుకులు తీసుకున్నాడు, 200 నగదు ఇచ్చాడు"]},
        "clarification": D03,
    }[stage]
    chat = Chat(client)
    for message in ([steps[language]] if isinstance(steps[language], str) else steps[language]):
        chat.send(message, language=language)
    if stage != "clarification":
        assert chat.step != "idle", (stage, chat.reply)
    chat.send(CANCEL[language], language=language)
    assert chat.step == "idle" and nothing_open(chat)
    chat.send(YES[language], language=language)  # a yes after cancelling saves nothing
    assert saved_rows(db) == before


# --- Regression found in review: customer names that contain a category word ----------------------
# The first name guard dropped any name containing a category word from a money message, so a
# registered "Auto Ramesh" could not be named ("Who is the customer?"). The guard now applies only
# to the D-03 pattern (the whole name is a category word, with an unspecified payment word) and to
# messages that are expenses; a registered exact match still wins in the D-03 pattern.

CATEGORY_WORD_NAMES = [
    ("Auto", "Ramesh", "Auto Ramesh"),
    ("Auto", "Kumar", "auto"),
    ("Power", "Ravi", "Power Ravi"),
    ("Current", "Suresh", "Current Suresh"),
    ("Petrol", "Raju", "Petrol Raju"),
]


@pytest.mark.parametrize(("first", "last", "said"), CATEGORY_WORD_NAMES)
def test_a_name_with_a_category_word_keeps_the_round_2_reading(
    client: TestClient, first: str, last: str, said: str
) -> None:
    register_with_aliases(client, "Ramesh", "Kumar")
    register_with_aliases(client, first, last)
    control = Chat(client)
    control.send("Ramesh Kumar 500")
    chat = Chat(client)
    chat.send(f"{said} 500")
    assert chat.reply == control.reply  # the amount question, never "Who is the customer?"
    assert understand(f"{said} 500").first_name == first


@pytest.mark.parametrize(("first", "last", "said"), CATEGORY_WORD_NAMES)
def test_a_sale_to_such_a_customer_reaches_its_preview_and_saves_once_on_yes(
    client: TestClient, db: Session, first: str, last: str, said: str
) -> None:
    customer = register_with_aliases(client, first, last)
    chat = Chat(client)
    chat.send(f"{said} bought goods for 500, paid 200 cash")
    assert chat.action is not None, chat.reply
    assert chat.action["preview"]["customer"]["id"] == customer["id"]
    assert ledger_count(client) == 0 and saved_expenses(db) == 0  # nothing before the yes
    chat.send("yes")
    assert ledger_count(client) == 1
    chat.send("yes")
    assert ledger_count(client) == 1 and saved_expenses(db) == 0


def test_a_repayment_from_auto_ramesh_runs_the_normal_flow(client: TestClient, db: Session) -> None:
    customer = register_with_aliases(client, "Auto", "Ramesh")
    sale(client, customer_id=customer["id"], total=100_000, cash=0)
    chat = Chat(client)
    chat.send("Auto Ramesh paid 200")
    assert chat.reply == en.ask_method(rupees, 20_000)  # D-01: asked, never assumed; not the clarification
    chat.send("cash")
    assert chat.action["preview"]["customer"]["id"] == customer["id"]
    assert ledger_count(client) == 1  # only the setup sale
    chat.send("yes")
    assert balance(client, customer["id"]) == 80_000 and saved_expenses(db) == 0


def test_auto_paid_with_a_registered_customer_auto_is_that_customers_payment(client: TestClient) -> None:
    """The D-03 pattern, but "Auto" is an exact registered first name: the Round 2 reading wins."""
    customer = register_with_aliases(client, "Auto", "Kumar")
    sale(client, customer_id=customer["id"], total=100_000, cash=0)
    chat = Chat(client)
    chat.send("Auto paid 200")
    assert chat.reply == en.ask_method(rupees, 20_000)
    chat.send("UPI")
    assert chat.action["preview"]["customer"]["id"] == customer["id"]
    assert chat.action["preview"]["method"] == "upi"


def test_auto_paid_without_such_a_customer_is_asked_about(client: TestClient, db: Session) -> None:
    register_with_aliases(client, "Ramesh", "Kumar")
    before = business_snapshot(db)
    chat = Chat(client)
    chat.send("Auto paid 200")
    assert chat.reply == en.expense_or_payment(rupees, 20_000, en.EXPENSE_CATEGORIES["transport"])
    assert nothing_open(chat) and business_snapshot(db) == before


def test_two_customers_called_auto_are_never_auto_selected(client: TestClient) -> None:
    first = register_with_aliases(client, "Auto", "Ramesh")
    second = register_with_aliases(client, "Auto", "Suresh")
    for c in (first, second):
        sale(client, customer_id=c["id"], total=100_000, cash=0)
    chat = Chat(client)
    chat.send("Auto paid 200")
    assert chat.action is None  # no preview for either customer: Round 2 asks which one
    assert chat.step == "identifying", chat.reply
    offer = chat.last["offer"]
    if offer is not None:  # when a choice is offered, both are in it and none is picked
        assert {c["id"] for c in offer["customers"]} == {first["id"], second["id"]}
    assert ledger_count(client) == 2  # only the setup sales


def test_paid_for_transport_still_asks_with_category_word_customers_registered(client: TestClient, db: Session) -> None:
    register_with_aliases(client, "Auto", "Ramesh")
    before = business_snapshot(db)
    chat = Chat(client)
    chat.send("Paid 200 for transport")
    assert chat.reply == en.expense_or_payment(rupees, 20_000, en.EXPENSE_CATEGORIES["transport"])
    assert nothing_open(chat) and business_snapshot(db) == before


@pytest.mark.parametrize(
    ("message", "intent", "first_name"),
    [
        ("Auto Ramesh 500", "sale", "Auto"),
        ("auto 200", "sale", "Auto"),  # Round 2: a sale to a customer "Auto"
        ("Power Ravi 300", "sale", "Power"),
        ("Auto Ramesh paid 200", "repayment", "Auto"),
        ("Paid 200 for transport", "ambiguous", None),
        ("ఎలక్ట్రిసిటీ బిల్ 500 కట్టాను", "expense", None),
        ("transport kharcha 200", "expense", None),  # in an expense a name is never a customer
    ],
)
def test_parser_reading_after_the_narrowed_guard(message: str, intent: str, first_name: str | None) -> None:
    p = understand(message)
    assert (p.intent, p.first_name) == (intent, first_name), message


# --- Final expense-intent correction: "spent" without a speaker, "for <category>" customers -----
# "spent 200 on transport" was a sale to a customer "Spent". "spent" / "spend" are never part of a
# name; without "I" / "we" (or a customer named before it) the chat asks expense or customer.
# "Paid 200 for transport" with a registered customer "Transport" is asked too: the exact match
# is used only when the name is the subject at the start ("Transport paid 200", "Auto paid 200").

@pytest.mark.parametrize("message", ["spent 200 on transport", "spend 200 on petrol", "spent 200", "Spent 200 on auto"])
def test_spent_without_a_speaker_is_asked_never_a_customer(message: str) -> None:
    p = understand(message)
    assert (p.intent, p.clarify, p.first_name, p.clarify_name) == ("ambiguous", "expense_or_payment", None, None), message


@pytest.mark.parametrize(
    ("message", "intent", "first_name", "last_name"),
    [
        ("I spent 200 on transport", "expense", None, None),
        ("we spent 300 on petrol", "expense", None, None),
        ("Ramesh spent 500", "sale", "Ramesh", None),  # a customer named first: Round 2 reading, no "Spent" surname
        ("200 खर्च किए ट्रांसपोर्ट पर", "expense", None, None),  # Hindi spend = an expense word (Module 3)
        ("ట్రాన్స్‌పోర్ట్ కి 200 ఖర్చు పెట్టారు", "expense", None, None),  # Telugu likewise
    ],
)
def test_spend_readings_that_are_already_clear(message: str, intent: str, first_name: str | None, last_name: str | None) -> None:
    p = understand(message)
    assert (p.intent, p.first_name, p.last_name) == (intent, first_name, last_name), message


def test_spent_200_on_transport_chat_asks_then_expense_saves_once(client: TestClient, db: Session) -> None:
    before = business_snapshot(db)
    chat = Chat(client)
    chat.send("spent 200 on transport")
    assert chat.reply == en.expense_or_payment(rupees, 20_000, en.EXPENSE_CATEGORIES["transport"])
    assert nothing_open(chat) and business_snapshot(db) == before
    chat.send("expense")
    assert chat.last.get("pending_expense") is None and saved_expenses(db) == 0  # method asked first (D-01)
    chat.send("cash")
    p = chat.last["pending_expense"]["preview"]
    assert (p["category"], p["amount_paise"], p["paid_method"]) == ("transport", 20_000, "cash")
    assert saved_expenses(db) == 0  # nothing before the yes
    chat.send("yes")
    assert saved_expenses(db) == 1
    chat.send("yes")
    assert saved_expenses(db) == 1 and ledger_count(client) == 0


def test_spend_200_on_petrol_chat_asks_and_customer_answer_saves_nothing(client: TestClient, db: Session) -> None:
    register_with_aliases(client, "Ramesh", "Kumar")
    before = business_snapshot(db)
    chat = Chat(client)
    chat.send("spend 200 on petrol")
    question = en.expense_or_payment(rupees, 20_000, en.EXPENSE_CATEGORIES["transport"])
    assert chat.reply == question
    chat.send("customer")  # ambiguous (sale or repayment): asked again
    assert chat.reply == f"{en.DIDNT_UNDERSTAND}\n{question}"
    assert nothing_open(chat) and business_snapshot(db) == before


def test_paid_for_transport_without_a_transport_customer_is_asked(client: TestClient, db: Session) -> None:
    register_with_aliases(client, "Ramesh", "Kumar")
    before = business_snapshot(db)
    chat = Chat(client)
    chat.send("Paid 200 for transport")
    assert chat.reply == en.expense_or_payment(rupees, 20_000, en.EXPENSE_CATEGORIES["transport"])
    assert nothing_open(chat) and business_snapshot(db) == before


def test_paid_for_transport_with_a_customer_named_transport_is_still_asked(client: TestClient, db: Session) -> None:
    customer = register_with_aliases(client, "Transport", "Kumar")
    sale(client, customer_id=customer["id"], total=100_000, cash=0)
    before = business_snapshot(db)
    chat = Chat(client)
    chat.send("Paid 200 for transport")
    assert chat.reply == en.expense_or_payment(rupees, 20_000, en.EXPENSE_CATEGORIES["transport"])
    assert nothing_open(chat) and business_snapshot(db) == before  # no repayment picked from the name
    chat.send("Transport paid 200")  # said as the subject: the Round 2 repayment flow
    assert chat.reply == en.ask_method(rupees, 20_000)
    chat.send("cash")
    assert chat.action["preview"]["customer"]["id"] == customer["id"]
    assert ledger_count(client) == 1 and balance(client, customer["id"]) == 100_000  # nothing saved before the yes
    chat.send("yes")
    assert balance(client, customer["id"]) == 80_000
    chat.send("yes")
    assert balance(client, customer["id"]) == 80_000 and saved_expenses(db) == 0


@pytest.mark.parametrize("message", ["paid 200 to transport", "gave 200 for transport"])
def test_for_or_to_a_category_customer_is_asked(client: TestClient, db: Session, message: str) -> None:
    register_with_aliases(client, "Transport", "Kumar")
    chat = Chat(client)
    chat.send(message)
    assert chat.reply == en.expense_or_payment(rupees, 20_000, en.EXPENSE_CATEGORIES["transport"])
    assert nothing_open(chat)


def test_transport_paid_200_with_that_customer_runs_the_repayment_flow(client: TestClient, db: Session) -> None:
    customer = register_with_aliases(client, "Transport", "Kumar")
    sale(client, customer_id=customer["id"], total=100_000, cash=0)
    chat = Chat(client)
    chat.send("Transport paid 200")
    assert chat.reply == en.ask_method(rupees, 20_000)  # D-01: asked, never assumed
    chat.send("UPI")
    assert chat.action["preview"]["customer"]["id"] == customer["id"]
    assert ledger_count(client) == 1  # only the setup sale
    chat.send("yes")
    assert ledger_count(client) == 2
    chat.send("yes")
    assert ledger_count(client) == 2 and balance(client, customer["id"]) == 80_000 and saved_expenses(db) == 0


def test_transport_paid_200_without_that_customer_is_asked(client: TestClient, db: Session) -> None:
    before = business_snapshot(db)
    chat = Chat(client)
    chat.send("Transport paid 200")
    assert chat.reply == en.expense_or_payment(rupees, 20_000, en.EXPENSE_CATEGORIES["transport"])
    assert nothing_open(chat) and business_snapshot(db) == before


@pytest.mark.parametrize(
    ("message", "clarify_name"),
    [
        ("Auto paid 200", "Auto"),  # subject at the start: checked against customers
        ("Transport paid 200", "Transport"),
        ("Paid 200 for transport", None),  # after "for": always asked
        ("paid 200 to auto", None),
        ("ఆటో కి 200 ఇచ్చారు", None),  # Telugu dative: "for the auto"
        ("ఆటోకి 200 ఇచ్చారు", None),
        ("ट्रांसपोर्ट के लिए 200 दिए", None),  # Hindi "for transport"
    ],
)
def test_only_a_subject_name_is_checked_against_customers(message: str, clarify_name: str | None) -> None:
    p = understand(message)
    assert p.clarify == "expense_or_payment" and p.first_name is None
    assert p.clarify_name == clarify_name, message


# --- Clarification wording correction: sale, repayment or expense --------------------------------
# The question names all three: a sale (a customer bought), a repayment (a customer paid off
# udhaar), an expense (the shop spent). "sale" and "repayment" start the Round 2 flows with the
# amount said, asking for the customer; "expense" the expense flow. Anything that does not pick
# exactly one is asked again (at most twice), never guessed. Nothing is saved before the yes.

SALE_ANSWER = {"en": "sale", "hi": "बिक्री", "te": "అమ్మకం"}
REPAYMENT_ANSWER = {"en": "repayment", "hi": "भुगतान", "te": "బాకీ"}


@pytest.mark.parametrize("language", ["en", "hi", "te"])
def test_the_question_names_sale_repayment_and_expense(language: str) -> None:
    t = LOCALE[language]
    text = t.expense_or_payment(rupees, 20_000, t.EXPENSE_CATEGORIES["transport"])
    for word in (SALE_ANSWER[language], REPAYMENT_ANSWER[language], EXPENSE_ANSWER[language]):
        assert f'"{word}"' in text, (language, word)
    assert "₹200" in text and t.EXPENSE_CATEGORIES["transport"].lower() in text.lower()
    assert "customer made to you" not in text  # the old two-way wording is gone


def test_spent_200_on_transport_asks_the_three_way_question(client: TestClient, db: Session) -> None:
    before = business_snapshot(db)
    chat = Chat(client)
    body = chat.send("Spent 200 on transport")
    assert chat.reply == en.expense_or_payment(rupees, 20_000, en.EXPENSE_CATEGORIES["transport"])
    assert nothing_open(chat) and chat.step == "idle" and body["transaction"] is None
    assert business_snapshot(db) == before


@pytest.mark.parametrize("language", ["en", "hi", "te"])
def test_answering_sale_starts_the_sale_flow_and_asks_the_customer(
    client: TestClient, db: Session, language: str
) -> None:
    t = LOCALE[language]
    before = business_snapshot(db)
    chat = Chat(client)
    chat.send(D03[language], language=language)
    chat.send(SALE_ANSWER[language], language=language)
    assert chat.reply == t.ASK_CUSTOMER  # the customer is never guessed
    assert chat.step == "collecting" and chat.action is None
    assert business_snapshot(db) == before


def test_a_sale_from_the_question_needs_its_details_and_saves_once(client: TestClient, db: Session) -> None:
    ramesh = register_with_aliases(client, "Ramesh", "Kumar")
    chat = Chat(client)
    chat.send("Spent 200 on transport")
    chat.send("sale")
    assert chat.reply == en.ASK_CUSTOMER
    chat.send("Ramesh")
    # The ₹200 was carried over, but Round 2 never decides whether it is the total or the amount
    # paid: it asks (a fresh sale with no amount would ask the plain total question instead).
    assert chat.reply == en.ASK_TOTAL_UNCLEAR
    assert chat.action is None and ledger_count(client) == 0
    for _ in range(4):  # answer whatever the Round 2 sale flow asks, until its preview
        if chat.action is not None:
            break
        if chat.reply in (en.ASK_TOTAL, en.ASK_TOTAL_UNCLEAR):
            chat.send("200")
        else:
            chat.send("200 cash")
    assert chat.action is not None, chat.reply
    assert chat.action["preview"]["customer"]["id"] == ramesh["id"]
    assert ledger_count(client) == 0 and saved_expenses(db) == 0
    chat.send("yes")
    assert ledger_count(client) == 1
    chat.send("yes")
    assert ledger_count(client) == 1 and saved_expenses(db) == 0


@pytest.mark.parametrize("language", ["en", "hi", "te"])
def test_answering_repayment_starts_the_repayment_flow_and_asks_who_paid(
    client: TestClient, db: Session, language: str
) -> None:
    t = LOCALE[language]
    before = business_snapshot(db)
    chat = Chat(client)
    chat.send(D03[language], language=language)
    chat.send(REPAYMENT_ANSWER[language], language=language)
    assert chat.reply == t.ASK_PAYER
    assert chat.step == "collecting" and chat.action is None
    assert business_snapshot(db) == before


def test_a_repayment_from_the_question_asks_cash_or_upi_and_saves_once(client: TestClient, db: Session) -> None:
    ramesh = register_with_aliases(client, "Ramesh", "Kumar")
    sale(client, customer_id=ramesh["id"], total=100_000, cash=0)
    chat = Chat(client)
    chat.send("Spent 200 on transport")
    chat.send("repayment")
    assert chat.reply == en.ASK_PAYER
    chat.send("Ramesh")
    assert chat.reply == en.ask_method(rupees, 20_000)  # D-01: never assumed
    assert ledger_count(client) == 1  # only the setup sale
    chat.send("UPI")
    assert chat.action["preview"]["customer"]["id"] == ramesh["id"]
    assert chat.action["preview"]["method"] == "upi"
    assert ledger_count(client) == 1
    chat.send("yes")
    assert balance(client, ramesh["id"]) == 80_000
    chat.send("yes")
    assert balance(client, ramesh["id"]) == 80_000 and ledger_count(client) == 2 and saved_expenses(db) == 0


@pytest.mark.parametrize("answer", ["customer", "hmm", "sale or expense", "yes"])
def test_an_unclear_answer_is_asked_again_and_the_details_are_kept(client: TestClient, db: Session, answer: str) -> None:
    before = business_snapshot(db)
    chat = Chat(client)
    chat.send("Spent 200 on transport")
    question = chat.reply
    chat.send(answer)
    assert chat.reply == f"{en.DIDNT_UNDERSTAND}\n{question}"
    assert nothing_open(chat) and business_snapshot(db) == before
    chat.send("expense")  # still answers the same question: amount and category carried over
    assert chat.reply == en.expense_ask_method(rupees, 20_000)
    assert saved_expenses(db) == 0


def test_after_two_unclear_answers_the_question_is_dropped(client: TestClient, db: Session) -> None:
    before = business_snapshot(db)
    chat = Chat(client)
    chat.send("Spent 200 on transport")
    chat.send("hmm")
    chat.send("customer")
    chat.send("hmm")
    assert chat.reply == en.START_OVER
    chat.send("expense")  # the question is gone: a new expense, nothing carried over
    assert chat.reply == en.EXPENSE_ASK_CATEGORY
    assert business_snapshot(db) == before


def test_ramesh_spent_500_keeps_the_round_2_reading_in_the_chat(client: TestClient) -> None:
    register_with_aliases(client, "Ramesh", "Kumar")
    control = Chat(client)
    control.send("Ramesh 500")
    chat = Chat(client)
    chat.send("Ramesh spent 500")
    assert chat.reply == control.reply  # never the three-way question
