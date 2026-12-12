"""LLM extraction (milestone 2D): the model proposes, the backend decides.

The rule-based parser (rules.py, roles.py, grounding.py) stays the authority. The LLM is
asked only about messages the rules cannot fully read (an amount with no cue word, or no
customer name), and its answer is used only after these checks:

1. Schema: the JSON must have the expected fields and types. Amounts are converted to
   integer paise with Decimal (never float arithmetic), and must be positive whole paise.
2. Grounding: every amount the LLM returns must equal an amount numbers.py found in the
   message (200 = ₹200 = "do sau"). One invented or misread amount rejects the whole answer.
3. Agreement: wherever a cue word gives an amount's role, the LLM must agree (a "paid"
   cue is compatible with cash or UPI). One disagreement rejects the whole answer.
4. Limits: the LLM may set a role only for an amount with no cue word, and only total or
   paid. It never decides cash or UPI (a payment method still needs the shopkeeper's own
   word, or the assistant asks), and it never decides udhaar: a credit role from the model is
   dropped, and in a sale it helped read, the unpaid rest is asked about instead of being
   counted as udhaar (grounding.resolve, ask "remainder"). A customer name is used only when every
   word of it appears in the message and the rules found no name. An intent is used only
   when the rules found none.

Anything that fails, or any provider error, leaves the rule-based result unchanged. The
LLM never writes anything; every sale or payment still needs the shopkeeper's explicit yes.
"""

import asyncio
import dataclasses
import logging
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any

from app.core.money import MAX_AMOUNT_PAISE
from app.modules.assistant.nlu import lexicon as lx
from app.modules.assistant.nlu.confirm import classify
from app.modules.assistant.nlu.roles import assign_roles
from app.modules.assistant.nlu.rules import Parsed, capitalize, is_name_word, strip_name_suffix
from app.modules.assistant.nlu.tokens import normalize_text, tokenize
from app.providers.base import LLMProvider, ProviderUnavailableError

logger = logging.getLogger(__name__)

ROLES = ("total", "cash", "upi", "credit", "paid", "unknown")
# Roles the LLM may give an amount that has no cue word. Never a payment method, and never
# udhaar (credit): only the shopkeeper's own words can make an amount udhaar.
MODEL_ROLES = ("total", "paid")

SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "intent": {"type": "string", "enum": ["sale", "repayment", "other"]},
        "customer_name": {"type": ["string", "null"]},
        "amounts": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "value": {"type": "number"},
                    "role": {"type": "string", "enum": list(ROLES)},
                },
                "required": ["value", "role"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["intent", "customer_name", "amounts"],
    "additionalProperties": False,
}

SYSTEM_PROMPT = """You read one message from an Indian kirana shopkeeper (English, Hindi, Telugu,
romanized or mixed) and return JSON only. You never calculate, add, subtract or guess.

intent: "sale" if the customer bought or took goods (even if part was paid now),
"repayment" if the customer paid back old udhaar without buying, else "other".
customer_name: the customer's name exactly as written in the message (same script), without
honorifics like garu, ji, bhai, anna; null if no customer is named.
amounts: every money amount in the message, in the order written, as a number in rupees
(convert number words: "paanch sau" = 500, "రెండు వందలు" = 200). Do not include quantities
(5 kg), phone numbers or dates. role for each amount:
- "total": the bill / price of the goods
- "cash": paid now in cash (only if cash / nakad / నగదు is said)
- "upi": paid now by UPI, PhonePe, GPay, Paytm (only if said)
- "paid": paid now, but the message does not say cash or UPI
- "credit": left as udhaar / baaki / appu
- "unknown": cannot tell
Never invent an amount that is not in the message.

Examples:
"Ramesh bought goods for 500, paid 200 cash" -> {"intent":"sale","customer_name":"Ramesh","amounts":[{"value":500,"role":"total"},{"value":200,"role":"cash"}]}
"Suresh 700 ka maal, 300 diye" -> {"intent":"sale","customer_name":"Suresh","amounts":[{"value":700,"role":"total"},{"value":300,"role":"paid"}]}
"రవి 1000 సరుకులు, 400 UPI ద్వారా ఇచ్చాడు" -> {"intent":"sale","customer_name":"రవి","amounts":[{"value":1000,"role":"total"},{"value":400,"role":"upi"}]}
"रमेश ने पुराना उधार 500 चुकाया" -> {"intent":"repayment","customer_name":"रमेश","amounts":[{"value":500,"role":"paid"}]}"""


