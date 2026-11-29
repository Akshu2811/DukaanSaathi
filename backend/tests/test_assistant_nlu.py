"""Amount reading, English parsing, field roles, grounding and yes/no words."""

import pytest

from app.modules.assistant.nlu.confirm import classify
from app.modules.assistant.nlu.grounding import SaleAmounts, answer_for, ground_sale, resolve
from app.modules.assistant.nlu.numbers import find_numbers, money
from app.modules.assistant.nlu.rules import parse
from app.modules.assistant.nlu.tokens import normalize_text, tokenize


def amounts(text: str) -> list[int]:
    raw = normalize_text(text)
    return [m.paise for m in money(find_numbers(raw, tokenize(raw)))]


# --- Amounts -------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("500", [50_000]),
        ("₹500", [50_000]),
        ("rs 500", [50_000]),
        ("Rs.500", [50_000]),
        ("500/-", [50_000]),
        ("500 rupees", [50_000]),
        ("1,250", [125_000]),
        ("1,25,000", [12_500_000]),
        ("250.50", [25_050]),
        ("2k", [200_000]),
        ("five hundred", [50_000]),
        ("two thousand five hundred", [250_000]),
        ("a hundred", [10_000]),
        ("one lakh", [10_000_000]),
        ("५००", [50_000]),  # Devanagari digits
        ("౫౦౦", [50_000]),  # Telugu digits
    ],
)
def test_amounts(text: str, expected: list[int]) -> None:
    assert amounts(text) == expected


@pytest.mark.parametrize(
    "text",
    ["5 kg rice", "2 packets", "9876543210", "12/11", "5:30", "5 pm", "10%", "12.345"],
)
def test_numbers_that_are_not_money(text: str) -> None:
    assert amounts(text) == []


def test_quantity_next_to_an_amount() -> None:
    assert amounts("5 kg rice for 250") == [25_000]


# --- Parsing --------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "first", "last"),
    [
        ("Ramesh bought goods for 500, paid 200 cash", "Ramesh", None),
        ("Ramesh Kumar took goods worth 500 on credit", "Ramesh", "Kumar"),
        ("sale to ramesh 500 fully paid", "Ramesh", None),
        ("sold goods to Lakshmi Devi for 300", "Lakshmi", "Devi"),
        ("Ramesh 500 200", "Ramesh", None),
        ("today Suresh has taken items worth 120", "Suresh", None),
    ],
)
def test_customer_names(text: str, first: str, last: str | None) -> None:
    p = parse(text)
    assert p.intent == "sale"
    assert (p.first_name, p.last_name) == (first, last)


def test_walk_in() -> None:
    for text in ("cash sale of 120", "walk-in sale 120", "walkin 120 cash"):
        p = parse(text)
        assert p.walk_in and p.first_name is None


@pytest.mark.parametrize(
    ("text", "intent"),
    [
        ("Ramesh paid 200", "repayment"),
        ("Ramesh gave 300 cash", "repayment"),
        ("Ramesh repaid 100", "repayment"),
        ("what is Ramesh's balance", "query"),
        ("show history", "query"),
        ("hello", "greeting"),
        ("Ramesh bought rice", "sale"),
        ("blah blah", "unknown"),
    ],
)
def test_intents(text: str, intent: str) -> None:
    assert parse(text).intent == intent


def test_upi_is_detected() -> None:
    for text in ("paid 200 by upi", "Ramesh bought for 500 via PhonePe", "gpay 300", "phone pe 100"):
        assert parse(text).upi


def test_other_scripts_are_reported() -> None:
    assert parse("రమేష్ 500").script == "telugu"
    assert parse("रमेश 500").script == "devanagari"


# --- Field roles and grounding --------------------------------------------------------------


def grounded(text: str) -> tuple[SaleAmounts, object]:
    p = parse(text)
    a = ground_sale(p, walk_in=p.walk_in)
    return a, resolve(a)


def fields(res: object) -> dict[str, tuple[int, str]]:
    return {k: (v.paise, v.source) for k, v in res.fields.items()}  # type: ignore[attr-defined]


def test_explicit_total_and_cash_derive_credit() -> None:
    _, res = grounded("Ramesh bought goods for 500, paid 200 cash")
    assert res.complete
    assert fields(res) == {
        "total": (50_000, "explicit"),
        "cash": (20_000, "explicit"),
        "credit": (30_000, "derived"),
    }
    assert res.fields["total"].text == "bought goods for 500"
    assert res.fields["cash"].text == "paid 200 cash"


def test_a_comma_after_an_amount_ends_the_clause() -> None:
    p = parse("for 500, paid 200")
    assert [t.text for t in p.tokens][:3] == ["for", "500", ","]


