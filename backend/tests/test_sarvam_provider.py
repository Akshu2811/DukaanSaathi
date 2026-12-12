"""The Sarvam LLM provider, against canned HTTP responses (no network, no credits used)."""

import asyncio
import http.client
import json
import logging
import threading
import time
from concurrent.futures import Future
from pathlib import Path
from typing import Any

import pytest
from alembic import command
from fastapi.testclient import TestClient

from app.main import create_app
from app.providers.base import ProviderUnavailableError
from app.providers.registry import build_providers
from app.modules.assistant.nlu.llm import improve
from app.modules.assistant.nlu.requests import understand
from app.providers.sarvam import (
    LLM_POOL,
    CHAT_URL,
    MAX_IN_FLIGHT,
    SarvamLLM,
    _read_until,
)
from tests.api import sign_in
from tests.conftest import alembic_config, make_settings

KEY = "sk_test_never_logged_123"
SCHEMA = {"type": "object"}


class CannedTransport:
    """Records each request and returns a canned (status, body)."""

    def __init__(self, status: int = 200, body: Any = None, error: BaseException | None = None) -> None:
        self.status, self.body, self.error = status, body, error
        self.calls: list[dict[str, Any]] = []

    def __call__(self, url: str, headers: dict[str, str], body: bytes, timeout: float) -> tuple[int, bytes]:
        self.calls.append({"url": url, "headers": headers, "body": json.loads(body), "timeout": timeout})
        if self.error is not None:
            raise self.error
        raw = self.body if isinstance(self.body, bytes) else json.dumps(self.body).encode()
        return self.status, raw


def ok(content: str, finish_reason: str = "stop") -> dict[str, Any]:
    return {
        "id": "x",
        "model": "sarvam-105b",
        "choices": [{"index": 0, "finish_reason": finish_reason, "message": {"role": "assistant", "content": content}}],
        "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
    }


def provider(tmp_path: Path, transport: CannedTransport, **settings: Any) -> SarvamLLM:
    return SarvamLLM(make_settings(tmp_path, sarvam_api_key=KEY, **settings), transport=transport)


def run(llm: SarvamLLM) -> dict[str, Any]:
    return asyncio.run(llm.complete_json("system prompt", "user text", SCHEMA))


def test_request_shape(tmp_path: Path) -> None:
    transport = CannedTransport(body=ok('{"intent": "sale"}'))
    assert run(provider(tmp_path, transport, sarvam_timeout_seconds=7.5)) == {"intent": "sale"}
    [call] = transport.calls
    assert call["url"] == CHAT_URL == "https://api.sarvam.ai/v1/chat/completions"
    assert call["headers"]["api-subscription-key"] == KEY
    assert call["timeout"] == 7.5
    body = call["body"]
    assert body["model"] == "sarvam-105b"
    assert body["messages"] == [
        {"role": "system", "content": "system prompt"},
        {"role": "user", "content": "user text"},
    ]
    assert body["reasoning_effort"] is None  # reasoning off for extraction
    assert body["response_format"] == {
        "type": "json_schema",
        "json_schema": {"name": "extraction", "schema": SCHEMA, "strict": True},
    }


def test_configured_model_is_used(tmp_path: Path) -> None:
    transport = CannedTransport(body=ok("{}"))
    run(provider(tmp_path, transport, sarvam_llm_model="sarvam-105b-conversations"))
    assert transport.calls[0]["body"]["model"] == "sarvam-105b-conversations"


def test_json_in_a_code_fence_is_accepted(tmp_path: Path) -> None:
    transport = CannedTransport(body=ok('```json\n{"intent": "repayment"}\n```'))
    assert run(provider(tmp_path, transport)) == {"intent": "repayment"}


@pytest.mark.parametrize(
    ("status", "body"),
    [
        (402, {"error": {"message": "out of credits", "code": "insufficient_quota_error"}}),
        (429, {"error": {"message": "slow down", "code": "rate_limit_exceeded_error"}}),
        (403, {"error": {"message": "bad key", "code": "invalid_api_key_error"}}),
        (500, {"error": {"message": "oops", "code": "internal_server_error"}}),
        (503, b"<html>gateway</html>"),
    ],
)
def test_http_errors_become_unavailable(
    tmp_path: Path, caplog: pytest.LogCaptureFixture, status: int, body: Any
) -> None:
    caplog.set_level(logging.DEBUG)
    with pytest.raises(ProviderUnavailableError) as exc:
        run(provider(tmp_path, CannedTransport(status=status, body=body)))
    assert str(status) in str(exc.value)
    assert KEY not in str(exc.value) and KEY not in caplog.text  # the key is never logged


@pytest.mark.parametrize(
    "body",
    [ok("not json at all"), ok('["a list"]'), ok('{"intent": "sale"}', finish_reason="length"), {"no": "choices"}],
)
def test_unusable_answers_become_unavailable(tmp_path: Path, body: Any) -> None:
    with pytest.raises(ProviderUnavailableError):
        run(provider(tmp_path, CannedTransport(body=body)))


