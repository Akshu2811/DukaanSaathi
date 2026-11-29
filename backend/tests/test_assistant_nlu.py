"""Amount reading, English parsing, field roles, grounding and yes/no words."""

import pytest

from app.modules.assistant.nlu.confirm import classify
from app.modules.assistant.nlu.grounding import (
    SaleAmounts,
    answer_paid,
    answer_total,
    apply_method,
    ground_sale,
    resolve,
    said_method,
)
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
        "upi": (0, "derived"),  # not mentioned (2U)
        "credit": (30_000, "derived"),
    }
    assert res.fields["total"].text == "bought goods for 500"
    assert res.fields["cash"].text == "paid 200 cash"


def test_a_comma_after_an_amount_ends_the_clause() -> None:
    p = parse("for 500, paid 200")
    assert [t.text for t in p.tokens][:3] == ["for", "500", ","]


@pytest.mark.parametrize("text", ["total 500 cash 200", "500 total, 200 cash", "Ramesh bought rice 5 kg for 500, 200 cash"])
def test_label_before_or_after_the_amount(text: str) -> None:
    _, res = grounded(text)
    assert res.complete
    assert (res.fields["total"].paise, res.fields["cash"].paise) == (50_000, 20_000)


def test_paid_without_a_method_asks_cash_or_upi() -> None:
    a, res = grounded("Ramesh bought rice 5 kg for 500 paid 200")
    assert res.ask == "method" and res.detail["amount_paise"] == 20_000
    apply_method(a, "upi", res.detail, "upi")
    res = resolve(a)
    assert fields(res) == {
        "total": (50_000, "explicit"),
        "upi": (20_000, "answer"),
        "cash": (0, "derived"),
        "credit": (30_000, "derived"),
    }


def test_fully_paid() -> None:
    # "fully paid" says the whole bill was paid, not how: ask.
    _, res = grounded("Ramesh 500 fully paid")
    assert res.ask == "method" and res.detail["amount_paise"] == 50_000
    # A method word settles it.
    _, res = grounded("sale to Ramesh 500 all cash")
    assert fields(res) == {
        "total": (50_000, "explicit"),
        "cash": (50_000, "structural"),
        "upi": (0, "derived"),
        "credit": (0, "derived"),
    }
    _, res = grounded("Ramesh 500 paid by upi")
    assert (res.fields["total"].paise, res.fields["upi"].paise, res.fields["cash"].paise) == (50_000, 50_000, 0)


def test_all_on_credit() -> None:
    _, res = grounded("Ramesh took goods worth 500 on credit")
    assert fields(res) == {
        "total": (50_000, "explicit"),
        "cash": (0, "structural"),
        "upi": (0, "structural"),
        "credit": (50_000, "derived"),
    }


def test_walk_in_is_paid_in_full() -> None:
    _, res = grounded("cash sale of 120")
    assert (res.fields["total"].paise, res.fields["cash"].paise) == (12_000, 12_000)
    _, res = grounded("walk in 120")
    assert res.ask == "method"  # paid in full, but cash or UPI?


def test_total_and_credit_ask_how_the_rest_was_paid() -> None:
    a, res = grounded("Ramesh bought for 500, 300 udhaar")
    assert res.ask == "method" and res.detail == {"amount_paise": 20_000, "held": False}
    apply_method(a, "cash", res.detail, "cash")
    res = resolve(a)
    assert fields(res)["cash"] == (20_000, "answer")
    assert fields(res)["credit"] == (30_000, "explicit")


def test_three_way_split() -> None:
    _, res = grounded("Ravi bought goods worth 1000, paid 400 through UPI and 300 cash. Keep 300 as credit.")
    assert res.complete
    assert {k: v.paise for k, v in res.fields.items()} == {
        "total": 100_000, "cash": 30_000, "upi": 40_000, "credit": 30_000,
    }


