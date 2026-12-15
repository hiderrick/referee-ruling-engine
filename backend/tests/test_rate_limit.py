from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from app.rate_limit import RateLimiter  # noqa: E402


class RateLimiterTests(unittest.TestCase):
    def setUp(self):
        clock = patch("app.rate_limit.time.monotonic", return_value=1000.0)
        self.clock = clock.start()
        self.addCleanup(clock.stop)
        self.limiter = RateLimiter(limit=2, window_seconds=600)

    def test_allows_the_limit_then_reports_the_wait(self):
        self.assertEqual([self.limiter.hit("a"), self.limiter.hit("a")], [0, 0])
        self.clock.return_value = 1100.5
        self.assertEqual(self.limiter.hit("a"), 500)

    def test_counts_clients_separately(self):
        for _ in range(3):
            self.limiter.hit("a")
        self.assertEqual(self.limiter.hit("b"), 0)

    def test_window_reset_frees_clients_and_memory(self):
        for client in ("a", "a", "a", "b"):
            self.limiter.hit(client)
        self.clock.return_value = 1600.0
        self.assertEqual(self.limiter.hit("a"), 0)
        self.assertEqual(len(self.limiter._counts), 1)


if __name__ == "__main__":
    unittest.main()
