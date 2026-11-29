"""Milestone 2D: LLM extraction is checked against the rules before it is used.

Every test uses a fake LLM (no network, no credits). The model may only fill gaps the rules
leave (a role for an amount with no cue word, a missing name); it never invents amounts,
never decides cash or UPI, and never saves anything.
"""

import dataclasses
import http.client
import json
import threading
import time
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.modules.assistant.locales import en
from app.modules.assistant.nlu import llm
from app.modules.assistant.nlu.grounding import (
    answer_remainder,
    apply_method,
    ground_repayment,
    ground_sale,
    resolve,
)
from app.modules.assistant.nlu.numbers import money
from app.modules.assistant.nlu.requests import understand
from app.providers.base import LLMProvider, ProviderUnavailableError
from app.providers.sarvam import SarvamLLM
from tests.assistant_helpers import Chat, ledger_count, register_with_aliases

FIXTURE = Path(__file__).parent / "fixtures" / "llm_eval.json"


class FakeLLM(LLMProvider):
    name = "fake"

    def __init__(self, answer: dict[str, Any] | None = None, error: bool = False) -> None:
        self.answer, self.error = answer or {}, error
        self.calls: list[str] = []

    @property
    def available(self) -> bool:
        return True

    async def complete_json(self, system_prompt: str, user_message: str, json_schema: dict[str, Any]) -> dict[str, Any]:
        self.calls.append(user_message)
        if self.error:
            raise ProviderUnavailableError("down")
        return self.answer


def answer(intent: str, name: str | None, *amounts: tuple[float, str]) -> dict[str, Any]:
    return {"intent": intent, "customer_name": name, "amounts": [{"value": v, "role": r} for v, r in amounts]}


def improved(text: str, fake: FakeLLM) -> Any:
    return llm.improve(understand(text), fake)


def use_llm(app: FastAPI, fake: FakeLLM) -> None:
    app.state.providers = dataclasses.replace(app.state.providers, llm=fake)


# --- Validation --------------------------------------------------------------------------


@pytest.mark.parametrize(
    "data",
    [
        {"intent": "buy", "customer_name": None, "amounts": []},
        {"intent": "sale", "customer_name": 5, "amounts": []},
        {"intent": "sale", "customer_name": None, "amounts": "500"},
        answer("sale", None, (500, "discount")),
        answer("sale", None, (12.345, "total")),  # not whole paise
        answer("sale", None, (-5, "total")),
        {"intent": "sale", "customer_name": None, "amounts": [{"value": True, "role": "total"}]},
        {"intent": "sale", "customer_name": None, "amounts": [{"value": "abc", "role": "total"}]},
    ],
)
def test_schema_violations_are_rejected(data: dict[str, Any]) -> None:
    assert llm.validate(data) is None


def test_a_zero_amount_is_dropped_not_grounded() -> None:
    # "nothing paid" written as 0 is not an amount in the message: skipped, the rest kept.
    proposal = llm.validate(answer("sale", "Gopal", (350, "total"), (0, "cash")))
    assert proposal is not None and proposal.amounts == [(35_000, "total")]


def test_amounts_become_integer_paise_without_float_math() -> None:
    proposal = llm.validate(answer("sale", "Ravi", (0.1, "total"), (1234.5, "paid"), (500, "credit")))
    assert proposal is not None
    assert proposal.amounts == [(10, "total"), (123_450, "paid"), (50_000, "credit")]


# --- Grounding and agreement --------------------------------------------------------------


def test_an_invented_amount_rejects_the_whole_answer() -> None:
    fake = FakeLLM(answer("sale", "Ramesh", (500, "total"), (600, "paid")))  # 600 was never said
    parsed = improved("Ramesh 500 200", fake)
    assert fake.calls  # it was asked
    assert parsed.model_roles == {} and parsed.extractor == "rules"
    assert resolve(ground_sale(parsed, walk_in=False)).ask == "total"  # the rules' question stands


def test_disagreement_with_a_cue_word_rejects_the_whole_answer() -> None:
    # "for 500" is a total cue; the model calls it credit.
    fake = FakeLLM(answer("sale", "Ramesh", (500, "credit"), (200, "paid")))
    parsed = improved("Ramesh bought goods for 500, 200", fake)
    assert parsed.model_roles == {}


