"""L2 (purchases and expenses read as sales) and L3 (product quantities read as money).

L2 root cause: rules.parse() made any message with an amount a sale (`elif sale_cue or
money_mentions: intent = "sale"`), and the lexicons had no purchase or expense words.
L3 root cause: numbers.find_numbers() made a number a quantity only when a unit word came
directly after it, so in "3 Maggi packets" the product name in between left 3 as money; and
bulk units (बोरी, బస్తాలు, sacks) were missing from the unit list.
"""

import pytest

from app.modules.assistant.nlu.requests import understand


def kinds(text: str) -> list[tuple[str, int]]:
    return [(m.kind, m.paise) for m in understand(text).mentions]


# --- L2: purchases --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "supplier"),
    [
        ("I purchased 20 rice bags for 1000", None),
        ("I bought 24 Maggi packets for 300 from Sharma Traders", "Sharma Traders"),
        ("We have just bought 10 kg sugar for 450", None),
        ("restocked Maggi, 24 packets for 300", None),
        ("bought 5 sacks of atta from the wholesaler for 2000", None),
        ("मैंने शर्मा जी से 20 बोरी चावल 1000 में खरीदे", "शर्मा"),
        ("maine 20 bag chawal kharide 1000 ke", None),
        ("सप्लायर से 24 मैगी पैकेट मंगाए 300 में", None),
        ("సప్లయర్ నుండి 20 బస్తాలు 1000 కి కొన్నాను", None),
        ("శర్మ దగ్గర 24 మ్యాగీ ప్యాకెట్లు 300 కి కొన్నాను", "శర్మ"),
    ],
)
def test_explicit_purchase_language_is_a_purchase(text: str, supplier: str | None) -> None:
    p = understand(text)
    assert p.intent == "purchase"
    assert p.supplier_name == supplier
    assert p.first_name is None  # a supplier is never taken as a customer
    assert p.request is None


@pytest.mark.parametrize(
    "text",
    [
        "Maggi 24 packets 300",  # a product and an amount alone are not a purchase
        "24 Maggi packets for 300",
        "Ramesh purchased goods worth 500",  # a customer's purchase is a sale (Round 2)
        "रमेश ने 500 का सामान खरीदा",
        "రమేష్ 500 సరుకులు కొన్నాడు",
    ],
)
def test_purchases_are_never_inferred_from_products_and_amounts(text: str) -> None:
    assert understand(text).intent != "purchase"


# --- L2: expenses and ambiguous messages ------------------------------------------------------


@pytest.mark.parametrize(
    "text",
    [
        "Record 500 as electricity expense",
        "paid rent 5000",
        "salary 8000 to the helper",
        "बिजली का बिल 800",
        "किराया 5000 दिया",
        "kharcha 200 chai ka",
        "అద్దె 5000 కట్టాను",
        "కరెంటు బిల్లు 800",
    ],
)
def test_expense_language_is_an_expense(text: str) -> None:
    assert understand(text).intent == "expense"


@pytest.mark.parametrize(
    "text",
    [
        "I bought 20 bags and sold 5 to Ramesh for 100",  # purchase and sale
        "paid supplier 500",  # a supplier, but no buying: a supplier payment is not tracked
        "I bought 10 kg sugar for 450 as a shop expense",  # purchase and expense
        "Ramesh repaid 500 rent",  # repayment and expense
        "मैंने 20 बोरी खरीदे और रमेश को 5 बेचे",
        "సప్లయర్ కి 500 ఇచ్చాను",
    ],
)
def test_mixed_signals_are_ambiguous(text: str) -> None:
    assert understand(text).intent == "ambiguous"


# --- L3: quantities ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("I sold 3 Maggi packets for 15 each", [("quantity", 300), ("money", 1500)]),
        ("Ramesh took 3 Maggi packets for 45", [("quantity", 300), ("money", 4500)]),
        ("I purchased 20 rice bags for 1000", [("quantity", 2000), ("money", 100000)]),
        ("Ramesh took 2 kg rice for 90", [("quantity", 200), ("money", 9000)]),  # Round 2
        ("रमेश ने 3 मैगी पैकेट 45 में लिए", [("quantity", 300), ("money", 4500)]),
        ("मैंने 20 बोरी चावल 1000 में खरीदे", [("quantity", 2000), ("money", 100000)]),
        ("రమేష్ 3 మ్యాగీ ప్యాకెట్లు 45 కి తీసుకున్నాడు", [("quantity", 300), ("money", 4500)]),
        ("సప్లయర్ నుండి 20 బస్తాలు 1000 కి కొన్నాను", [("quantity", 2000), ("money", 100000)]),
    ],
)
def test_product_quantities_are_not_money(text: str, expected: list) -> None:
    assert kinds(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Ramesh 500 cash", [("money", 50000)]),
        ("Ramesh paid ₹300 Maggi packets", [("money", 30000)]),  # a currency sign makes it money
        ("Ramesh 300 rupees Maggi packets", [("money", 30000)]),
        ("Ramesh bought 500 worth items", [("money", 50000)]),  # "worth" stops the look-ahead
        ("Ramesh 500 credit packets", [("money", 50000)]),  # a role word stops it
        ("Ramesh 500", [("money", 50000)]),
    ],
)
def test_amounts_keep_their_round_2_meaning(text: str, expected: list) -> None:
    assert kinds(text) == expected


def test_a_quantity_without_an_amount_is_not_a_sale() -> None:
    # Intended L3 change: "200 rice packets" is a count, so there is no amount and no sale
    # (Round 2 already treated "Ravi 2 kg rice" this way).
    assert understand("Ravi 200 rice packets").intent == "unknown"
    assert understand("Ravi 2 kg rice").intent == "unknown"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("cash sale 2 kg rice 60 per kg", [("quantity", 200), ("money", 6000)]),
        ("I sold 3 Maggi packets for 15 each", [("quantity", 300), ("money", 1500)]),
    ],
)
def test_a_unit_price_stays_money(text: str, expected: list[tuple[str, int]]) -> None:
    """L3: an amount followed by "per"/"each" is a price, never a quantity."""
    assert kinds(text) == expected
