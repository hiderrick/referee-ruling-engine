from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from app import main  # noqa: E402
from app.rate_limit import RateLimiter  # noqa: E402


class _EmptyStore:
    """Matches no rules, so a ruling request never reaches OpenAI."""

    def retrieve(self, question):
        return []


class ApiSecurityTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(main.app)
        store = patch.object(main, "get_store", return_value=_EmptyStore())
        store.start()
        self.addCleanup(store.stop)
        limiter = patch.object(main, "ruling_limiter", RateLimiter(limit=2, window_seconds=600))
        limiter.start()
        self.addCleanup(limiter.stop)

    def _ask(self, ip):
        return self.client.post(
            "/api/v1/rulings", json={"question": "Is this a travel?"}, headers={"X-Real-IP": ip}
        )

    def _post(self, content):
        return self.client.post(
            "/api/v1/rulings", content=content, headers={"Content-Type": "application/json"}
        )

    def test_oversized_body_is_rejected(self):
        body = b'{"question": "' + b"a" * main.MAX_BODY_BYTES + b'"}'
        for name, content in {"content-length": body, "chunked": iter([body])}.items():
            with self.subTest(name):
                self.assertEqual(self._post(content).status_code, 413)

    def test_longest_question_fits_in_the_body_limit(self):
        # Worst case: every character is sent as an escaped surrogate pair (12 bytes).
        body = json.dumps({"question": "\N{BASKETBALL AND HOOP}" * 4000})
        self.assertEqual(self._post(body).status_code, 200)

    def test_rulings_are_rate_limited_per_client(self):
        self.assertEqual([self._ask("198.51.100.1").status_code for _ in range(3)], [200, 200, 429])
        self.assertEqual(self._ask("198.51.100.2").status_code, 200)

    def test_rate_limit_response_says_when_to_retry(self):
        for _ in range(3):
            response = self._ask("198.51.100.1")
        self.assertIn("try again", response.json()["detail"])
        self.assertTrue(0 < int(response.headers["Retry-After"]) <= 600)

    def test_rate_limited_requests_never_reach_the_store(self):
        for _ in range(5):
            self._ask("198.51.100.1")
        self.assertEqual(main.get_store.call_count, 2)

    def test_store_errors_are_logged_but_not_returned(self):
        main.get_store.side_effect = RuntimeError("connection to 10.0.0.5 failed for user rules")
        requests = {
            "/health": lambda: self.client.get("/health"),
            "/api/v1/rules/10": lambda: self.client.get("/api/v1/rules/10"),
            "/api/v1/rulings": lambda: self._ask("198.51.100.1"),
        }
        for path, send in requests.items():
            with self.subTest(path), self.assertLogs("app.main", "ERROR") as logs:
                response = send()
                self.assertEqual(response.status_code, 200 if path == "/health" else 503)
                self.assertIn("unavailable", response.text)
                self.assertNotIn("10.0.0.5", response.text)
                self.assertIn("10.0.0.5", logs.output[0])

    def test_cors_allows_only_configured_origins(self):
        def allowed(origin):
            response = self.client.get("/health", headers={"Origin": origin})
            return response.headers.get("access-control-allow-origin")

        self.assertEqual(allowed("https://ask-the-ref.com"), "https://ask-the-ref.com")
        self.assertIsNone(allowed("https://someone-else.up.railway.app"))
