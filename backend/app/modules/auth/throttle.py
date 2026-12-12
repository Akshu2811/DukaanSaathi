"""Failed-login lockout, in memory and per backend process (like the voice rate limits).

Policy: five FAILED attempts for one username within 15 minutes (``limit`` and ``window``) lock
that username; further attempts are refused (429) until the oldest failure leaves the window. A
successful login is never counted as a failure, and it clears the username's failures. Keyed by
the normalized username, whether or not it exists, so the lockout does not reveal which usernames
exist.

Concurrency (per username): a password check takes about 0.37 s, so the outcome of an attempt is
known only after it. To keep "at most ``limit`` failures" exact while never counting successes:

- ``begin`` admits an attempt only while ``failures + attempts in progress < limit``. Every attempt
  in progress might fail, so admitting more could let the failures exceed the limit.
- An attempt that cannot be admitted yet WAITS (it is not refused) until one in progress finishes.
  When it wakes, it is refused only if the username has really reached ``limit`` failures.
- ``finish`` records the outcome: a failure adds one failure; a success clears them. Either way the
  slot is freed and waiting attempts re-check.

So 20 simultaneous wrong passwords give exactly 5 failures and 15 refusals, and 8 simultaneous
correct logins all succeed (at most 5 checks run at once; the rest wait a moment). No attempt is
ever refused because of attempts in progress, only because of recorded failures. Nothing waits
while holding a database transaction: ``begin`` runs before the login touches the database.

Memory: each username keeps at most ``limit`` failure times; usernames whose failures have all left
the window are swept at most once per ``sweep_every``; at most ``max_keys`` usernames with failures
are tracked (the least recently failed is dropped first). Attempts in progress are bounded by the
requests in flight.

Limitations (documented): this is one process's memory. Several backend processes (uvicorn
``--workers``) each count separately, so the effective limit is ``limit`` x processes, and a restart
clears every count. A shared store (or a rate limit at a reverse proxy) is needed for that; this
prototype runs one process. A waiting attempt occupies a server worker thread while it waits.
"""

import threading
from collections import OrderedDict, deque
from datetime import datetime, timedelta


class LoginThrottle:
    def __init__(
        self,
        limit: int,
        window: timedelta,
        *,
        max_keys: int = 10_000,
        sweep_every: timedelta = timedelta(minutes=1),
    ) -> None:
        self.limit = limit
        self.window = window
        self.max_keys = max_keys
        self.sweep_every = sweep_every
        self._failures: OrderedDict[str, deque[datetime]] = OrderedDict()
        self._in_progress: dict[str, int] = {}
        self._reported: dict[str, datetime] = {}  # lockouts already audited, by their oldest failure
        self._last_sweep: datetime | None = None
        self._changed = threading.Condition()

    # --- helpers (call with the condition held) --------------------------------------------------

    def _trim(self, key: str, now: datetime) -> int:
        times = self._failures.get(key)
        if times is None:
            return 0
        while times and now - times[0] >= self.window:
            times.popleft()
        if not times:
            del self._failures[key]
            self._reported.pop(key, None)
            return 0
        return len(times)

    def _sweep(self, now: datetime) -> None:
        if self._last_sweep is not None and now - self._last_sweep < self.sweep_every:
            return
        self._last_sweep = now
        for key in list(self._failures):
            self._trim(key, now)

    # --- the protocol -----------------------------------------------------------------------------

    def begin(self, key: str, now: datetime) -> bool:
        """Admit an attempt for ``key`` (waiting if needed). False means locked: refuse it.

        Every True must be followed by exactly one ``finish`` (use try / finally).
        """
        with self._changed:
            self._sweep(now)
            while True:
                failures = self._trim(key, now)
                if failures >= self.limit:
                    return False
                if failures + self._in_progress.get(key, 0) < self.limit:
                    self._in_progress[key] = self._in_progress.get(key, 0) + 1
                    return True
                self._changed.wait()

    def finish(self, key: str, now: datetime, *, succeeded: bool) -> None:
        """Record the outcome of an admitted attempt and free its slot."""
        with self._changed:
            left = self._in_progress.get(key, 1) - 1
            if left > 0:
                self._in_progress[key] = left
            else:
                self._in_progress.pop(key, None)
            if succeeded:
                self._failures.pop(key, None)
                self._reported.pop(key, None)
            else:
                times = self._failures.get(key)
                if times is None:
                    times = self._failures[key] = deque()
                    while len(self._failures) > self.max_keys:
                        old, _ = self._failures.popitem(last=False)
                        self._reported.pop(old, None)
                times.append(now)
                self._failures.move_to_end(key)
            self._changed.notify_all()

    def first_refusal(self, key: str) -> bool:
        """True once per lockout, so a locked username adds one audit event, not one per try."""
        with self._changed:
            times = self._failures.get(key)
            if not times:
                return False
            if self._reported.get(key) == times[0]:
                return False
            self._reported[key] = times[0]
            return True

    def tracked(self) -> int:
        with self._changed:
            return len(self._failures)

    def in_progress(self, key: str) -> int:
        with self._changed:
            return self._in_progress.get(key, 0)