def test_number_words_ground_the_models_digits() -> None:
    fake = FakeLLM(answer("sale", "Ramesh", (500, "total"), (200, "paid")))
    parsed = improved("Ramesh paanch sau rupaye, do sau rupaye", fake)
    assert sorted(parsed.model_roles.values()) == ["paid", "total"]


def test_model_fills_roles_for_amounts_without_cues() -> None:
    fake = FakeLLM(answer("sale", "Ramesh", (500, "total"), (200, "paid")))
    parsed = improved("Ramesh 500 200", fake)
    assert parsed.extractor == "rules+llm"
    res = resolve(ground_sale(parsed, walk_in=False))
    assert res.ask == "method"  # 200 was paid now: cash or UPI is still asked
    assert res.fields["total"].source == "model"


@pytest.mark.parametrize("method", ["cash", "upi"])
def test_model_never_decides_cash_or_upi(method: str) -> None:
    fake = FakeLLM(answer("sale", "Ramesh", (500, "total"), (200, method)))
    parsed = improved("Ramesh 500 200", fake)
    assert set(parsed.model_roles.values()) == {"total", "paid"}  # the method became "paid"
    res = resolve(ground_sale(parsed, walk_in=False))
    assert res.ask == "method"


def test_duplicate_uncued_values_get_no_model_role() -> None:
    fake = FakeLLM(answer("sale", "Ramesh", (300, "total"), (300, "paid")))
    parsed = improved("Ramesh 300 300", fake)
    assert parsed.model_roles == {}


def test_cued_amounts_keep_their_cue_roles() -> None:
    fake = FakeLLM(answer("sale", "Ramesh", (500, "total"), (200, "cash"), (100, "paid")))
    parsed = improved("Ramesh bought for 500, 200 cash, 100", fake)
    starts = {m.paise: m.start for m in money(parsed.mentions)}
    assert parsed.model_roles == {starts[10_000]: "paid"}  # only the uncued 100


def test_model_generated_udhaar_is_never_applied() -> None:
    # The model calls the uncued 100 udhaar: dropped. Only the shopkeeper's words make udhaar.
    fake = FakeLLM(answer("sale", "Ramesh", (500, "total"), (200, "cash"), (100, "credit")))
    parsed = improved("Ramesh bought for 500, 200 cash, 100", fake)
    assert "credit" not in parsed.model_roles.values()
    assert parsed.model_roles == {}
    res = resolve(ground_sale(parsed, walk_in=False))
    assert res.ask == "total" and "credit" not in res.fields  # the rules' question stands


def test_explicit_udhaar_cue_still_works_with_the_model_on() -> None:
    # "udhaar" is the shopkeeper's own word: a deterministic cue, kept even if the model disagrees.
    fake = FakeLLM(answer("sale", "Ravi", (1000, "total"), (300, "cash"), (700, "paid")))
    parsed = improved("Ravi took goods worth 1000, paid 300 cash, 700 udhaar", fake)
    res = resolve(ground_sale(parsed, walk_in=False))
    assert res.complete and res.fields["credit"].paise == 70_000 and res.fields["credit"].source == "explicit"


def test_unpaid_rest_of_a_model_assisted_sale_is_asked_not_udhaar() -> None:
    fake = FakeLLM(answer("sale", "Ramesh", (500, "total"), (200, "paid")))
    amounts = ground_sale(improved("Ramesh 500 200", fake), walk_in=False)
    res = resolve(amounts)
    assert res.ask == "method"  # first: was the 200 cash or UPI?
    apply_method(amounts, "cash", res.detail, "cash")
    res = resolve(amounts)
    assert res.ask == "remainder" and res.detail["amount_paise"] == 30_000  # then: the rest?
    assert "credit" not in res.fields


@pytest.mark.parametrize(
    ("reply", "choice"),
    [("udhaar", "credit"), ("baaki", "credit"), ("అప్పు", "credit"), ("उधार", "credit"), ("cash", "cash"),
     ("UPI", "upi"), ("yes", None), ("no idea", None), ("cash and udhaar", None)],
)
def test_remainder_answers(reply: str, choice: str | None) -> None:
    assert answer_remainder(understand(reply)) == choice


