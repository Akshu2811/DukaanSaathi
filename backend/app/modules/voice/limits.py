"""An in-memory request limit per shop (2E-1).

A DEMO-LEVEL guard on provider credits. Since Round 3 Module 4 the key is the signed-in
session's shop (before that it was the X-Shop-Id header, which any client could choose). The
counts live in one backend process: they reset on restart and are not shared between processes.
"""

import math
import threading
import time
from collections import deque
from collections.abc import Callable


class RateLimiter:
    """At most `limit` requests per key in any `window_seconds` sliding window."""

    def __init__(self, limit: int, window_seconds: float = 60.0, clock: Callable[[], float] = time.monotonic) -> None:
        self.limit = limit
        self.window = window_seconds
        self._clock = clock
        self._lock = threading.Lock()
        self._hits: dict[object, deque[float]] = {}

    def acquire(self, key: object) -> int | None:
        """Record a request. None if it is allowed, else the seconds until one is."""
        now = self._clock()
        with self._lock:
            hits = self._hits.setdefault(key, deque())
            while hits and hits[0] <= now - self.window:
                hits.popleft()
            if len(hits) >= self.limit:
                return max(1, math.ceil(hits[0] + self.window - now))
            hits.append(now)
            return None