@dataclass(frozen=True)
class Proposal:
    intent: str
    customer_name: str | None
    amounts: list[tuple[int, str]]  # (paise, role)


def _paise(value: object) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int | float | str):
        return None
    try:
        paise = Decimal(str(value)) * 100
    except InvalidOperation:
        return None
    if paise != paise.to_integral_value() or not 0 < paise <= MAX_AMOUNT_PAISE:
        return None
    return int(paise)


def validate(data: dict[str, Any]) -> Proposal | None:
    """Check the LLM's JSON against the schema. None if anything is off."""
    intent, name, amounts = data.get("intent"), data.get("customer_name"), data.get("amounts")
    if intent not in ("sale", "repayment", "other") or not isinstance(amounts, list):
        return None
    if name is not None and not isinstance(name, str):
        return None
    parsed: list[tuple[int, str]] = []
    for item in amounts:
        if not isinstance(item, dict) or item.get("role") not in ROLES:
            return None
        if item.get("value") in (0, 0.0) and not isinstance(item.get("value"), bool):
            continue  # "nothing paid" written as 0: not an amount in the message, so skip it
        paise = _paise(item.get("value"))
        if paise is None:
            return None
        parsed.append((paise, item["role"]))
    clean_name = " ".join(name.split()) if isinstance(name, str) and name.strip() else None
    return Proposal(intent=intent, customer_name=clean_name, amounts=parsed)


def needs_model(parsed: Parsed) -> bool:
    """Is the LLM worth asking? Only for a sale or payment message the rules cannot fully
    read. Short answers ("yes", "500", "cash", a surname) and 2C requests never go to it."""
    if parsed.request is not None or not parsed.money or classify(parsed.raw) is not None:
        return False
    if parsed.intent in ("purchase", "expense", "ambiguous"):
        return False  # Round 3 Module 2: decided by explicit words; the LLM never reinterprets them
    if len(parsed.tokens) < 3:  # "500", "200 cash": an answer to a question
        return False
    roles = assign_roles(parsed)
    uncued = any(r.role is None and not r.conflict for r in roles)
    # A missing name matters only for a message that reads like a new sale or payment.
    cues = lx.SALE_WORDS | lx.REPAYMENT_WORDS | lx.PAY_WORDS
    no_name = parsed.first_name is None and not parsed.walk_in and bool(set(parsed.words) & cues)
    return uncued or no_name


def _grounded_name(parsed: Parsed, name: str) -> tuple[str, str | None] | None:
    """The LLM's customer name, only if every word of it is in the message."""
    words = [t.text for t in tokenize(normalize_text(name)) if t.is_word]
    if not 1 <= len(words) <= 3 or any(w in lx.HONORIFICS for w in words):
        return None
    tokens = {t.text for t in parsed.tokens if t.is_word}
    tokens |= {stem for t in parsed.tokens if t.is_word and (stem := strip_name_suffix(t.text))}
    if not all(w in tokens and is_name_word(w) for w in words):
        return None
    return capitalize(words[0]), capitalize(" ".join(words[1:])) if len(words) > 1 else None


