from __future__ import annotations

import math
import time
from collections import Counter


class RateLimiter:
    """Limit how many requests each client makes per fixed time window.

    Counts live in this process's memory, so each replica or worker enforces its own
    limit. All clients share one window: clearing every count together keeps memory
    bounded without tracking expiry per client.
    """

    def __init__(self, limit: int, window_seconds: int) -> None:
        self.limit = limit
        self.window_seconds = window_seconds
        self._counts: Counter[str] = Counter()
        self._window_ends = 0.0

    def hit(self, client: str) -> int:
        """Count a request. Returns 0 if it is allowed, else the seconds left to wait."""
        now = time.monotonic()
        if now >= self._window_ends:
            self._counts.clear()
            self._window_ends = now + self.window_seconds
        self._counts[client] += 1
        if self._counts[client] <= self.limit:
            return 0
        return math.ceil(self._window_ends - now)
