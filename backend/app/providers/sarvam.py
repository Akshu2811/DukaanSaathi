"""Sarvam AI chat completions as an LLMProvider (milestone 2D: extraction only).

Verified against docs.sarvam.ai and one live call on 2026-11-29:
- POST https://api.sarvam.ai/v1/chat/completions, header `api-subscription-key`;
- model `sarvam-105b` (`sarvam-m` is no longer available);
- `response_format` {"type": "json_schema", "json_schema": {name, schema, strict}} is honoured;
- `reasoning_effort: null` turns reasoning off (no reasoning tokens are billed);
- the answer is `choices[0].message.content`; errors are {"error": {message, code, request_id}}.

Deadline (SARVAM_TIMEOUT_SECONDS, default 10 s). The HTTP call uses the standard library (no
new dependency) on a DEDICATED pool of MAX_IN_FLIGHT threads:
- The caller (the chat) waits at most the deadline, then falls back to the rules. (asyncio.run
  does not wait for a dedicated pool when it closes its loop, unlike asyncio's default
  executor.) This is the only strict time guarantee.
- The worker thread can outlive the caller. Each socket operation times out after the
  deadline and the body is read in chunks with a deadline check, but DNS resolution is not
  bounded by the socket timeout, and a server that sends its status line or headers slowly
  (each byte within the socket timeout) keeps the worker busy longer. In a test, a 0.5 s
  deadline returned to the caller in 0.51 s while the worker ran 8.5 s. No strict bound on
  the worker's lifetime is claimed.
- At most MAX_IN_FLIGHT workers are busy at once (a bounded semaphore, released when each
  call's future is done, including cancellation). While all slots are taken, a new message
  skips the LLM immediately and uses the rules: work never piles up.
- Backend shutdown waits for busy workers to finish (pool threads are joined at exit).

Every failure (no key, deadline, network or HTTP protocol error, HTTP status, credits, rate
limit, truncated or malformed response, non-JSON output) raises ProviderUnavailableError, and
the caller uses the rule-based parser instead. Only Exception subclasses are caught, never
cancellation or shutdown. The API key is sent only in the request header. It is never
logged, and never included in an error.
"""

import asyncio
import json
import logging
import re
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from typing import Any

from app.core.config import Settings
from app.providers.base import LLMProvider, ProviderUnavailableError

logger = logging.getLogger(__name__)

CHAT_URL = "https://api.sarvam.ai/v1/chat/completions"
MAX_OUTPUT_TOKENS = 400
MAX_IN_FLIGHT = 4  # concurrent Sarvam calls; more wait for nothing and use the rules
MAX_RESPONSE_BYTES = 1_000_000  # an extraction answer is a few hundred bytes
_CHUNK = 16_384

_POOL = ThreadPoolExecutor(max_workers=MAX_IN_FLIGHT, thread_name_prefix="sarvam-llm")
_SLOTS = threading.BoundedSemaphore(MAX_IN_FLIGHT)

# (url, headers, body, timeout) -> (status, response body). Replaced in tests: no network.
Transport = Callable[[str, dict[str, str], bytes, float], tuple[int, bytes]]


def _read_until(response: Any, deadline: float) -> bytes:
    """Read the body in chunks, giving up at the deadline or past MAX_RESPONSE_BYTES."""
    chunks: list[bytes] = []
    size = 0
    while True:
        if time.monotonic() > deadline:
            raise TimeoutError("Sarvam response took longer than the deadline")
        chunk = response.read(_CHUNK)  # each read waits at most the socket timeout
        if not chunk:
            return b"".join(chunks)
        size += len(chunk)
        if size > MAX_RESPONSE_BYTES:
            raise ValueError("Sarvam response is too large")
        chunks.append(chunk)


def _release_slot(_future: Future[tuple[int, bytes]]) -> None:
    _SLOTS.release()  # BoundedSemaphore: an extra release would raise, never raise the cap