def _weak_intent(parsed: Parsed) -> bool:
    """The rules found no word saying sale or payment: "sale" was only their default for a
    message with an amount ("Ravi 500"). Only then may the LLM's intent replace it."""
    if parsed.intent == "unknown":
        return True
    words = set(parsed.words)
    if parsed.intent == "repayment":
        # Read as a payment only because of a word like "gave" / "diya" next to a name, yet
        # the message has two or more amounts, which a payment never has ("Mahesh 600 rice
        # and dal, gave 100" is a sale).
        return not (words & lx.REPAYMENT_WORDS) and len(parsed.money) >= 2
    cues = lx.SALE_WORDS | lx.REPAYMENT_WORDS | lx.PAY_WORDS
    return parsed.intent == "sale" and not (words & cues) and not parsed.modes and not parsed.walk_in


def merge(parsed: Parsed, proposal: Proposal) -> Parsed:
    """Apply a validated proposal to the rules' parse, or return the parse unchanged."""
    mentions = parsed.money
    rule_roles = {r.mention.start: r for r in assign_roles(parsed)}

    # 2. Grounding: each LLM amount must be a different amount from the message.
    matched: dict[int, str] = {}  # mention start -> LLM role
    used: set[int] = set()
    for paise, role in proposal.amounts:
        mention = next((m for m in mentions if m.paise == paise and m.start not in used), None)
        if mention is None:
            logger.info("LLM proposal rejected: an amount is not in the message")
            return parsed
        used.add(mention.start)
        matched[mention.start] = role

    # 3. Agreement with the cue words.
    for start, role in matched.items():
        rule = rule_roles[start]
        if rule.role is None or role == "unknown":
            continue
        compatible = role == rule.role or (rule.role == "paid" and role in ("cash", "upi")) or (
            rule.role in ("cash", "upi") and role == "paid"
        )
        if not compatible:
            logger.info("LLM proposal rejected: it disagrees with a cue word")
            return parsed

    # 4. Limits: only amounts with no cue word, only total / credit / paid. A value that
    # appears twice with no cue cannot be told apart, so neither copy gets a model role.
    values = [m.paise for m in mentions]
    model_roles: dict[int, str] = {}
    for start, role in matched.items():
        rule = rule_roles[start]
        if rule.role is not None or rule.conflict or role == "unknown":
            continue
        if values.count(rule.mention.paise) > 1:
            continue
        role = "paid" if role in ("cash", "upi") else role  # never a method
        if role in MODEL_ROLES:  # "credit" (udhaar) from the model is never applied
            model_roles[start] = role

    changes: dict[str, Any] = {}
    if model_roles:
        changes["model_roles"] = model_roles
    if parsed.first_name is None and not parsed.walk_in and proposal.customer_name:
        name = _grounded_name(parsed, proposal.customer_name)
        if name is not None:
            changes["first_name"], changes["last_name"] = name
    if proposal.intent in ("sale", "repayment") and proposal.intent != parsed.intent and _weak_intent(parsed):
        changes["intent"] = proposal.intent
    if not changes:
        return parsed
    return dataclasses.replace(parsed, extractor="rules+llm", **changes)


async def propose(provider: LLMProvider, text: str) -> Proposal | None:
    try:
        data = await provider.complete_json(SYSTEM_PROMPT, text, SCHEMA)
    except ProviderUnavailableError as exc:
        logger.info("LLM not used: %s", exc)
        return None
    proposal = validate(data)
    if proposal is None:
        logger.info("LLM proposal rejected: it does not match the schema")
    return proposal


def improve(parsed: Parsed, provider: LLMProvider | None) -> Parsed:
    """Ask the LLM about a message the rules could not fully read. Runs with no database
    transaction open. Any failure returns the rules' parse unchanged."""
    if provider is None or not provider.available or not needs_model(parsed):
        return parsed
    try:
        proposal = asyncio.run(propose(provider, parsed.raw))
        return merge(parsed, proposal) if proposal is not None else parsed
    except Exception as exc:  # a second boundary: an LLM problem never fails the turn
        logger.warning("LLM step failed, using the rules: %s", type(exc).__name__)
        return parsed
