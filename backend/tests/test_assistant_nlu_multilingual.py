"""Hindi and Telugu understanding: numbers, names, intents, roles, language detection, yes/no."""

import pytest

from app.modules.assistant.nlu.confirm import classify
from app.modules.assistant.nlu.grounding import (
    answer_paid,
    apply_method,
    ground_repayment,
    ground_sale,
    resolve,
    resolve_repayment,
)
from app.modules.assistant.nlu.language import decide, detect
from app.modules.assistant.nlu.numbers import find_numbers, money
from app.modules.assistant.nlu.rules import parse
from app.modules.assistant.nlu.tokens import normalize_text, tokenize


def amounts(text: str) -> list[int]:
    raw = normalize_text(text)
    return [m.paise // 100 for m in money(find_numbers(raw, tokenize(raw)))]


def test_indic_words_stay_whole() -> None:
    assert [t.text for t in tokenize(normalize_text("రమేష్‌కి 500 సరుకులు"))] == ["రమేష్", "కి", "500", "సరుకులు"]
    assert [t.text for t in tokenize("रमेश को 500 का सामान दिया।")] == [
        "रमेश", "को", "500", "का", "सामान", "दिया", "।",
    ]


# --- Numbers --------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "rupees"),
    [
        # Hindi
        ("पाँच सौ", 500), ("दो सौ पचास", 250), ("डेढ़ सौ", 150), ("ढाई सौ", 250), ("सवा सौ", 125),
        ("पौने दो सौ", 175), ("साढ़े तीन सौ", 350), ("दो हज़ार", 2000), ("डेढ़ हजार", 1500),
        ("साढ़े चार हज़ार", 4500), ("एक लाख", 100000), ("पचास रुपये", 50), ("500 रुपये", 500),
        ("रु. 500", 500), ("५००", 500),
        # Hindi romanized
        ("paanch sau", 500), ("do sau", 200), ("dedh sau", 150), ("sava sau", 125), ("do hazaar", 2000),
        ("pachas rupaye", 50),
        # Telugu
        ("ఐదు వందలు", 500), ("ఐదొందలు", 500), ("రెండు వందల యాభై", 250), ("వెయ్యి", 1000),
        ("వెయ్యి ఐదొందలు", 1500), ("రెండు వేలు", 2000), ("రెండున్నర వేలు", 2500), ("ఒక లక్ష", 100000),
        ("యాభై రూపాయలు", 50), ("500 రూపాయలు", 500), ("రూ. 500", 500), ("౫౦౦", 500),
        # Telugu romanized
        ("aidu vandalu", 500), ("aidondalu", 500), ("rendu velu", 2000), ("yabhai rupayalu", 50),
    ],
)
def test_number_words(text: str, rupees: int) -> None:
    assert amounts(text) == [rupees]


@pytest.mark.parametrize(
    "text",
    [
        "रमेश को सामान दे दो",  # दो = "give", not two
        "do it now",
        "ek kilo chawal",
        "2 किलो चीनी",
        "రెండు కిలోలు బియ్యం",
        "पचास",  # a bare number word is not trusted as money
    ],
)
def test_words_that_are_not_money(text: str) -> None:
    assert amounts(text) == []


# --- Names ----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "first", "last"),
    [
        ("रमेश को 500 का सामान दिया", "रमेश", None),
        ("रमेश कुमार ने 500 का सामान लिया", "रमेश", "कुमार"),
        ("सुरेश जी ने 300 चुकाए", "सुरेश", None),
        ("Ramesh ko 500 ka saman diya", "Ramesh", None),
        ("Ramesh ne 300 rupaye chukaye", "Ramesh", None),
        ("రమేష్‌కి 500 సరుకులు ఇచ్చాను", "రమేష్", None),
        ("రమేష్కి 500 సరుకులు ఇచ్చాను", "రమేష్", None),  # suffix attached without ZWNJ
        ("సురేష్ గారు 500 సరుకులు తీసుకున్నారు", "సురేష్", None),
        ("సురేష్ రెడ్డి 200 కట్టాడు", "సురేష్", "రెడ్డి"),
        ("రమేష్ 500 రూపాయల సరుకులు తీసుకున్నాడు", "రమేష్", None),
        ("Suresh ki 500 sarukulu ichanu", "Suresh", None),
    ],
)
def test_names(text: str, first: str, last: str | None) -> None:
    p = parse(text)
    assert (p.first_name, p.last_name) == (first, last)


# --- Intents and roles ----------------------------------------------------------------------