@pytest.mark.parametrize(
    ("text", "ask"),
    [
        ("Ramesh 500 200", "total"),  # no cue words: never guess
        ("Ramesh 500", "total"),
        ("Ramesh bought goods for 500", "paid"),  # total known; how much was paid, and how?
        ("Ramesh paid 200 cash for goods", "total"),
        ("Ramesh bought rice", "total"),
        ("Record 250 cash and 150 UPI for Suresh", "total"),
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
    assert grounded("Ramesh bought for 500 paid 600 by upi")[1].problem == "UPI_EXCEEDS_TOTAL"
    assert grounded("total 500 cash 300 upi 300")[1].problem == "PAID_EXCEEDS_TOTAL"
    assert grounded("total 500 credit 600")[1].problem == "CREDIT_EXCEEDS_TOTAL"
    assert grounded("total 1000 cash 200 upi 200 credit 200")[1].problem == "AMOUNTS_DONT_ADD_UP"


def test_an_unexplained_remainder_asks_how_it_was_paid() -> None:
    # 500 − 200 cash − 200 credit leaves 100: it could be UPI, so ask instead of failing (2U).
    res = grounded("total 500 cash 200 credit 200")[1]
    assert res.ask == "method" and res.detail["amount_paise"] == 10_000


def test_answers_fill_one_field_and_every_amount_must_be_used() -> None:
    a, res = grounded("Ramesh 500 200")
    assert res.ask == "total"
    a.fields["total"] = answer_total(parse("500"))
    res = resolve(a)
    assert res.ask == "paid"
    a.fields.update(answer_paid(parse("200 cash"), a) or {})
    res = resolve(a)
    assert res.complete
    assert fields(res) == {
        "total": (50_000, "answer"),
        "cash": (20_000, "answer"),
        "upi": (0, "derived"),
        "credit": (30_000, "derived"),
    }


def test_an_amount_that_matches_no_field_blocks_the_preview() -> None:
    a, _ = grounded("Ramesh 500 200")
    a.fields["total"] = answer_total(parse("900"))
    a.fields.update(answer_paid(parse("100 cash"), a) or {})
    res = resolve(a)
    assert res.problem == "UNEXPLAINED_AMOUNT"


@pytest.mark.parametrize(
    ("reply", "expected"),
    [
        ("nothing", {"cash": 0, "upi": 0}),
        ("0", {"paid": 0}),
        ("all on credit", {"cash": 0, "upi": 0}),
        ("udhaar", {"cash": 0, "upi": 0}),
        ("full", {"paid": 50_000}),
        ("all", {"paid": 50_000}),
        ("all by upi", {"upi": 50_000}),
        ("200", {"paid": 20_000}),
        ("200 cash", {"cash": 20_000}),
        ("200 by upi", {"upi": 20_000}),
        ("200, upi", {"upi": 20_000}),
        ("200 cash and 100 upi", {"cash": 20_000, "upi": 10_000}),
    ],
)
def test_paid_answers(reply: str, expected: dict[str, int]) -> None:
    a, _ = grounded("Ramesh bought goods for 500")
    updates = answer_paid(parse(reply), a)
    assert updates is not None
    assert {k: v.paise for k, v in updates.items()} == expected


def test_upi_amounts_are_upi_never_cash() -> None:
    a, res = grounded("Ramesh bought for 500, paid 200 by upi")
    assert a.upi
    assert "cash" not in a.fields or a.fields["cash"].paise == 0
    assert res.complete
    assert (res.fields["upi"].paise, res.fields["cash"].paise, res.fields["credit"].paise) == (20_000, 0, 30_000)
    assert res.fields["cash"].source == "derived"  # cash was not mentioned, not converted


@pytest.mark.parametrize(
    ("text", "method"),
    [("upi", "upi"), ("UPI", "upi"), ("by phonepe", "upi"), ("cash", "cash"), ("in cash", "cash"),
     ("नकद", "cash"), ("యూపీఐ", "upi"), ("నగదు", "cash"), ("hmm", None), ("cash and upi", None)],
)
def test_method_answers(text: str, method: str | None) -> None:
    assert said_method(parse(text)) == method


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
