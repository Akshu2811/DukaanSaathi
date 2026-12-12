"""Finds the numbers in a message and decides which of them are amounts of money.

Every amount is converted to integer paise by splitting strings (digits) or by integer
arithmetic in quarter-rupees (number words such as डेढ़ सौ = 150, सवा सौ = 125). Floats are
never used.

Numbers that are not money keep another kind, so they are never mistaken for amounts:
quantities ("5 kg", "2 किलो"), mobile numbers (10+ digits), dates ("12/11") and times.

Number WORDS (English, Hindi, Telugu, native or romanized) count as money only when they
contain a scale word (hundred / सौ / వంద …) or are followed by a currency word (rupees /
रुपये / రూపాయలు). This keeps everyday words that are also numbers ("दो" = two / give,
"ek" = one / a) from turning into amounts.
"""

from dataclasses import dataclass
from typing import Literal

from app.core.money import MAX_AMOUNT_PAISE
from app.modules.assistant.nlu import lexicon as lx
from app.modules.assistant.nlu.tokens import Token

Kind = Literal["money", "quantity", "phone", "other"]

_UNITS = frozenset(
    {
        "kg", "kgs", "kilo", "kilos", "g", "gm", "gms", "gram", "grams", "l", "ltr", "ltrs",
        "litre", "litres", "liter", "liters", "ml", "packet", "packets", "pkt", "pkts", "pc",
        "pcs", "piece", "pieces", "dozen", "bag", "bags", "bottle", "bottles", "box", "boxes",
        "units", "unit", "nos", "items", "item",
        "किलो", "ग्राम", "लीटर", "पैकेट", "दर्जन", "बोतल", "थैली", "पीस",
        "కిలో", "కిలోలు", "కేజీ", "కేజీలు", "గ్రాములు", "లీటర్", "లీటర్లు", "ప్యాకెట్", "ప్యాకెట్లు",
        "డజను", "బస్తా", "సీసా",
        # Round 3 Module 2 (L3): bulk and plural units used for purchases and product sales
        "sack", "sacks", "tin", "tins", "jar", "jars", "carton", "cartons", "crate", "crates",
        "tray", "trays", "pouch", "pouches", "strip", "strips", "pack", "packs", "loaf", "loaves",
        "बोरी", "बोरियां", "बोरियाँ", "बोरे", "डिब्बा", "डिब्बे", "बोतलें", "थैलियां", "पैकेटों",
        "किलोग्राम", "दर्जनों", "bori", "boriyan", "dibba", "dibbe", "packet", "kilo",
        "బస్తాలు", "సీసాలు", "డబ్బా", "డబ్బాలు", "ముక్కలు", "ప్యాకెట్స్", "కేజీల", "లీటర్ల",
        "bastha", "basthalu", "bastalu",
    }
)  # fmt: skip
_CURRENCY_BEFORE = frozenset({"₹", "rs", "inr", "रु", "रू", "రూ"})
_CURRENCY_AFTER = frozenset(
    {"rupees", "rupee", "rs", "₹", "bucks", "रुपये", "रुपए", "रुपया", "रुपयों", "रु", "रू",
     "rupaye", "rupay", "rupiya", "rupya", "rupaiye", "రూపాయలు", "రూపాయల", "రూపాయి", "రూ",
     "rupayalu", "rupayala", "rupai"}
)  # fmt: skip