@pytest.mark.parametrize("error", [TimeoutError("timed out"), OSError("connection refused")])
def test_network_failures_become_unavailable(tmp_path: Path, caplog: pytest.LogCaptureFixture, error: Exception) -> None:
    caplog.set_level(logging.DEBUG)
    with pytest.raises(ProviderUnavailableError):
        run(provider(tmp_path, CannedTransport(error=error)))
    assert KEY not in caplog.text


def test_no_key_means_no_call(tmp_path: Path) -> None:
    transport = CannedTransport(body=ok("{}"))
    llm = SarvamLLM(make_settings(tmp_path, sarvam_api_key=None), transport=transport)
    assert llm.available is False
    with pytest.raises(ProviderUnavailableError):
        run(llm)
    assert transport.calls == []


def test_registry_uses_sarvam_only_with_a_key(tmp_path: Path) -> None:
    with_key = build_providers(make_settings(tmp_path, llm_provider="sarvam", sarvam_api_key=KEY))
    assert with_key.llm.name == "sarvam" and with_key.llm.available
    llm_status = with_key.statuses[2]
    assert (llm_status.active, llm_status.available, llm_status.reason) == ("sarvam", True, None)

    without_key = build_providers(make_settings(tmp_path, llm_provider="sarvam", sarvam_api_key=None))
    assert without_key.llm.name == "mock" and not without_key.llm.available
    assert "no API key" in (without_key.statuses[2].reason or "")

    placeholder = build_providers(
        make_settings(tmp_path, llm_provider="sarvam", sarvam_api_key="paste_your_sarvam_api_key_here")
    )
    assert placeholder.llm.name == "mock"


def test_capabilities_report_the_llm_without_the_key(tmp_path: Path) -> None:
    settings = make_settings(tmp_path, llm_provider="sarvam", sarvam_api_key=KEY)
    command.upgrade(alembic_config(settings.database_url), "head")
    with TestClient(create_app(settings)) as client:
        sign_in(client)
        body = client.get("/api/capabilities").text
    assert KEY not in body
    llm = next(p for p in json.loads(body)["providers"] if p["kind"] == "llm")
    assert (llm["active"], llm["available"]) == ("sarvam", True)


# --- Review fixes: every failure falls back; the deadline is real ---------------------------


@pytest.mark.parametrize(
    "error",
    [
        http.client.IncompleteRead(b"partial"),
        http.client.BadStatusLine("garbled"),
        ValueError("unexpected"),
        RuntimeError("anything else"),
    ],
)
def test_unexpected_transport_errors_become_unavailable(
    tmp_path: Path, caplog: pytest.LogCaptureFixture, error: Exception
) -> None:
    caplog.set_level(logging.DEBUG)
    with pytest.raises(ProviderUnavailableError):
        run(provider(tmp_path, CannedTransport(error=error)))
    assert KEY not in caplog.text


@pytest.mark.parametrize(
    "raw",
    [
        b'{"choices": [{"finish_reason": "stop", "message": {"content": "{\\"intent',  # truncated
        b"\xff\xfe not utf-8",
        b"",
        json.dumps({"choices": [{"finish_reason": "stop", "message": {"content": {"intent": "sale"}}}]}).encode(),
        json.dumps({"choices": [{"finish_reason": "stop", "message": None}]}).encode(),
    ],
)
def test_malformed_responses_become_unavailable(tmp_path: Path, raw: bytes) -> None:
    with pytest.raises(ProviderUnavailableError):
        run(provider(tmp_path, CannedTransport(body=raw)))


class StuckTransport:
    """Blocks until released (or 10 s), like a network call that never answers."""

    def __init__(self) -> None:
        self.release = threading.Event()
        self.started = 0
        self.lock = threading.Lock()

    def __call__(self, *_args: Any) -> tuple[int, bytes]:
        with self.lock:
            self.started += 1
        self.release.wait(10)
        return 200, json.dumps(ok("{}")).encode()


def sarvam_threads() -> int:
    return sum(t.name.startswith("sarvam-llm") and t.is_alive() for t in threading.enumerate())


def test_deadline_is_respected_and_the_rules_are_used(tmp_path: Path) -> None:
    stuck = StuckTransport()
    llm_provider = provider(tmp_path, stuck, sarvam_timeout_seconds=0.3)
    try:
        started = time.monotonic()
        with pytest.raises(ProviderUnavailableError):
            run(llm_provider)
        elapsed = time.monotonic() - started
        assert elapsed < 0.3 + 0.4  # the deadline plus a small scheduling tolerance

        started = time.monotonic()
        parsed = improve(understand("Ramesh 500 200"), llm_provider)
        assert time.monotonic() - started < 0.3 + 0.4
        assert parsed.extractor == "rules"
    finally:
        stuck.release.set()