def test_rules_only_sale_keeps_its_approved_derived_udhaar() -> None:
    # No model involved: the 2A rule (udhaar = total − cash − UPI, shown and confirmed) is unchanged.
    res = resolve(ground_sale(understand("Ramesh bought goods for 500, paid 200 cash"), walk_in=False))
    assert res.complete and res.fields["credit"].source == "derived" and res.fields["credit"].paise == 30_000


# --- Names and intents --------------------------------------------------------------------


def test_name_is_used_only_if_it_is_in_the_message() -> None:
    message = "500 ka saman diya, 200 nakad, naam Mahesh"  # the rules don't read this name
    assert understand(message).first_name is None
    parsed = improved(message, FakeLLM(answer("sale", "Mahesh", (500, "total"), (200, "cash"))))
    assert parsed.first_name == "Mahesh"
    invented = improved(message, FakeLLM(answer("sale", "Suresh", (500, "total"), (200, "cash"))))
    assert invented.first_name is None


def test_rules_name_is_never_replaced() -> None:
    parsed = improved("Ramesh 500 200", FakeLLM(answer("sale", "Suresh", (500, "total"), (200, "paid"))))
    assert parsed.first_name == "Ramesh"


def test_intent_is_replaced_only_when_the_rules_had_no_cue() -> None:
    # The live model called a clear Hindi sale ("सामान लिया") a repayment: the rules keep it.
    sale = improved("रवि ने 1000 का सामान लिया, 400", FakeLLM(answer("repayment", "रवि", (1000, "total"), (400, "paid"))))
    assert sale.intent == "sale"
    # "Ravi 500" has no sale or payment word: the model may say what it is.
    weak = improved("Ravi 500 purana khata", FakeLLM(answer("repayment", "Ravi", (500, "paid"))))
    assert weak.intent == "repayment"


def test_a_payment_word_with_two_amounts_may_become_a_sale() -> None:
    # "gave" + a name reads as a payment to the rules, but a payment has one amount.
    text = "Mahesh 600 rice and dal, gave 100"
    assert understand(text).intent == "repayment"
    parsed = improved(text, FakeLLM(answer("sale", "Mahesh", (600, "total"), (100, "paid"))))
    assert parsed.intent == "sale"
    # With a real payment word ("chukaye"), the rules keep "repayment".
    kept = improved("Mahesh ne 600 me se 100 chukaye", FakeLLM(answer("sale", "Mahesh", (600, "total"), (100, "paid"))))
    assert kept.intent == "repayment"


def test_dues_is_a_payment_word() -> None:
    assert understand("Anil 300 by gpay for his old dues").intent == "repayment"


# --- When the model is asked ----------------------------------------------------------------


@pytest.mark.parametrize(
    "text",
    [
        "yes", "500", "cash", "Kumar", "9876543210",  # answers to questions
        "How much does Ravi owe me?", "Add a new customer named Suresh Reddy",  # 2C requests
        "Ramesh bought goods for 500, paid 200 cash",  # the rules read every amount and the name
        "hello there",
    ],
)
def test_model_is_not_asked_when_the_rules_suffice(text: str) -> None:
    fake = FakeLLM(answer("sale", None))
    improved(text, fake)
    assert fake.calls == []


def test_provider_errors_leave_the_rules_result() -> None:
    parsed = improved("Ramesh 500 200", FakeLLM(error=True))
    assert parsed.extractor == "rules" and parsed.model_roles == {}


# --- End to end through the chat ------------------------------------------------------------


@pytest.fixture
def ramesh(client: TestClient) -> dict[str, Any]:
    return register_with_aliases(client, "Ramesh", "Kumar")


