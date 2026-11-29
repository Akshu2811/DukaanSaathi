"""Manual evaluation of LLM extraction (milestone 2D) against tests/fixtures/llm_eval.json.

Uses the real Sarvam key from .env (never printed) and makes one API call per utterance
(60 calls; a few rupees of credits at most). It is not part of the automated tests.

    cd backend; .\\.venv\\Scripts\\python.exe scripts\\evaluate_llm.py

Reports:
- model accuracy: intent, customer name and amount roles, exactly as the model returned them,
  and how many answers contained an amount that is not in the message;
- the hybrid result the app actually uses (rules first, the model only for what the rules
  could not read, after grounding and agreement checks): how many messages became fully
  understood, and, most important, how many fields were set WRONG (must be 0).
"""

import asyncio
import json
import sys
import time
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import Settings  # noqa: E402
from app.modules.assistant.nlu import llm  # noqa: E402
from app.modules.assistant.nlu.grounding import HOLD, ground_repayment, ground_sale, resolve  # noqa: E402
from app.modules.assistant.nlu.requests import understand  # noqa: E402
from app.modules.assistant.nlu.tokens import normalize_text  # noqa: E402
from app.providers.sarvam import SarvamLLM  # noqa: E402

FIXTURE = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "llm_eval.json"


def expected_roles(item: dict) -> dict[int, set[str]]:
    return {int(v) * 100: set(r.split("|")) for v, r in item["roles"].items()}


def same_name(a: str | None, b: str | None) -> bool:
    norm = lambda s: normalize_text(s).casefold() if s else None  # noqa: E731
    return norm(a) == norm(b)


def wrong_fields(parsed, item: dict) -> tuple[int, bool]:  # type: ignore[no-untyped-def]
    """(fields whose amount has a role the fixture does not allow, fully understood?)"""
    allowed = expected_roles(item)
    if parsed.intent == "repayment":
        grounded = ground_repayment(parsed)
        fields = {k: v for k, v in grounded.fields.items()}
        roles = {"repayment": {"paid", "cash", "upi", "credit"}}
        wrong = sum(1 for k, v in fields.items() if v.paise in allowed and not (allowed[v.paise] & roles[k]))
        intent_wrong = item["intent"] != "repayment"
        return wrong + int(intent_wrong), bool(fields) and not intent_wrong
    grounded = ground_sale(parsed, walk_in=parsed.walk_in)
    res = resolve(grounded)
    wrong = 0
    for name, ev in grounded.fields.items():
        if ev.source == "derived" or ev.paise == 0 or ev.paise not in allowed:
            continue
        role = "paid" if name == HOLD else name
        ok = role in allowed[ev.paise] or (role == "paid" and allowed[ev.paise] & {"cash", "upi"})
        wrong += 0 if ok else 1
    intent_wrong = item["intent"] != "sale"
    understood = res.ask in (None, "method", "paid") and res.problem is None and not intent_wrong
    return wrong + int(intent_wrong), understood


async def main() -> None:
    settings = Settings()
    if not settings.sarvam_api_key:
        sys.exit("SARVAM_API_KEY is not set in .env (or is still the placeholder).")
    provider = SarvamLLM(settings)
    items = json.loads(FIXTURE.read_text(encoding="utf-8"))
    stats: Counter[str] = Counter()
    by_lang: dict[str, Counter[str]] = {}
    latencies: list[float] = []
    failures: list[str] = []

    for index, item in enumerate(items, 1):
        lang = by_lang.setdefault(item["lang"], Counter())
        parsed = understand(item["text"])
        started = time.monotonic()
        proposal = await llm.propose(provider, parsed.raw)
        latencies.append(time.monotonic() - started)
        if proposal is None:
            stats["no_answer"] += 1
            failures.append(f"#{index} ({item['lang']}): no usable answer")
            continue
        allowed = expected_roles(item)
        returned = dict(proposal.amounts)  # paise -> role (last wins on duplicates)
        invented = [p for p, _ in proposal.amounts if p not in allowed]
        intent_ok = proposal.intent == item["intent"]
        name_ok = same_name(proposal.customer_name, item["name"])
        roles_ok = not invented and all(
            returned.get(p) in roles or (returned.get(p) == "paid" and roles & {"cash", "upi"}) for p, roles in allowed.items()
        )
        for key, ok in (("intent", intent_ok), ("name", name_ok), ("roles", roles_ok), ("exact", intent_ok and name_ok and roles_ok)):
            stats[key] += ok
            lang[key] += ok
        lang["n"] += 1
        stats["invented"] += bool(invented)
        if not (intent_ok and name_ok and roles_ok):
            failures.append(
                f"#{index} ({item['lang']}): intent {'ok' if intent_ok else proposal.intent}, "
                f"name {'ok' if name_ok else 'wrong'}, roles {'ok' if roles_ok else 'wrong'}"
                + (", INVENTED AMOUNT" if invented else "")
            )

        # The hybrid the app uses: the model only where the rules need it, after the checks.
        rules_wrong, rules_understood = wrong_fields(parsed, item)
        used = llm.needs_model(parsed)
        hybrid = llm.merge(parsed, proposal) if used else parsed
        hybrid_wrong, hybrid_understood = wrong_fields(hybrid, item)
        stats["model_consulted"] += used
        stats["model_applied"] += hybrid.extractor == "rules+llm"
        stats["rules_understood"] += rules_understood
        stats["hybrid_understood"] += hybrid_understood
        stats["rules_wrong_fields"] += rules_wrong
        stats["hybrid_wrong_fields"] += hybrid_wrong

    n = len(items)
    answered = n - stats["no_answer"]
    print(f"Model: {settings.sarvam_llm_model} | utterances: {n} | usable answers: {answered}")
    print(f"Latency: median {sorted(latencies)[len(latencies) // 2]:.1f}s, max {max(latencies):.1f}s")
    print("\nModel alone (as returned):")
    for key in ("intent", "name", "roles", "exact"):
        print(f"  {key:7} {stats[key]}/{answered} ({100 * stats[key] / max(answered, 1):.0f}%)")
    print(f"  answers containing an amount not in the message: {stats['invented']}")
    for code, lang in sorted(by_lang.items()):
        print(f"  {code}: exact {lang['exact']}/{lang['n']}, roles {lang['roles']}/{lang['n']}, intent {lang['intent']}/{lang['n']}")
    print("\nWhat the app does (rules first, model only where needed, after checks):")
    print(f"  model consulted for {stats['model_consulted']} messages, its answer applied to {stats['model_applied']}")
    print(f"  fully understood: rules alone {stats['rules_understood']}/{n}, rules + model {stats['hybrid_understood']}/{n}")
    print(f"  wrong fields:     rules alone {stats['rules_wrong_fields']}, rules + model {stats['hybrid_wrong_fields']}")
    if failures:
        print("\nModel mistakes (the checks decide whether any of these could matter):")
        for line in failures:
            print("  " + line)


if __name__ == "__main__":
    asyncio.run(main())