def test_repeated_timeouts_cannot_pile_up_threads(tmp_path: Path) -> None:
    stuck = StuckTransport()
    llm_provider = provider(tmp_path, stuck, sarvam_timeout_seconds=0.2)
    try:
        for _ in range(MAX_IN_FLIGHT + 6):
            with pytest.raises(ProviderUnavailableError):
                run(llm_provider)
        # Only MAX_IN_FLIGHT calls ever reached the network; the rest were refused at once.
        assert stuck.started == MAX_IN_FLIGHT
        assert sarvam_threads() <= MAX_IN_FLIGHT
        started = time.monotonic()
        with pytest.raises(ProviderUnavailableError, match="busy"):
            run(llm_provider)
        assert time.monotonic() - started < 0.1  # no waiting while all slots are taken
    finally:
        stuck.release.set()
    # Once the stuck calls end, their slots are free again.
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        transport = CannedTransport(body=ok('{"ok": 1}'))
        try:
            assert run(provider(tmp_path, transport)) == {"ok": 1}
            break
        except ProviderUnavailableError:
            time.sleep(0.05)
    else:
        pytest.fail("slots were not released")


def free_slots() -> int:
    return LLM_POOL.free_slots


def wait_for_free_slots(expected: int) -> None:
    deadline = time.monotonic() + 5
    while free_slots() != expected and time.monotonic() < deadline:
        time.sleep(0.01)
    assert free_slots() == expected


def test_a_call_cancelled_while_queued_returns_its_slot(tmp_path: Path) -> None:
    wait_for_free_slots(MAX_IN_FLIGHT)
    # Occupy every pool worker without taking slots (the short window in which a worker has
    # finished a call but is not idle yet), so the next call's task waits in the queue.
    busy = threading.Event()
    running = threading.Barrier(MAX_IN_FLIGHT + 1)

    def occupy() -> None:
        running.wait(5)
        busy.wait(10)

    blockers = [LLM_POOL.executor.submit(occupy) for _ in range(MAX_IN_FLIGHT)]
    try:
        running.wait(5)  # all workers are busy now
        queued = CannedTransport(body=ok('{"ok": 1}'))
        with pytest.raises(ProviderUnavailableError, match="in time"):
            run(provider(tmp_path, queued, sarvam_timeout_seconds=0.2))
        # The deadline cancelled the queued task before it started: it never ran, and its
        # slot came back at once (it would have leaked with a release inside the worker).
        assert queued.calls == []
        assert free_slots() == MAX_IN_FLIGHT
    finally:
        busy.set()
        for blocker in blockers:
            blocker.result(5)

    # The freed slot is usable, and every slot was returned exactly once (never above the cap).
    transport = CannedTransport(body=ok('{"ok": 1}'))
    assert run(provider(tmp_path, transport)) == {"ok": 1}
    assert len(transport.calls) == 1
    wait_for_free_slots(MAX_IN_FLIGHT)
    with pytest.raises(ValueError):  # a bounded semaphore refuses a release past the cap
        LLM_POOL.slots.release()
    assert free_slots() == MAX_IN_FLIGHT


@pytest.mark.parametrize("error", [None, OSError("down"), RuntimeError("boom")])
def test_finished_calls_return_their_slot_exactly_once(tmp_path: Path, error: Exception | None) -> None:
    wait_for_free_slots(MAX_IN_FLIGHT)
    transport = CannedTransport(body=ok('{"ok": 1}'), error=error)
    for _ in range(MAX_IN_FLIGHT + 2):  # more calls than slots: each one gave its slot back
        try:
            run(provider(tmp_path, transport))
        except ProviderUnavailableError:
            assert error is not None
        wait_for_free_slots(MAX_IN_FLIGHT)
    assert len(transport.calls) == MAX_IN_FLIGHT + 2


def test_a_future_already_done_returns_its_slot_once() -> None:
    # If the call finishes before the callback is attached, the callback runs at once.
    wait_for_free_slots(MAX_IN_FLIGHT)
    assert LLM_POOL.slots.acquire(blocking=False)
    future: Future[tuple[int, bytes]] = Future()
    future.set_result((200, b"{}"))
    future.add_done_callback(LLM_POOL.release_slot)
    assert free_slots() == MAX_IN_FLIGHT


class DripResponse:
    """A response that sends one byte every 0.1 s, forever."""

    def read(self, _size: int) -> bytes:
        time.sleep(0.1)
        return b"x"


def test_the_transport_itself_stops_at_the_deadline() -> None:
    started = time.monotonic()
    with pytest.raises(TimeoutError):
        _read_until(DripResponse(), time.monotonic() + 0.3)
    assert time.monotonic() - started < 0.3 + 0.2  # the body read stops near the deadline


def test_an_oversized_response_is_refused() -> None:
    class Big:
        def read(self, size: int) -> bytes:
            return b"x" * size

    with pytest.raises(ValueError):
        _read_until(Big(), time.monotonic() + 5)
