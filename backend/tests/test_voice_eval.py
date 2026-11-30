"""Milestone 2E-5: the live voice evaluation script, without any network call.

Checks the privacy gate, the synthetic fixture and the comparison rules. The live run itself
is manual (scripts/evaluate_voice.py) and needs the user's confirmation of Sarvam retention.
"""

import json
import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import evaluate_voice as ev  # noqa: E402

from app.modules.voice.speech_text import prepare  # noqa: E402


def test_the_script_refuses_to_run_without_the_retention_confirmation(monkeypatch: pytest.MonkeyPatch, capsys: Any) -> None:
    called: list[str] = []
    monkeypatch.setattr(ev, "run_tts", lambda *a: called.append("tts") or [])
    monkeypatch.setattr(ev, "run_roundtrip", lambda *a: called.append("roundtrip") or [])
    for mode in ("tts", "roundtrip"):
        assert ev.main([mode]) == 2
    assert called == []
    assert "Nothing was sent" in capsys.readouterr().out


def test_the_script_refuses_without_a_key(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    from tests.conftest import make_settings

    monkeypatch.setattr(ev, "Settings", lambda: make_settings(tmp_path, sarvam_api_key=None))
    monkeypatch.setattr(ev, "run_tts", lambda *a: pytest.fail("no call without a key"))
    assert ev.main(["tts", "--confirm-retention"]) == 2


def test_the_fixture_is_synthetic_and_well_formed() -> None:
    data = json.loads(ev.FIXTURE.read_text(encoding="utf-8"))
    utterances, spoken = data["utterances"], data["replies"]
    assert len({u["id"] for u in utterances}) == len(utterances) == 33
    for lang in ("en", "hi", "te"):
        assert sum(u["lang"] == lang and u["id"].startswith(lang) for u in utterances) == 8
    assert {u["lang"] for u in utterances} <= {"en", "hi", "te"}
    assert sum(u["id"].startswith("mx-") for u in utterances) == 6
    # No real-looking personal data: no 10-digit mobile numbers.
    assert not any(any(len(w) >= 10 and w.isdigit() for w in u["text"].split()) for u in utterances)
    for reply in spoken + ev.template_replies():
        if reply.get("excluded"):
            continue
        result = prepare(reply["text"], reply["lang"])
        assert result is not None and "₹" not in result.text and "C-0001" not in result.text


def test_previews_are_listed_as_excluded() -> None:
    previews = [r for r in ev.template_replies() if r.get("excluded")]
    assert {r["lang"] for r in previews} == {"en", "hi", "te"}


@pytest.mark.parametrize(
    ("expected", "actual", "result", "problem"),
    [
        ("Ramesh bought goods for 500, paid cash", "Ramesh bought goods for 500, paid cash.", "pass", None),
        ("Ramesh bought goods for 500, paid cash", "Ramesh bought goods for 5000, paid cash", "fail", "AMOUNT CHANGED"),
        ("Lakshmi paid 450 by UPI", "Lakshmi paid 415 by UPI", "fail", "AMOUNT CHANGED"),
        ("How much does Ramesh owe me?", "Ramesh bought goods for 500", "fail", "request kind changed"),
        ("Ramesh bought goods for 500, paid cash", "Rakesh bought goods for 500, paid cash", "partial", "name differs"),
        ("रमेश ने 500 रुपये का सामान लिया, नकद दिए", "रमेश ने पाँच सौ रुपये का सामान लिया, नकद दिए", "pass", None),
    ],
)
def test_comparison_flags_changed_amounts_as_failures(expected: str, actual: str, result: str, problem: str | None) -> None:
    outcome = ev.compare(expected, actual)
    assert outcome["result"] == result
    if problem:
        assert problem in outcome["problems"]


def test_mp3_duration_estimate() -> None:
    # One MPEG1 Layer III frame header at 128 kbit/s, then 16,000 bytes: about 1 second.
    audio = b"ID3\x04\x00\x00\x00\x00\x00\x00" + b"\xff\xfb\x90\x00" + bytes(15_996)
    assert ev.mp3_seconds(audio) == 1.0
    assert ev.mp3_seconds(b"not audio") is None