def fields(text: str) -> dict[str, tuple[int, str]]:
    p = parse(text)
    res = resolve(ground_sale(p, walk_in=p.walk_in))
    assert res.complete, (res.ask, res.problem)
    return {k: (v.paise // 100, v.source) for k, v in res.fields.items()}


@pytest.mark.parametrize(
    ("text", "total", "cash", "credit"),
    [
        ("రమేష్ 500 రూపాయల సరుకులు తీసుకున్నాడు, 200 నగదు ఇచ్చాడు", 500, 200, 300),
        ("రమేష్‌కి 500 సరుకులు ఇచ్చాను, మొత్తం అప్పు", 500, 0, 500),
        ("నగదు అమ్మకం 120", 120, 120, 0),
        ("Suresh ki 500 sarukulu ichanu, motham appu", 500, 0, 500),
        ("रमेश ने 500 का सामान लिया, 200 नकद दिए", 500, 200, 300),
        ("रमेश को 500 का सामान दिया, पूरा उधार", 500, 0, 500),
        ("रमेश ने साढ़े तीन सौ का सामान लिया, सवा सौ नकद दिए", 350, 125, 225),
        ("नकद बिक्री 120", 120, 120, 0),
        ("Ramesh ko 500 ka saman diya, 200 nakad diye", 500, 200, 300),
    ],
)
def test_sales(text: str, total: int, cash: int, credit: int) -> None:
    f = fields(text)
    assert (f["total"][0], f["cash"][0], f["upi"][0], f["credit"][0]) == (total, cash, 0, credit)


@pytest.mark.parametrize(
    ("text", "total", "paid", "credit"),
    [
        # "paid" words that do not say cash or UPI (2U): the method is asked, never assumed.
        ("రమేష్ ఐదొందలు సరుకులు తీసుకున్నాడు, పూర్తిగా ఇచ్చాడు", 500, 500, 0),
        ("రమేష్ 500 సరుకులు తీసుకున్నాడు, 300 అప్పు", 500, 200, 300),
        ("सुरेश ने डेढ़ सौ का सामान लिया, पूरे पैसे दिए", 150, 150, 0),
        ("रमेश ने 500 का सामान लिया, 300 उधार", 500, 200, 300),
        ("Ramesh ne paanch sau ka saman liya, poore paise diye", 500, 500, 0),
    ],
)
def test_sales_where_the_method_is_asked(text: str, total: int, paid: int, credit: int) -> None:
    p = parse(text)
    grounded = ground_sale(p, walk_in=p.walk_in)
    res = resolve(grounded)
    assert res.ask == "method" and res.detail["amount_paise"] == paid * 100
    for method, other in (("cash", "upi"), ("upi", "cash")):
        answered = ground_sale(p, walk_in=p.walk_in)
        apply_method(answered, method, res.detail, method)  # type: ignore[arg-type]
        done = resolve(answered)
        assert done.complete
        got = {k: v.paise // 100 for k, v in done.fields.items()}
        assert (got["total"], got[method], got[other], got["credit"]) == (total, paid, 0, credit)


def test_hindi_sale_phrase_is_not_a_payment() -> None:
    # "का सामान दिया" (gave goods worth 500) must be the total, never cash.
    f = fields("रमेश को 500 का सामान दिया, पूरा उधार")
    assert f["total"][1] == "explicit"
    assert f["cash"] == (0, "structural")


@pytest.mark.parametrize(
    "text", ["రమేష్ 500 200", "रमेश 500 200", "Ramesh 500 200", "రమేష్ 500 సరుకులు 200"]
)
def test_unlabelled_amounts_are_asked(text: str) -> None:
    p = parse(text)
    res = resolve(ground_sale(p, walk_in=False))
    assert res.ask in ("total", "paid")
    assert not res.complete


@pytest.mark.parametrize(
    ("text", "rupees"),
    [
        ("Ramesh paid 200", 200),
        ("Ramesh repaid 150", 150),
        ("रमेश ने 300 रुपये चुकाए", 300),
        ("रमेश ने 200 दिए", 200),
        ("Ramesh ne 300 rupaye chukaye", 300),
        ("Ramesh ne udhaar ke 300 wapas kiye", 300),
        ("రమేష్ 300 కట్టాడు", 300),
        ("సురేష్ రెడ్డి అప్పు 200 తీర్చాడు", 200),
        ("రమేష్ 250 తిరిగి ఇచ్చాడు", 250),
    ],
)
def test_repayments(text: str, rupees: int) -> None:
    p = parse(text)
    assert p.intent == "repayment"
    grounded = ground_repayment(p)
    res = resolve_repayment(grounded)
    assert res.fields["repayment"].paise == rupees * 100
    # None of these say cash or UPI, so the method is asked (2U), never assumed.
    assert res.ask == "method" and grounded.method is None


@pytest.mark.parametrize(
    ("text", "rupees", "method"),
    [
        ("Ramesh paid 200 cash", 200, "cash"),
        ("Ramesh paid 500 through UPI towards his pending balance", 500, "upi"),
        ("रमेश ने 300 रुपये नकद चुकाए", 300, "cash"),
        ("रवि ने अपने पुराने उधार में से 500 UPI से दिए", 500, "upi"),
        ("రమేష్ 300 నగదు కట్టాడు", 300, "cash"),
        ("రవి పాత బాకీలో 500 UPI ద్వారా చెల్లించాడు", 500, "upi"),
    ],
)
def test_repayments_with_a_method(text: str, rupees: int, method: str) -> None:
    p = parse(text)
    assert p.intent == "repayment"
    grounded = ground_repayment(p)
    res = resolve_repayment(grounded)
    assert res.complete
    assert res.fields["repayment"].paise == rupees * 100
    assert grounded.method == method


def test_repayment_with_two_amounts_is_asked() -> None:
    p = parse("Ramesh paid 200 and 300")
    assert resolve_repayment(ground_repayment(p)).ask == "repayment"


@pytest.mark.parametrize(
    "text",
    [
        "रमेश ने 300 फोनपे से दिए",
        "रमेश ने 300 गूगल पे से दिए",
        "Ramesh ne 300 paytm se diye",
        "రమేష్ 200 ఫోన్ పే లో కట్టాడు",
        "Ramesh paid 200 by gpay",
    ],
)
def test_upi_repayments_are_upi_never_cash(text: str) -> None:
    p = parse(text)
    assert p.upi
    grounded = ground_repayment(p)
    assert grounded.method == "upi"
    assert grounded.fields["repayment"].paise in (20_000, 30_000)


def test_upi_part_of_a_sale_is_upi_never_cash() -> None:
    p = parse("రమేష్‌కి 500 సరుకులు ఇచ్చాను, 200 ఫోన్‌పే లో ఇచ్చాడు")
    res = resolve(ground_sale(p, walk_in=False))
    assert res.complete
    got = {k: v.paise // 100 for k, v in res.fields.items()}
    assert (got["total"], got["upi"], got["cash"], got["credit"]) == (500, 200, 0, 300)


@pytest.mark.parametrize(
    ("reply", "expected"),
    [
        ("సున్నా", {"cash": 0, "upi": 0}),
        ("ఏమీ ఇవ్వలేదు", {"cash": 0, "upi": 0}),
        ("మొత్తం అప్పు", {"cash": 0, "upi": 0}),
        ("कुछ नहीं", {"cash": 0, "upi": 0}),
        ("पूरा उधार", {"cash": 0, "upi": 0}),
        ("पूरा", {"paid": 500}),  # paid in full, method still to ask
        ("మొత్తం", {"paid": 500}),
        ("200", {"paid": 200}),
        ("200 नकद", {"cash": 200}),
        ("200 UPI से", {"upi": 200}),
        ("200 నగదు, 100 UPI", {"cash": 200, "upi": 100}),
    ],
)
def test_paid_answers_in_hindi_and_telugu(reply: str, expected: dict[str, int]) -> None:
    p = parse("Ramesh bought goods for 500")
    grounded = ground_sale(p, walk_in=False)
    updates = answer_paid(parse(reply), grounded)
    assert updates is not None
    assert {k: v.paise // 100 for k, v in updates.items()} == expected


# --- Language -------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "language"),
    [
        ("రమేష్ 500 సరుకులు తీసుకున్నాడు", "te"),
        ("रमेश ने 500 का सामान लिया", "hi"),
        ("Ramesh ko 500 ka saman diya", "hi"),
        ("Ramesh ne 300 rupaye chukaye", "hi"),
        ("Ramesh ki 500 sarukulu ichanu motham appu", "te"),
        ("Ramesh bought goods for 500", "en"),
        ("Suresh కి 500 సరుకులు", "te"),  # an English name inside a Telugu sentence
        ("500", None),
        ("ok", None),
        ("Ramesh Kumar", None),
    ],
)
def test_detect(text: str, language: str | None) -> None:
    assert detect(text).language == language


def test_decide_keeps_the_conversation_language_for_short_replies() -> None:
    assert decide("500", current="te", override=None) == "te"
    assert decide("yes", current="hi", override=None) == "hi"
    assert decide("रमेश ने 500 का सामान लिया", current="te", override=None) == "hi"
    assert decide("Ramesh bought goods for 500", current="te", override="te") == "te"  # manual wins


# --- Yes / no -------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "decision"),
    [
        ("हाँ", "yes"), ("हां जी", "yes"), ("ठीक है", "yes"), ("haan", "yes"), ("haan ji save karo", "yes"),
        ("नहीं", "no"), ("nahi", "no"), ("रद्द करो", "cancel"),
        ("అవును", "yes"), ("సరే", "yes"), ("అవునండి సేవ్ చేయండి", "yes"), ("avunu", "yes"),
        ("వద్దు", "no"), ("కాదు", "no"), ("రద్దు చేయండి", "cancel"),
        ("हाँ नहीं", None), ("అవును 500", None),
    ],
)
def test_yes_no_in_hindi_and_telugu(text: str, decision: str | None) -> None:
    assert classify(text) == decision
