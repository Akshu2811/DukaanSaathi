"""Milestone 2C request detection (pure, no database): questions, aliases and registration."""

import pytest

from app.modules.assistant.nlu.language import detect
from app.modules.assistant.nlu.requests import AliasRequest, QueryRequest, RegisterRequest, surname_answer, understand


@pytest.mark.parametrize(
    ("text", "kind", "names"),
    [
        ("How much does Ravi owe me?", "balance", ["Ravi"]),
        ("What is Ravi's balance?", "balance", ["Ravi"]),
        ("How much does Ravi Teja owe?", "balance", ["Ravi", "Teja"]),
        ("Ravi ka udhaar kitna hai?", "balance", ["Ravi"]),
        ("रवि का उधार कितना है?", "balance", ["रवि"]),
        ("Ravi ki balance entha undi?", "balance", ["Ravi"]),
        ("రవి బాకీ ఎంత?", "balance", ["రవి"]),  # "బాకీ" is a word, not a name + suffix
        ("రవికి బాకీ ఎంత?", "balance", ["రవి"]),
        ("Show Ravi's transaction history", "history", ["Ravi"]),
        ("Ravi ne kitna udhaar liya?", "history", ["Ravi"]),
        ("Ravi transactions chupinchu", "history", ["Ravi"]),
        ("रवि का हिसाब दिखाओ", "history", ["रवि"]),
        ("show history", "history", []),
        ("How much did I sell today?", "summary", []),
        ("Today's summary", "summary", []),
        ("Aaj kitni collection hui?", "summary", []),
        ("आज कितनी बिक्री हुई?", "summary", []),
        ("Ivala sales entha?", "summary", []),
        ("ఈరోజు అమ్మకాలు ఎంత?", "summary", []),
    ],
)
def test_questions(text: str, kind: str, names: list[str]) -> None:
    parsed = understand(text)
    assert parsed.intent == "query"
    assert parsed.request == QueryRequest(kind=kind, names=names)  # type: ignore[arg-type]


def test_question_by_mobile_number() -> None:
    assert understand("What is the balance of 9876543210?").request == QueryRequest(
        kind="balance", names=[], mobile="9876543210"
    )


@pytest.mark.parametrize(
    "text",
    [
        "Ramesh bought goods for 500, paid 200 cash",
        "Ramesh took goods worth 500 on credit",
        "Ramesh 500 udhaar",
        "Ramesh paid 300",
        "How much? Ramesh took goods worth 500 on credit",  # an amount: never a question
        "रमेश ने 500 का सामान लिया, 200 नकद दिए",
        "రమేష్ 500 రూపాయల సరుకులు తీసుకున్నాడు, 200 నగదు ఇచ్చాడు",
        "cash sale of 120",
        "yes",
        "500",
        "Ramesh",
    ],
)
def test_sales_and_answers_are_not_requests(text: str) -> None:
    parsed = understand(text)
    assert parsed.request is None
    assert parsed.intent != "query"


@pytest.mark.parametrize(
    ("text", "alias", "names"),
    [
        ("we call him Ravi anna", ["Ravi"], []),
        ("We call her Lakshmi akka", ["Lakshmi"], []),
        ("Ravindra Rao is also called Ravi", ["Ravi"], ["Ravindra", "Rao"]),
        ("remember Ravi as Ravindra Rao", ["Ravi"], ["Ravindra", "Rao"]),
        ("Ravi bhaiya bhi kehte hain", ["Ravi"], []),
        ("Ravindra Rao ko Ravi bhi kehte hain", ["Ravi"], ["Ravindra", "Rao"]),
        ("इन्हें रवि भैया भी कहते हैं", ["रवि"], []),
        ("రవి అన్న అని పిలుస్తాం", ["రవి"], []),
        ("Ravi ani pilustam", ["Ravi"], []),
    ],
)
def test_alias_statements(text: str, alias: list[str], names: list[str]) -> None:
    assert understand(text).request == AliasRequest(alias=alias, names=names)


@pytest.mark.parametrize(
    "text", ["remember this spelling", "remember this name", "yeh spelling yaad rakho", "ఈ పేరు గుర్తుపెట్టుకో"]
)
def test_remember_this_spelling(text: str) -> None:
    assert understand(text).request == AliasRequest(this_spelling=True)