# Values in whole rupees. ("unit", n) adds; ("scale", n) multiplies; ("hundreds", n) is a
# one-word "n hundred" (Telugu ఐదొందలు); ("frac", quarters) is a Hindi/Telugu fraction prefix.
_UNIT_WORDS: dict[str, int] = {
    # English
    "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
    "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13,
    "fourteen": 14, "fifteen": 15, "sixteen": 16, "seventeen": 17, "eighteen": 18,
    "nineteen": 19, "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60,
    "seventy": 70, "eighty": 80, "ninety": 90,
    # Hindi (Devanagari)
    "एक": 1, "दो": 2, "तीन": 3, "चार": 4, "पाँच": 5, "पांच": 5, "छह": 6, "छः": 6, "छे": 6,
    "सात": 7, "आठ": 8, "नौ": 9, "दस": 10, "ग्यारह": 11, "बारह": 12, "तेरह": 13, "चौदह": 14,
    "पंद्रह": 15, "पन्द्रह": 15, "सोलह": 16, "सत्रह": 17, "अठारह": 18, "उन्नीस": 19, "बीस": 20,
    "पच्चीस": 25, "तीस": 30, "पैंतीस": 35, "चालीस": 40, "पैंतालीस": 45, "पचास": 50,
    "पचपन": 55, "साठ": 60, "पैंसठ": 65, "सत्तर": 70, "पचहत्तर": 75, "अस्सी": 80, "पचासी": 85,
    "नब्बे": 90, "पंचानवे": 95,
    # Hindi (romanized)
    "ek": 1, "do": 2, "teen": 3, "char": 4, "chaar": 4, "paanch": 5, "panch": 5, "chhe": 6,
    "che": 6, "saat": 7, "aath": 8, "nau": 9, "das": 10, "gyarah": 11, "barah": 12,
    "pandrah": 15, "bees": 20, "pachees": 25, "pachchis": 25, "tees": 30, "chalis": 40,
    "chalees": 40, "pachas": 50, "pachaas": 50, "saath": 60, "sattar": 70, "pachattar": 75,
    "assi": 80, "nabbe": 90,
    # Telugu (script)
    "ఒకటి": 1, "ఒక": 1, "రెండు": 2, "మూడు": 3, "నాలుగు": 4, "ఐదు": 5, "అయిదు": 5, "ఆరు": 6,
    "ఏడు": 7, "ఎనిమిది": 8, "తొమ్మిది": 9, "పది": 10, "పదకొండు": 11, "పన్నెండు": 12,
    "పదిహేను": 15, "ఇరవై": 20, "పాతిక": 25, "ముప్పై": 30, "నలభై": 40, "యాభై": 50,
    "అరవై": 60, "డెబ్బై": 70, "ఎనభై": 80, "తొంభై": 90, "నూరు": 100,
    # Telugu (romanized)
    "okati": 1, "oka": 1, "rendu": 2, "moodu": 3, "mudu": 3, "naalugu": 4, "nalugu": 4,
    "aidu": 5, "aidhu": 5, "aaru": 6, "edu": 7, "enimidi": 8, "tommidi": 9, "padi": 10,
    "iravai": 20, "muppai": 30, "nalabhai": 40, "yabhai": 50, "yaabhai": 50, "aravai": 60,
    "debbai": 70, "enabhai": 80, "tombhai": 90, "nooru": 100,
}  # fmt: skip
_SCALE_WORDS: dict[str, int] = {
    "hundred": 100, "thousand": 1_000, "lakh": 100_000, "lakhs": 100_000, "lac": 100_000,
    "crore": 10_000_000,
    "सौ": 100, "हज़ार": 1_000, "हजार": 1_000, "लाख": 100_000, "करोड़": 10_000_000,
    "sau": 100, "hazaar": 1_000, "hazar": 1_000, "hajar": 1_000, "hajaar": 1_000,
    "వంద": 100, "వందలు": 100, "వందల": 100, "వెయ్యి": 1_000, "వేలు": 1_000, "వేల": 1_000,
    "లక్ష": 100_000, "లక్షలు": 100_000, "లక్షల": 100_000,
    "vanda": 100, "vandalu": 100, "vandala": 100, "veyyi": 1_000, "velu": 1_000, "vela": 1_000,
    "laksha": 100_000, "lakshalu": 100_000,
}  # fmt: skip
# Telugu one-word hundreds: ఐదొందలు = 500.
_HUNDREDS_WORDS: dict[str, int] = {
    "రెండొందలు": 2, "రెండొందల": 2, "మూడొందలు": 3, "మూడొందల": 3, "నాలుగొందలు": 4,
    "నాలుగొందల": 4, "ఐదొందలు": 5, "ఐదొందల": 5, "అయిదొందలు": 5, "ఐదువందలు": 5,
    "ఆరొందలు": 6, "ఆరొందల": 6, "ఏడొందలు": 7, "ఏడొందల": 7, "ఎనిమిదొందలు": 8,
    "తొమ్మిదొందలు": 9, "రెండువందలు": 2, "మూడువందలు": 3,
    "rendondalu": 2, "mudondalu": 3, "moodondalu": 3, "nalugondalu": 4, "aidondalu": 5,
    "arondalu": 6, "edondalu": 7, "enimidondalu": 8, "tommidondalu": 9,
}  # fmt: skip
# Fraction prefixes in quarter-rupees: डेढ़ = 1½, ढाई = 2½ (complete numbers that multiply a
# following scale); साढ़े = +½, सवा = +¼, पौने = −¼ (adjust the number that follows).
_FIXED_FRACTIONS = {"डेढ़": 6, "डेढ": 6, "dedh": 6, "ढाई": 10, "dhai": 10, "adhai": 10,
                    "ఒకటిన్నర": 6, "రెండున్నర": 10, "okatinnara": 6, "rendunnara": 10}  # fmt: skip
