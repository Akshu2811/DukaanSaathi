"""Links each amount in a message to the field it describes.

A cue word (for / worth / paid / cash / credit / udhaar / upi …) belongs to an amount when it
is within three tokens of it in the same clause, with no other amount in between.
- A cue next to exactly one amount is owned by that amount.
- A cue between two amounts is ambiguous. It is given to the only one of them that has no
  role yet, which makes both "total 500 cash 200" and "500 total 200 cash" work.
- An amount with two different roles, or with none, stays unresolved. The caller asks.
"""

from dataclasses import dataclass

from app.modules.assistant.nlu.numbers import Mention
from app.modules.assistant.nlu.rules import MODE_ROLE, Cue, Parsed
from app.modules.assistant.nlu.tokens import is_boundary

WINDOW = 3


@dataclass(frozen=True)
class RoleResult:
    mention: Mention
    role: str | None  # total | cash | upi | credit | paid | None
    conflict: bool
    evidence: str  # the words that justify the role, e.g. "for 500"
    with_total: bool = False  # a UPI amount that is also described as the total
    from_model: bool = False  # no cue word: the role was proposed by the LLM (2D)


def _clauses(parsed: Parsed) -> list[int]:
    """Clause id per token index."""
    ids, current = [], 0
    for i in range(len(parsed.tokens)):
        if is_boundary(parsed.tokens, i):
            current += 1
        ids.append(current)
    return ids


def _distance(cue: Cue, m: Mention) -> int:
    if cue.end <= m.start:
        return m.start - cue.end + 1
    if m.end <= cue.start:
        return cue.start - m.end + 1
    return 0


def assign_roles(parsed: Parsed) -> list[RoleResult]:
    amounts = parsed.money
    if not amounts:
        return []
    clause = _clauses(parsed)
    single = len(amounts) == 1
    roles: dict[int, set[str]] = {i: set() for i in range(len(amounts))}
    cue_of: dict[int, list[Cue]] = {i: [] for i in range(len(amounts))}
    ambiguous: list[tuple[Cue, list[int]]] = []

    for cue in parsed.cues:
        if cue.kind == "mode" and single:
            continue  # with one amount, a mode describes the whole sale (grounding.py)
        role = MODE_ROLE[cue.value] if cue.kind == "mode" else cue.value  # type: ignore[index]
        candidates = []
        for idx, m in enumerate(amounts):
            if clause[m.start] != clause[cue.start] or _distance(cue, m) > WINDOW:
                continue
            lo, hi = min(cue.start, m.start), max(cue.end, m.end)
            if any(lo < o.start < hi for o in amounts if o is not m):
                continue  # another amount sits in between
            candidates.append(idx)
        if len(candidates) == 1:
            roles[candidates[0]].add(role)
            cue_of[candidates[0]].append(cue)
        elif len(candidates) > 1:
            ambiguous.append((cue, candidates))

    for cue, candidates in ambiguous:
        role = MODE_ROLE[cue.value] if cue.kind == "mode" else cue.value  # type: ignore[index]
        free = [i for i in candidates if not roles[i]]
        if len(free) == 1:
            roles[free[0]].add(role)
            cue_of[free[0]].append(cue)

    results = []
    for idx, m in enumerate(amounts):
        found = roles[idx]
        with_total = "total" in found
        if "upi" in found:
            found = {"upi"}  # "paid 200 by upi" is a UPI amount, never cash
        elif "cash" in found and "paid" in found:
            found = found - {"paid"}  # "paid 200 cash": the method word says how
        span_start = min([m.start] + [c.start for c in cue_of[idx]])
        span_end = max([m.end] + [c.end for c in cue_of[idx]])
        evidence = parsed.raw[parsed.tokens[span_start].start : parsed.tokens[span_end - 1].end]
        from_model = False
        if not found and m.start in parsed.model_roles:
            # No cue word: use the LLM's grounded proposal (total or paid only;
            # never udhaar or a payment method).
            found, from_model = {parsed.model_roles[m.start]}, True
        results.append(
            RoleResult(
                mention=m,
                role=next(iter(found)) if len(found) == 1 else None,
                conflict=len(found) > 1,
                evidence=evidence,
                # "goods worth 500, paid by UPI": one amount that is both the total and UPI.
                with_total=with_total and found == {"upi"},
                from_model=from_model,
            )
        )
    return results