@pytest.mark.parametrize(
    ("text", "names", "mobile"),
    [
        ("Add a new customer named Suresh Reddy", ["Suresh", "Reddy"], None),
        ("add new customer Suresh Reddy 9876543210", ["Suresh", "Reddy"], "9876543210"),
        ("register Suresh Reddy", ["Suresh", "Reddy"], None),
        ("add a new customer", [], None),
        ("naya grahak Suresh Reddy jodo", ["Suresh", "Reddy"], None),
        ("नया ग्राहक सुरेश रेड्डी जोड़ो", ["सुरेश", "रेड्डी"], None),
        ("కొత్త కస్టమర్ సురేష్ రెడ్డి", ["సురేష్", "రెడ్డి"], None),
        ("kotha customer Suresh Reddy add cheyyi", ["Suresh", "Reddy"], None),
    ],
)
def test_registration_requests(text: str, names: list[str], mobile: str | None) -> None:
    assert understand(text).request == RegisterRequest(names=names, mobile=mobile)


@pytest.mark.parametrize(
    ("text", "language"),
    [
        ("Ravi ki balance entha undi?", "te"),
        ("Ravi transactions chupinchu", "te"),
        ("Ivala sales entha?", "te"),
        ("Aaj kitni collection hui?", "hi"),
        ("Ravi ka udhaar kitna hai?", "hi"),
        ("naya grahak Suresh Reddy jodo", "hi"),
        ("How much does Ravi owe me?", "en"),
    ],
)
def test_romanized_question_language(text: str, language: str) -> None:
    assert detect(text).language == language


def test_spoken_mobile_groups_are_one_number() -> None:
    assert understand("+91 98765 43210").phone == "919876543210"
    assert understand("98765 43210").phone == "9876543210"
    assert understand("500").phone is None


# --- surname_answer: a short reply to the surname question (manual-test fix, 2026-11-30) ---


@pytest.mark.parametrize(
    ("text", "surname"),
    [
        ("Customer", ["Customer"]),
        ("The surname is Customer", ["Customer"]),
        ("It's Customer", ["Customer"]),
        ("कस्टमर", ["कस्टमर"]),
        ("కస్టమర్", ["కస్టమర్"]),
    ],
)
def test_surname_answer_accepts_app_words_as_a_plain_answer(text: str, surname: list[str]) -> None:
    assert surname_answer(understand(text)) == surname


def test_surname_answer_after_the_surname_word() -> None:
    parsed = understand("His surname is Customer.")
    at = next(i for i, t in enumerate(parsed.tokens) if t.text == "surname")
    assert surname_answer(parsed, at + 1) == ["Customer"]


@pytest.mark.parametrize(
    "text",
    ["500", "Cash", "UPI", "paid 200", "what?", "yes", "no", "cancel", "9876543210", "How much does Ravi owe?",
     "add a new customer", "one two three", "Ramesh took goods worth 500", "sir", "today"],
)
def test_surname_answer_refuses_anything_else(text: str) -> None:
    assert surname_answer(understand(text)) == []


# --- "daily" and "give" are request words, not names (manual test, 2026-11-30) -------------


@pytest.mark.parametrize(
    "text",
    ["Show me today's daily summary.", "Give me today's summary", "daily summary",
     "How much did I sell today? Give me a summary of today's sales, cash, UPI, credit and collections."],
)
def test_daily_and_give_phrasings_are_summary_questions(text: str) -> None:
    request = understand(text).request
    assert isinstance(request, QueryRequest) and request.kind == "summary" and request.names == []


def test_give_with_an_amount_is_still_not_a_question() -> None:
    parsed = understand("Ramesh give 500 cash")
    assert parsed.request is None and parsed.first_name == "Ramesh"
    assert [m.paise for m in parsed.money] == [50_000]


def test_give_does_not_hide_a_customer_in_a_balance_question() -> None:
    request = understand("Give me Ravi Teja's balance").request
    assert isinstance(request, QueryRequest) and request.kind == "balance" and request.names == ["Ravi", "Teja"]