_ADJUST_FRACTIONS = {"साढ़े": 2, "साढे": 2, "sadhe": 2, "saade": 2, "saadhe": 2,
                     "सवा": 1, "sava": 1, "sawa": 1, "पौने": -1, "paune": -1, "pone": -1}  # fmt: skip

NUMBER_WORDS = (
    frozenset(_UNIT_WORDS)
    | frozenset(_SCALE_WORDS)
    | frozenset(_HUNDREDS_WORDS)
    | frozenset(_FIXED_FRACTIONS)
    | frozenset(_ADJUST_FRACTIONS)
)


@dataclass(frozen=True)
class Mention:
    paise: int
    kind: Kind
    start: int  # token index (inclusive)
    end: int  # token index (exclusive)
    text: str  # the original text of the number, with any currency word


def _digits_to_paise(token: str) -> tuple[int, bool] | None:
    """Return (paise, is_phone_like) for a digit token such as '1,25,000.50' or '2k'."""
    thousands = token.endswith("k")
    body = token[:-1] if thousands else token
    body = body.replace(",", "")
    rupees_text, _, fraction = body.partition(".")
    if not rupees_text.isdigit() or (fraction and (not fraction.isdigit() or len(fraction) > 2)):
        return None
    if thousands and fraction:
        return None
    phone_like = not fraction and not thousands and len(rupees_text) >= 10
    rupees = int(rupees_text) * (1000 if thousands else 1)
    return rupees * 100 + (int(fraction.ljust(2, "0")) if fraction else 0), phone_like


def _words_paise(words: list[str]) -> tuple[int, bool]:
    """(paise, has_scale) for a run of number words, computed in quarter-rupees."""
    total = current = 0  # quarter-rupees
    adjust = 0  # pending साढ़े / सवा / पौने adjustment for the next number
    has_scale = False
    for w in words:
        if w in _UNIT_WORDS:
            current += _UNIT_WORDS[w] * 4 + adjust
            adjust = 0
        elif w in _FIXED_FRACTIONS:
            current += _FIXED_FRACTIONS[w]
        elif w in _ADJUST_FRACTIONS:
            adjust = _ADJUST_FRACTIONS[w]
        elif w in _HUNDREDS_WORDS:
            has_scale = True
            current = (current + _HUNDREDS_WORDS[w] * 4) * 100
        elif w in _SCALE_WORDS:
            has_scale = True
            scale = _SCALE_WORDS[w]
            base = current if current else 4 + adjust  # "सवा सौ" = 1¼ × 100
            adjust = 0
            if scale == 100:
                current = base * 100
            else:
                total += base * scale
                current = 0
    return (total + current) * 25, has_scale


def _text_of(raw: str, tokens: list[Token], start: int, end: int) -> str:
    return raw[tokens[start].start : tokens[end - 1].end]


# Round 3 Module 2 (L3): "3 Maggi packets", "20 rice bags", "20 बोरी चावल". A unit word may follow
# the number after at most this many product-name words. A word between them that the
# lexicons give another meaning (a payment, role, sale, currency or number word, or a
# connector such as "worth" or "for") stops the look-ahead, so Round 2 amounts keep their meaning.
_PRODUCT_WORDS_BEFORE_UNIT = 2


def _blocks_quantity(text: str) -> bool:
    if text in lx.GROCERY_WORDS:
        return False  # "20 rice bags": a grocery word is part of the product name
    return (
        text in _QUANTITY_BLOCKERS
        or text in _CURRENCY_AFTER
        or text in _CURRENCY_BEFORE
        or text in NUMBER_WORDS
        or text[:1].isdigit()
    )


