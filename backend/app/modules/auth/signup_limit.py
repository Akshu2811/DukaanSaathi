"""How many shops sign-up may create per window (in memory, per backend process).

Sign-up is the one route that writes without a session, so the number of shops it can create is
bounded: a place is reserved before a shop is made and given back if nothing was created. Like the
login lockout, a restart clears the count and several workers each have their own.
"""

from collections import deque
from datetime import datetime, timedelta
from threading import Lock


class SignupLimit:
    def __init__(self, limit: int, window: timedelta) -> None:
        self._limit = limit
        self._window = window
        self._times: deque[datetime] = deque()
        self._lock = Lock()

    def reserve(self, now: datetime) -> bool:
        """Take a place for one new shop. False: the limit for this window is reached."""
        with self._lock:
            while self._times and now - self._times[0] >= self._window:
                self._times.popleft()
            if len(self._times) >= self._limit:
                return False
            self._times.append(now)
            return True

    def release(self, now: datetime) -> None:
        """Give back a place whose sign-up created nothing (a refused or failed request)."""
        with self._lock:
            try:
                self._times.remove(now)
            except ValueError:
                pass
