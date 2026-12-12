"""Admission control for POST /api/auth/login (Round 3 Module 4, final pass).

Why: a login runs a scrypt check that needs 128 MiB and about 0.37 s (N=2**17, r=8). Run in the
shared AnyIO worker pool (40 threads), a burst of logins could run 40 hashes at once (about 5 GB)
and hold threads every synchronous business route needs.

What it guarantees, per backend process:
- at most `max_active` logins run at once (each in a worker thread, outside the shared pool's
  40 tokens; a waiting login holds no thread at all, only an asyncio future);
- at most `max_waiting` more wait, first come first served;
- so at most `max_active + max_waiting` are admitted. Any further login is refused at once with
  503 LOGIN_BUSY and Retry-After: 2, before anything else happens: no password check, no lockout
  change, no audit event. Simultaneous correct logins are never refused while there is room.
- Every admitted login gives its place back on every path: success, a refused login, an error, and
  cancellation or a timeout while waiting or while running. A running check cannot be abandoned
  (its thread finishes first), so the number of running hashes never exceeds `max_active`.

Concurrency: the counters and the waiting list change only under one `threading.Lock`, never held
across an `await`, so admission is a single atomic check-and-increment. A freed place is handed
to the next waiter through `loop.call_soon_threadsafe`; if that waiter was cancelled meanwhile,
the place is passed on again, so none is lost.

Limits: the state is per process and in memory, like the lockout (modules/auth/throttle.py). There
is no global login rate limit (see docs/architecture.md, "Login admission").
"""

import asyncio
import threading
from collections import deque
from collections.abc import Callable
from typing import TypeVar

import anyio

from app.core.errors import DomainError

T = TypeVar("T")

RETRY_AFTER_SECONDS = 2


class LoginBusy(DomainError):
    status_code = 503
    headers = {"Retry-After": str(RETRY_AFTER_SECONDS)}

    def __init__(self) -> None:
        super().__init__("LOGIN_BUSY", "Too many sign-ins at once. Try again in a moment.")


class LoginGate:
    def __init__(self, max_active: int, max_waiting: int) -> None:
        if max_active < 1 or max_waiting < 0:
            raise ValueError("max_active must be at least 1 and max_waiting at least 0")
        self.max_active = max_active
        self.max_waiting = max_waiting
        self.capacity = max_active + max_waiting
        self._lock = threading.Lock()
        self._admitted = 0  # running + waiting
        self._active = 0  # places held by running logins (or being handed to a waiter)
        self._waiters: deque[tuple[asyncio.AbstractEventLoop, asyncio.Future[None]]] = deque()
        self.peak_admitted = 0
        self.peak_active = 0
        self.refused = 0

    def stats(self) -> dict[str, int]:
        with self._lock:
            return {"admitted": self._admitted, "active": self._active, "waiting": len(self._waiters),
                    "peak_admitted": self.peak_admitted, "peak_active": self.peak_active, "refused": self.refused}

    async def run(self, work: Callable[[], T]) -> T:
        """Runs `work` in a worker thread once admitted and a place is free; LoginBusy if full."""
        loop = asyncio.get_running_loop()
        waiter: tuple[asyncio.AbstractEventLoop, asyncio.Future[None]] | None = None
        with self._lock:  # one atomic check-and-increment: never more than `capacity` admitted
            if self._admitted >= self.capacity:
                self.refused += 1
                raise LoginBusy()
            self._admitted += 1
            self.peak_admitted = max(self.peak_admitted, self._admitted)
            if self._active < self.max_active and not self._waiters:
                self._active += 1
                self.peak_active = max(self.peak_active, self._active)
            else:
                waiter = (loop, loop.create_future())
                self._waiters.append(waiter)
        try:
            if waiter is not None:
                await self._wait(waiter)
            try:
                # A private one-token limiter: the work never borrows the shared pool's tokens.
                # Cancellation waits for the thread to finish (the default), so a hash is never
                # left running after its place is given back.
                return await anyio.to_thread.run_sync(work, limiter=anyio.CapacityLimiter(1))
            finally:
                self._release()
        finally:
            with self._lock:
                self._admitted -= 1

    async def _wait(self, waiter: tuple[asyncio.AbstractEventLoop, asyncio.Future[None]]) -> None:
        future = waiter[1]
        try:
            await future
        except BaseException:
            with self._lock:
                if waiter in self._waiters:  # still queued: just leave the queue
                    self._waiters.remove(waiter)
                    raise
                handed = future.done() and not future.cancelled()
            # Not queued any more: a place was handed to us. If the future already holds it, give
            # it back now; if the hand-off is still in flight, `_resolve` sees the cancelled future
            # and passes the place on.
            if handed:
                self._release()
            raise

    def _release(self) -> None:
        with self._lock:
            if not self._waiters:
                self._active -= 1
                return
            loop, future = self._waiters.popleft()  # the place moves on; `_active` is unchanged
        loop.call_soon_threadsafe(self._resolve, future)

    def _resolve(self, future: asyncio.Future[None]) -> None:
        if future.done():  # the waiter was cancelled before the hand-off arrived
            self._release()
        else:
            future.set_result(None)
