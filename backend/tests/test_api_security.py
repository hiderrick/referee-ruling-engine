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
