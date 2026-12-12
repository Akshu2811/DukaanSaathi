"""Round 3 Module 2: a product line for a chat sale, found without guessing.

A sale message gets a product line only when it names exactly one quantity ("2 kg", "3 packets")
and its other words exactly match one active product of the shop (name or confirmed alias,
products.resolve). Anything else, an unknown product, two quantities, an ambiguous name, leaves
the sale exactly as in Round 2: a total with no product line. The line's total is the sale total.
Read-only: nothing here writes.
"""

from typing import Any

from sqlalchemy.orm import Session

from app.modules.assistant.nlu import lexicon as lx
from app.modules.assistant.nlu.rules import Parsed
from app.modules.products import service as products


def line_from(db: Session, shop_id: int, parsed: Parsed) -> dict[str, Any] | None:
    quantities = [m for m in parsed.mentions if m.kind == "quantity"]
    if len(quantities) != 1:
        return None
    covered = {i for m in parsed.mentions for i in range(m.start, m.end)}
    names = {(parsed.first_name or "").lower(), (parsed.last_name or "").lower()}
    words = [
        t.text
        for i, t in enumerate(parsed.tokens)
        if i not in covered
        and not t.is_number
        and t.text not in lx.HONORIFICS
        and t.text not in names
    ]
    if not words:
        return None
    # Other words ("of", "for", "cash") are harmless: resolve() accepts only a run of words that
    # exactly equals a product name or confirmed alias. Grocery words such as "rice" are known
    # to the parser, so they must not be filtered out here.
    match = products.resolve(db, shop_id, words)
    if match.status != "found":
        return None
    product = match.products[0]
    if not product.is_active:
        return None
    # A quantity mention holds hundredths (2.5 kg -> 250); stock uses thousandths.
    return {"product_id": product.id, "product_name": product.name, "quantity_milli": quantities[0].paise * 10}


def unit_price_said(parsed: Parsed) -> bool:
    """True when an amount is followed (within two words) by a unit-price word: "15 each",
    "15 per packet", "15 रुपये प्रति", "15 రూపాయల చొప్పున". The total is then unknown: the
    assistant asks for it instead of taking the unit price as the total or multiplying."""
    for m in parsed.mentions:
        if m.kind != "money":
            continue
        after = parsed.tokens[m.end : m.end + 2]
        if any(t.text in lx.UNIT_PRICE_WORDS for t in after):
            return True
    return False