def test_llm_path_fills_the_gap_and_still_needs_confirmation(client: TestClient, app: FastAPI, ramesh: dict) -> None:
    fake = FakeLLM(answer("sale", "Ramesh", (500, "total"), (200, "paid")))
    use_llm(app, fake)
    chat = Chat(client)
    chat.send("Ramesh 500 200")
    assert fake.calls == ["Ramesh 500 200"]
    assert chat.reply == en.ask_method(lambda p: f"₹{p // 100}", 20_000)  # never assumed
    chat.send("cash")
    # The model helped read this sale, so the unpaid ₹300 is never assumed to be udhaar.
    assert chat.action is None
    assert chat.reply == en.ask_remainder(lambda p: f"₹{p // 100}", 30_000)
    chat.send("udhaar")
    action = chat.action
    assert action["evidence"]["total"]["source"] == "model"
    assert action["evidence"]["credit"] == {"paise": 30_000, "source": "answer", "text": "udhaar"}
    assert 'understood from "500"' in chat.reply
    assert ledger_count(client) == 0  # nothing saved by the LLM path
    assert client.get(f"/api/customers/{ramesh['id']}").json()["balance_paise"] == 0  # no balance change yet
    chat.send("yes")
    assert ledger_count(client) == 1
    assert client.get(f"/api/customers/{ramesh['id']}").json()["balance_paise"] == 30_000


def remainder_question(client: TestClient, app: FastAPI) -> Chat:
    """A model-assisted sale of ₹500 with ₹200 cash, now asking about the unpaid ₹300."""
    use_llm(app, FakeLLM(answer("sale", "Ramesh", (500, "total"), (200, "paid"))))
    chat = Chat(client)
    chat.send("Ramesh 500 200")
    chat.send("cash")
    assert chat.reply == en.ask_remainder(lambda p: f"₹{p // 100}", 30_000)
    return chat


@pytest.mark.parametrize("reply", ["cash 100", "100 udhaar", "UPI 200", "udhaar 500"])
def test_a_remainder_reply_with_a_different_amount_is_asked_again(
    client: TestClient, app: FastAPI, ramesh: dict, reply: str
) -> None:
    chat = remainder_question(client, app)
    chat.send(reply)
    # Not applied: the shopkeeper's amount is not the unpaid ₹300, so the question is repeated
    # with the sale's amounts unchanged, and no preview is offered.
    assert chat.action is None
    assert chat.reply == "\n".join([en.DIDNT_UNDERSTAND, en.ask_remainder(lambda p: f"₹{p // 100}", 30_000)])
    chat.send("udhaar")  # a clear answer still works afterwards
    evidence = chat.action["evidence"]
    assert {k: v["paise"] for k, v in evidence.items()} == {"total": 50_000, "cash": 20_000, "upi": 0, "credit": 30_000}
    assert ledger_count(client) == 0


@pytest.mark.parametrize(
    ("reply", "cash", "upi", "credit"),
    [
        ("cash 300", 50_000, 0, 0),
        ("300 udhaar", 20_000, 0, 30_000),
        ("₹300 UPI", 20_000, 30_000, 0),
        ("cash", 50_000, 0, 0),  # no amount: the word alone settles the ₹300, as before
        ("udhaar", 20_000, 0, 30_000),
    ],
)
def test_a_remainder_reply_with_the_exact_amount_or_none_is_applied(
    client: TestClient, app: FastAPI, ramesh: dict, reply: str, cash: int, upi: int, credit: int
) -> None:
    chat = remainder_question(client, app)
    chat.send(reply)
    evidence = chat.action["evidence"]
    assert {k: v["paise"] for k, v in evidence.items()} == {"total": 50_000, "cash": cash, "upi": upi, "credit": credit}
    assert ledger_count(client) == 0  # still only a preview
    assert client.get(f"/api/customers/{ramesh['id']}").json()["balance_paise"] == 0
    chat.send("yes")
    assert ledger_count(client) == 1
    assert client.get(f"/api/customers/{ramesh['id']}").json()["balance_paise"] == credit


def test_rules_path_without_the_llm(client: TestClient, ramesh: dict) -> None:
    chat = Chat(client)  # the test app uses the mock LLM: no key
    chat.send("Ramesh 500 200")
    assert chat.reply == en.ASK_TOTAL_UNCLEAR


def test_a_failing_llm_behaves_like_no_llm(client: TestClient, app: FastAPI, ramesh: dict) -> None:
    use_llm(app, FakeLLM(error=True))
    chat = Chat(client)
    chat.send("Ramesh 500 200")
    assert chat.reply == en.ASK_TOTAL_UNCLEAR


