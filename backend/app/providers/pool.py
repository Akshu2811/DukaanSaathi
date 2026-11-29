"""A bounded thread pool for blocking provider calls (extracted from the 2D Sarvam LLM in 2E-1).

Each provider kind (LLM, speech-to-text, later text-to-speech) owns its own ProviderPool, so
one kind's stuck calls never use up another kind's capacity.

Guarantees, per pool:
- At most `max_in_flight` calls are busy at once. A call made while every slot is taken is
  refused at once (PoolBusyError): work never queues up behind stuck calls.
- The caller waits at most `timeout`, then gets TimeoutError. The blocking call keeps
  running on its worker thread until it returns by itself: the caller's wait is bounded,
  the worker's lifetime is not (see docs/providers.md).
- A slot is returned exactly once, when the call's future is done: after the call returns
  or raises, or when the future is cancelled while still queued (then the call never runs).
  The semaphore is bounded, so an extra release raises instead of raising the cap.
- Workers are non-daemon threads, joined at interpreter exit: shutdown waits for busy calls.

Only Exception subclasses travel through; cancellation of the awaiting task propagates.
"""

import asyncio
import threading
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from typing import Any


class PoolBusyError(Exception):
    """Every slot is taken: the caller should fall back at once."""


class PoolClosedError(Exception):
    """The pool is shut down (process exit)."""


class ProviderPool:
    def __init__(self, name: str, max_in_flight: int) -> None:
        self.name = name
        self.max_in_flight = max_in_flight
        self.executor = ThreadPoolExecutor(max_workers=max_in_flight, thread_name_prefix=name)
        self.slots = threading.BoundedSemaphore(max_in_flight)

    @property
    def free_slots(self) -> int:
        return self.slots._value  # type: ignore[attr-defined]  # CPython's semaphore counter

    def release_slot(self, _future: Future[Any]) -> None:
        self.slots.release()  # BoundedSemaphore: an extra release raises, never raises the cap

    async def run[T](self, fn: Callable[..., T], *args: Any, timeout: float) -> T:
        """Run fn(*args) on a worker thread, waiting at most `timeout` seconds."""
        if not self.slots.acquire(blocking=False):
            raise PoolBusyError(self.name)
        try:
            future = self.executor.submit(fn, *args)
        except RuntimeError:  # shut down
            self.slots.release()
            raise PoolClosedError(self.name) from None
        # The slot is returned when the future is done, cancellation included. A future runs
        # each done callback once; if it is already done, the callback runs here at once.
        future.add_done_callback(self.release_slot)
        return await asyncio.wait_for(asyncio.wrap_future(future), timeout=timeout)