def _unit_after_product(tokens: list[Token], end: int) -> bool:
    """True when a unit word follows within _PRODUCT_WORDS_BEFORE_UNIT product-name words."""
    for k in range(end, min(end + _PRODUCT_WORDS_BEFORE_UNIT, len(tokens))):
        t = tokens[k]
        if not t.is_word or _blocks_quantity(t.text):
            return False
        if k + 1 < len(tokens) and tokens[k + 1].text in _UNITS:
            return True
    return False


def find_numbers(raw: str, tokens: list[Token]) -> list[Mention]:
    mentions: list[Mention] = []
    i = 0
    while i < len(tokens):
        t = tokens[i]
        start, value_paise, phone_like, from_words, has_scale = i, None, False, False, False

        if t.is_number:
            parsed = _digits_to_paise(t.text)
            if parsed is None:
                mentions.append(Mention(0, "other", i, i + 1, t.text))
                i += 1
                continue
            value_paise, phone_like = parsed
            end = i + 1
        elif t.text in NUMBER_WORDS or (
            t.text in {"a", "an"} and i + 1 < len(tokens) and tokens[i + 1].text in _SCALE_WORDS
        ):
            j = i
            words: list[str] = []
            while j < len(tokens) and (
                tokens[j].text in NUMBER_WORDS
                or (tokens[j].text in {"a", "an"} and j + 1 < len(tokens) and tokens[j + 1].text in _SCALE_WORDS)
                or (tokens[j].text in {"and", "और"} and words and j + 1 < len(tokens) and tokens[j + 1].text in NUMBER_WORDS)
            ):
                if tokens[j].text in NUMBER_WORDS:
                    words.append(tokens[j].text)
                j += 1
            value_paise, has_scale = _words_paise(words)
            from_words = True
            end = j
        else:
            i += 1
            continue

        kind: Kind = "phone" if phone_like else "money"
        # Currency sign before: "₹500", "rs 500", "rs. 500", "रु. 500".
        if start > 0 and tokens[start - 1].text in _CURRENCY_BEFORE:
            start -= 1
        elif start > 1 and tokens[start - 1].text == "." and tokens[start - 2].text in _CURRENCY_BEFORE:
            start -= 2
        nxt = tokens[end].text if end < len(tokens) else ""
        after = tokens[end + 1].text if end + 1 < len(tokens) else ""
        before = tokens[i - 1].text if i > 0 else ""
        currency_after = nxt in _CURRENCY_AFTER
        if nxt in _UNITS:
            kind, end = "quantity", end + 1
        elif kind == "money" and start == i and not currency_after and _unit_after_product(tokens, end):
            kind = "quantity"  # L3: "3 Maggi packets" (the product name sits between number and unit)
        elif nxt in {"am", "pm", "%", "x", "बजे", "గంటలకు"} or (nxt == ":" and after[:1].isdigit()):
            kind = "other"
        elif nxt == "/" and after[:1].isdigit():
            kind = "other"  # a date such as 12/11
        elif before in {"/", ":"} and i > 1 and tokens[i - 2].is_number:
            kind = "other"  # the second half of a date or time
        elif nxt == "/" and after == "-":
            end += 2  # "500/-"
        elif currency_after:
            end += 1
        if from_words and kind == "money" and not (has_scale or currency_after or start < i):
            kind = "other"  # a bare number word is not trusted as an amount
        if kind == "money" and value_paise is not None and value_paise > MAX_AMOUNT_PAISE:
            kind = "other"

        mentions.append(Mention(value_paise or 0, kind, start, end, _text_of(raw, tokens, start, end)))
        i = end
    return mentions


def money(mentions: list[Mention]) -> list[Mention]:
    return [m for m in mentions if m.kind == "money"]


# Words that are never part of a product name between a number and its unit (see L3 above).
_QUANTITY_BLOCKERS = (
    lx.STOP | lx.SALE_WORDS | lx.PAY_WORDS | lx.REPAYMENT_WORDS | lx.ZERO_WORDS | lx.ALL_WORDS
    | lx.YES | lx.NO | lx.CANCEL | lx.NAME_MARKERS | lx.QUESTION_WORDS
    # "60 per kg" is a price per unit, never a quantity of 60.
    | lx.UNIT_PRICE_WORDS
    | frozenset(w for group in (*lx.ROLE_CUES.values(), *lx.MODE_CUES.values()) for p in group for w in p)
)