def urllib_transport(url: str, headers: dict[str, str], body: bytes, timeout: float) -> tuple[int, bytes]:
    deadline = time.monotonic() + timeout
    request = urllib.request.Request(url, data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310 (fixed https URL)
            return response.status, _read_until(response, deadline)
    except urllib.error.HTTPError as exc:
        with exc:
            return exc.code, _read_until(exc, deadline)


_FENCE = re.compile(r"^\s*```(?:json)?\s*|\s*```\s*$")


def _error_code(body: bytes) -> str:
    try:
        error = json.loads(body).get("error") or {}
        return str(error.get("code") or "unknown_error")
    except (ValueError, AttributeError):
        return "unknown_error"


class SarvamLLM(LLMProvider):
    name = "sarvam"

    def __init__(self, settings: Settings, transport: Transport = urllib_transport) -> None:
        self._key = settings.sarvam_api_key
        self._model = settings.sarvam_llm_model
        self._timeout = settings.sarvam_timeout_seconds
        self._transport = transport

    @property
    def available(self) -> bool:
        return bool(self._key)

    @property
    def model(self) -> str:
        return self._model

    async def _call(self, headers: dict[str, str], body: bytes) -> tuple[int, bytes]:
        """Run the blocking transport on the dedicated pool, waiting at most the deadline."""
        if not _SLOTS.acquire(blocking=False):
            logger.warning("Sarvam LLM skipped: %d calls already in flight", MAX_IN_FLIGHT)
            raise ProviderUnavailableError("Sarvam is busy.")

        try:
            future = _POOL.submit(self._transport, CHAT_URL, headers, body, self._timeout)
        except RuntimeError:  # the pool is shut down (process exit)
            _SLOTS.release()
            raise ProviderUnavailableError("Sarvam is not available.") from None
        # The slot is returned exactly once, when the future is done: after the transport
        # returns or raises, or when the future is cancelled while still queued (then the
        # transport never runs, so a release inside it would leak the slot). A future runs
        # each done callback once; if it is already done, the callback runs here at once.
        future.add_done_callback(_release_slot)
        try:
            return await asyncio.wait_for(asyncio.wrap_future(future), timeout=self._timeout)
        except TimeoutError:
            logger.warning("Sarvam LLM call exceeded the %.1fs deadline", self._timeout)
            raise ProviderUnavailableError("Sarvam did not respond in time.") from None
        except Exception as exc:  # network or HTTP protocol errors (IncompleteRead, BadStatusLine...)
            logger.warning("Sarvam LLM call failed: %s", type(exc).__name__)
            raise ProviderUnavailableError("Sarvam could not be reached.") from None

    async def complete_json(
        self, system_prompt: str, user_message: str, json_schema: dict[str, Any]
    ) -> dict[str, Any]:
        if not self._key:
            raise ProviderUnavailableError("Sarvam is not configured (no SARVAM_API_KEY).")
        body = json.dumps(
            {
                "model": self._model,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_message},
                ],
                "temperature": 0.2,
                "max_tokens": MAX_OUTPUT_TOKENS,
                "reasoning_effort": None,  # extraction only: no reasoning, fewer tokens, faster
                "response_format": {
                    "type": "json_schema",
                    "json_schema": {"name": "extraction", "schema": json_schema, "strict": True},
                },
            }
        ).encode()
        headers = {"Content-Type": "application/json", "api-subscription-key": self._key}
        status, raw = await self._call(headers, body)
        if status != 200:
            # 402/insufficient_quota (credits), 429 (rate limit), 4xx/5xx: never retried here.
            code = _error_code(raw)
            logger.warning("Sarvam LLM returned HTTP %s (%s)", status, code)
            raise ProviderUnavailableError(f"Sarvam returned HTTP {status} ({code}).")
        try:
            data = json.loads(raw)
            choice = data["choices"][0]
            if choice.get("finish_reason") not in (None, "stop"):
                raise ValueError(f"finish_reason {choice.get('finish_reason')}")
            content = _FENCE.sub("", choice["message"]["content"] or "")
            result = json.loads(content)
        except Exception as exc:  # truncated, malformed or unexpected shapes of any kind
            logger.warning("Sarvam LLM response was not usable JSON: %s", type(exc).__name__)
            raise ProviderUnavailableError("Sarvam returned an unusable answer.") from None
        if not isinstance(result, dict):
            raise ProviderUnavailableError("Sarvam returned an unusable answer.")
        return result