@pytest.mark.parametrize(
    "text",
    ["total 500 cash 200", "500 total, 200 cash", "Ramesh bought rice 5 kg for 500 paid 200"],
)
def test_label_before_or_after_the_amount(text: str) -> None:
    _, res = grounded(text)
    assert res.complete
    assert (res.fields["total"].paise, res.fields["cash"].paise) == (50_000, 20_000)


def test_fully_paid() -> None:
    _, res = grounded("sale to Ramesh 500 fully paid")
    assert fields(res) == {
        "total": (50_000, "explicit"),  # "sale … 500"
        "cash": (50_000, "structural"),
        "credit": (0, "derived"),
    }
    _, res = grounded("Ramesh 500 fully paid")
    assert fields(res) == {
        "total": (50_000, "structural"),
        "cash": (50_000, "structural"),
        "credit": (0, "derived"),
    }


def test_all_on_credit() -> None:
    _, res = grounded("Ramesh took goods worth 500 on credit")
    assert fields(res) == {
        "total": (50_000, "explicit"),
        "cash": (0, "structural"),
        "credit": (50_000, "derived"),
    }


def test_walk_in_is_paid_in_full() -> None:
    _, res = grounded("cash sale of 120")
    assert (res.fields["total"].paise, res.fields["cash"].paise) == (12_000, 12_000)


def test_total_and_credit_derive_cash() -> None:
    _, res = grounded("Ramesh bought for 500, 300 udhaar")
    assert fields(res)["cash"] == (20_000, "derived")


@pytest.mark.parametrize(
    ("text", "ask"),
    [
        ("Ramesh 500 200", "total"),  # no cue words: never guess
        ("Ramesh 500", "total"),
        ("Ramesh bought goods for 500", "cash"),  # total known; how much was paid?
        ("Ramesh paid 200 cash for goods", "total"),
        ("Ramesh bought rice", "total"),
    ],
)
def test_unclear_amounts_ask_one_question(text: str, ask: str) -> None:
    _, res = grounded(text)
    assert res.ask == ask
    assert res.problem is None


def test_two_amounts_claiming_one_field_are_unclear() -> None:
    a, res = grounded("Ramesh paid 200 cash and 300 cash")
    assert a.unclear and res.ask == "total"


def test_inconsistent_amounts_are_problems() -> None:
    assert grounded("Ramesh bought for 500 paid 600 cash")[1].problem == "CASH_EXCEEDS_TOTAL"
    assert grounded("total 500 credit 600")[1].problem == "CREDIT_EXCEEDS_TOTAL"
    assert grounded("total 500 cash 200 credit 200")[1].problem == "AMOUNTS_DONT_ADD_UP"


def test_answers_fill_one_field_and_every_amount_must_be_used() -> None:
    a, res = grounded("Ramesh 500 200")
    assert res.ask == "total"
    a.fields["total"] = answer_for("total", parse("500"), a)
    res = resolve(a)
    assert res.ask == "cash"
    a.fields["cash"] = answer_for("cash", parse("200"), a)
    res = resolve(a)
    assert res.complete
    assert fields(res) == {"total": (50_000, "answer"), "cash": (20_000, "answer"), "credit": (30_000, "derived")}


def test_an_amount_that_matches_no_field_blocks_the_preview() -> None:
    a, _ = grounded("Ramesh 500 200")
    a.fields["total"] = answer_for("total", parse("900"), a)
    a.fields["cash"] = answer_for("cash", parse("100"), a)
    res = resolve(a)
    assert res.problem == "UNEXPLAINED_AMOUNT"


@pytest.mark.parametrize(
    ("reply", "paise"),
    [("nothing", 0), ("0", 0), ("all on credit", 0), ("udhaar", 0), ("full", 50_000), ("all", 50_000), ("200", 20_000)],
)
def test_cash_answers(reply: str, paise: int) -> None:
    a, _ = grounded("Ramesh bought goods for 500")
    evidence = answer_for("cash", parse(reply), a)
    assert evidence is not None and evidence.paise == paise


def test_upi_amounts_are_never_cash() -> None:
    a, res = grounded("Ramesh bought for 500, paid 200 by upi")
    assert a.upi
    assert "cash" not in a.fields
    assert a.mentioned == [50_000]  # the UPI amount is not recorded anywhere
    assert res.ask == "cash"
    assert answer_for("cash", parse("200 upi"), a) is None


# --- Yes / no -------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "decision"),
    [
        ("yes", "yes"),
        ("Yes please", "yes"),
        ("ok save it", "yes"),
        ("confirm", "yes"),
        ("no", "no"),
        ("nope", "no"),
        ("cancel", "cancel"),
        ("cancel this sale", "cancel"),
        ("never mind", "cancel"),
        ("yes 500", None),
        ("yes no", None),
        ("maybe", None),
        ("yes but change cash to 300", None),
    ],
)
def test_yes_no(text: str, decision: str | None) -> None:
    assert classify(text) == decision