def test_invented_amount_never_reaches_a_preview(client: TestClient, app: FastAPI, ramesh: dict) -> None:
    use_llm(app, FakeLLM(answer("sale", "Ramesh", (5000, "total"), (200, "paid"))))
    chat = Chat(client)
    chat.send("Ramesh 500 200")
    assert chat.reply == en.ASK_TOTAL_UNCLEAR
    assert chat.action is None


# --- The evaluation set ----------------------------------------------------------------------


def test_eval_fixture_is_well_formed() -> None:
    items = json.loads(FIXTURE.read_text(encoding="utf-8"))
    assert len(items) == 60
    assert {i["lang"] for i in items} == {"en", "hi", "te"}
    for item in items:
        parsed = understand(item["text"])
        found = sorted(m.paise for m in money(parsed.mentions))
        expected = sorted(int(v) * 100 for v in item["roles"])
        assert set(found) == set(expected), item["text"]  # every expected amount is groundable
        assert item["intent"] in ("sale", "repayment")
        for roles in item["roles"].values():
            assert set(roles.split("|")) <= {"total", "cash", "upi", "credit", "paid"}


def test_repayment_grounding_accepts_model_roles() -> None:
    fake = FakeLLM(answer("repayment", "Ravi", (500, "paid")))
    parsed = improved("Ravi 500 purana khata", fake)
    grounded = ground_repayment(parsed)
    assert grounded.fields["repayment"].paise == 50_000
    assert grounded.method is None  # still asked


# --- Review fixes: an LLM failure never fails or slows the turn ------------------------------


class ExplodingLLM(FakeLLM):
    """A provider that breaks its contract: raises something other than ProviderUnavailableError."""

    async def complete_json(self, system_prompt: str, user_message: str, json_schema: dict[str, Any]) -> dict[str, Any]:
        self.calls.append(user_message)
        raise KeyError("unexpected")


def failing_transport(error: BaseException) -> Any:
    def transport(*_args: Any) -> tuple[int, bytes]:
        raise error
    return transport


@pytest.mark.parametrize(
    "make_provider",
    [
        lambda s: SarvamLLM(s, transport=failing_transport(http.client.IncompleteRead(b"x"))),
        lambda s: SarvamLLM(s, transport=failing_transport(http.client.BadStatusLine("x"))),
        lambda s: SarvamLLM(s, transport=failing_transport(ValueError("x"))),
        lambda s: SarvamLLM(s, transport=lambda *_: (200, b'{"choices": [{"message": {"content": "{\\"int')),
        lambda s: ExplodingLLM(),
    ],
    ids=["IncompleteRead", "BadStatusLine", "ValueError", "truncated", "provider-raises-KeyError"],
)
def test_llm_failure_keeps_the_message_and_falls_back(
    client: TestClient, app: FastAPI, ramesh: dict, settings: Any, make_provider: Any
) -> None:
    use_llm(app, make_provider(settings.model_copy(update={"sarvam_api_key": "sk_test_fake"})))
    chat = Chat(client)
    chat.send("Ramesh 500 200")  # HTTP 200, not 500
    assert any(t["role"] == "user" and t["text"] == "Ramesh 500 200" for t in chat.last["turns"])  # kept
    assert chat.reply == en.ASK_TOTAL_UNCLEAR  # the rules' clarification
    assert chat.step == "collecting"
    assert ledger_count(client) == 0


def test_a_stuck_llm_is_abandoned_at_the_deadline(
    client: TestClient, app: FastAPI, ramesh: dict, settings: Any
) -> None:
    release = threading.Event()

    def stuck(*_args: Any) -> tuple[int, bytes]:
        release.wait(10)
        return 200, b"{}"

    use_llm(app, SarvamLLM(settings.model_copy(update={"sarvam_api_key": "sk_test_fake", "sarvam_timeout_seconds": 0.3}), transport=stuck))
    try:
        chat = Chat(client)
        started = time.monotonic()
        chat.send("Ramesh 500 200")
        elapsed = time.monotonic() - started
        assert elapsed < 0.3 + 1.0  # deadline + tolerance for the request itself
        assert chat.reply == en.ASK_TOTAL_UNCLEAR
        assert any(t["role"] == "user" and t["text"] == "Ramesh 500 200" for t in chat.last["turns"])
        assert ledger_count(client) == 0
    finally:
        release.set()
