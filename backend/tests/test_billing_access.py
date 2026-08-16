from __future__ import annotations

import os
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from fastapi import HTTPException

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from app.main import create_ruling  # noqa: E402
from app.ruling import _generate_with_openai  # noqa: E402
from app.schemas import (  # noqa: E402
    Citation,
    PlayFacts,
    RetrievedRule,
    RuleDetail,
    RulingEvaluation,
    RulingRequest,
    RulingResponse,
)


def _response() -> RulingResponse:
    return RulingResponse(
        ruling="Legal",
        call="Legal play",
        explanation="Supported by the retrieved rule.",
        rule_number="Rule 10",
        section="Section XIII",
        penalty=None,
        assumptions=[],
        missing_information=[],
        confidence=0.8,
        citations=[Citation(title="Rule 10", source_url="https://example.test/rule")],
    )


class TestRulingAccessControl(unittest.TestCase):
    def test_configured_internal_secret_rejects_direct_requests(self):
        with patch.dict(os.environ, {"RULING_API_INTERNAL_SECRET": "expected"}, clear=False):
            with self.assertRaises(HTTPException) as raised:
                create_ruling(RulingRequest(question="Was this play legal?"), "wrong")
        self.assertEqual(raised.exception.status_code, 401)

    def test_authorized_premium_request_enables_enhanced_review(self):
        store = Mock()
        store.retrieve.return_value = ["retrieved"]
        with patch.dict(os.environ, {"RULING_API_INTERNAL_SECRET": "expected"}, clear=False), patch(
            "app.main.get_store", return_value=store
        ), patch("app.main.generate_ruling", return_value=_response()) as generate:
            result = create_ruling(
                RulingRequest(question="Was this play legal?", review_mode="enhanced"),
                "expected",
            )
        self.assertEqual(result.ruling, "Legal")
        generate.assert_called_once_with(
            "Was this play legal?", ["retrieved"], enhanced=True
        )


class TestEnhancedReview(unittest.TestCase):
    def test_enhanced_review_runs_independent_third_model_pass(self):
        source_url = "https://example.test/rule-10"
        retrieved = [
            RetrievedRule(
                chunk=RuleDetail(
                    chunk_id="rule-10-xiii",
                    document_type="official_rule",
                    rule_number="10",
                    section="XIII",
                    rule_text="A progressing player may take two steps after gathering.",
                    source_url=source_url,
                ),
                score=0.9,
            )
        ]

        facts = PlayFacts(
            action="shooting after gather",
            actor="offensive player",
            timing="after two steps",
            location=None,
            possession_control="player control",
            contact_type=None,
            exceptions=[],
        )
        preliminary = RulingEvaluation(
            ruling="Insufficient information",
            call=None,
            explanation="Preliminary review was uncertain.",
            rule_number=None,
            section=None,
            penalty=None,
            assumptions=[],
            missing_information=["Release timing"],
            confidence=0.4,
            cited_source_urls=[],
        )
        verified = RulingEvaluation(
            ruling="Legal",
            call="Legal gather and two-step move",
            explanation="The rule permits the described two steps after gathering.",
            rule_number="10",
            section="XIII",
            penalty=None,
            assumptions=["The shot was released before another step."],
            missing_information=[],
            confidence=0.82,
            cited_source_urls=[source_url],
        )

        class _Response:
            def __init__(self, parsed):
                self.choices = [
                    types.SimpleNamespace(message=types.SimpleNamespace(parsed=parsed))
                ]

        class _Completions:
            def __init__(self):
                self.responses = [facts, preliminary, verified]
                self.calls = []

            def parse(self, **kwargs):
                self.calls.append(kwargs)
                return _Response(self.responses.pop(0))

        completions = _Completions()

        class _OpenAI:
            def __init__(self, api_key):
                self.beta = types.SimpleNamespace(
                    chat=types.SimpleNamespace(completions=completions)
                )

        with patch.dict(sys.modules, {"openai": types.SimpleNamespace(OpenAI=_OpenAI)}):
            result = _generate_with_openai(
                "A player gathers, takes two steps, and shoots.",
                retrieved,
                "test-key",
                enhanced=True,
            )

        self.assertEqual(len(completions.calls), 3)
        self.assertEqual(result.ruling, "Legal")
        self.assertEqual(result.citations[0].source_url, source_url)


if __name__ == "__main__":
    unittest.main()
