from __future__ import annotations

import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from app.embeddings import openai_embed  # noqa: E402
from app.retrieval import DOMAIN_BOOSTS, LocalRuleStore, _domain_boost, _domain_query_flags, get_store  # noqa: E402
from app.ruling import generate_ruling  # noqa: E402
from app.schemas import PlayFacts, RetrievedRule, RulingEvaluation  # noqa: E402
from ingest.chunker import refine_chunks  # noqa: E402
from ingest.config import Config  # noqa: E402
from ingest.embeddings import embed_chunks  # noqa: E402
from ingest.fetcher import fetch_rulebook_sources  # noqa: E402
from ingest.parser import parse_rulebook_sources  # noqa: E402
from ingest.storage import store_chunks  # noqa: E402


RULEBOOK = BACKEND.parent / "rulebook"


def _cfg(tmp: Path) -> Config:
    cfg = Config()
    cfg.source_file = ""
    cfg.source_dir = str(RULEBOOK)
    cfg.data_dir = tmp
    cfg.openai_api_key = ""
    cfg.postgres_dsn = ""
    cfg.dev_embedding_dim = 64
    cfg.embedding_dimensions = 64
    cfg.ensure_dirs()
    return cfg


class TestBackendMVP(unittest.TestCase):
    def setUp(self):
        self._env = patch.dict(
            os.environ,
            {"DATABASE_URL": "", "OPENAI_API_KEY": "", "ENABLE_LLM_RULINGS": "false"},
            clear=False,
        )
        self._env.start()
        self._tmp = tempfile.TemporaryDirectory()
        self.cfg = _cfg(Path(self._tmp.name))
        chunks = refine_chunks(parse_rulebook_sources(fetch_rulebook_sources(self.cfg), self.cfg))
        embed_chunks(chunks, self.cfg)
        store_chunks(chunks, self.cfg)
        self.store = LocalRuleStore(self.cfg)

    def tearDown(self):
        self._tmp.cleanup()
        self._env.stop()
        get_store.cache_clear()

    def _ruling(self, question: str):
        return generate_ruling(question, self.store.retrieve(question, limit=5))

    def test_local_hybrid_retrieval_returns_source_metadata(self):
        results = self.store.retrieve("A player gathers the ball and takes three steps before shooting", limit=5)
        self.assertTrue(results)
        self.assertTrue(any(r.chunk.rule_number == "10" for r in results))
        self.assertTrue(all(r.chunk.source_url for r in results))
        self.assertTrue(all(r.score > 0 for r in results))

    def test_ruling_response_has_mvp_schema_and_citations(self):
        response = self._ruling("A defender touches the rim while the ball is on it. Is that legal?")
        self.assertIn(response.ruling, {"Legal", "Illegal", "Insufficient information"})
        self.assertGreaterEqual(response.confidence, 0)
        self.assertLessEqual(response.confidence, 1)
        if response.ruling != "Insufficient information":
            self.assertTrue(response.citations)

    def test_llm_path_extracts_facts_then_evaluates_against_retrieved_rules(self):
        retrieved = self.store.retrieve("A player gathers the ball and takes two steps before shooting.", limit=5)
        source_url = next(r.chunk.source_url for r in retrieved if r.chunk.rule_number == "10" and r.chunk.source_url)

        class _FakeMessage:
            def __init__(self, parsed):
                self.parsed = parsed

        class _FakeChoice:
            def __init__(self, parsed):
                self.message = _FakeMessage(parsed)

        class _FakeResponse:
            def __init__(self, parsed):
                self.choices = [_FakeChoice(parsed)]

        class _FakeCompletions:
            def __init__(self):
                self.calls = []

            def parse(self, **kwargs):
                self.calls.append(kwargs)
                if kwargs["response_format"] is PlayFacts:
                    return _FakeResponse(
                        PlayFacts(
                            action="shooting after gather",
                            actor="offensive player",
                            timing="after gathering and taking two steps",
                            location=None,
                            possession_control="player control after gather",
                            contact_type=None,
                            exceptions=[],
                        )
                    )
                return _FakeResponse(
                    RulingEvaluation(
                        ruling="Legal",
                        call="Legal gather and two-step move",
                        explanation="The retrieved traveling rule allows two steps after the gather before shooting.",
                        rule_number="10",
                        section="XIII",
                        penalty=None,
                        assumptions=["The ball was released before any additional step."],
                        missing_information=[],
                        confidence=0.81,
                        cited_source_urls=[source_url],
                    )
                )

        fake_completions = _FakeCompletions()

        class _FakeOpenAI:
            def __init__(self, api_key):
                self.api_key = api_key
                self.beta = types.SimpleNamespace(
                    chat=types.SimpleNamespace(completions=fake_completions)
                )

        fake_openai_module = types.SimpleNamespace(OpenAI=_FakeOpenAI)
        with patch.dict(
            os.environ,
            {"OPENAI_API_KEY": "test-key", "ENABLE_LLM_RULINGS": "true"},
            clear=False,
        ), patch.dict(sys.modules, {"openai": fake_openai_module}):
            response = generate_ruling(
                "A player picks up the ball and takes a pair of strides before laying it in. Is this legal?",
                retrieved,
            )

        self.assertEqual(response.ruling, "Legal")
        self.assertEqual(response.call, "Legal gather and two-step move")
        self.assertEqual(response.rule_number, "Rule 10")
        self.assertEqual(response.section, "Section XIII")
        self.assertEqual(response.citations[0].source_url, source_url)
        self.assertEqual([call["response_format"] for call in fake_completions.calls], [PlayFacts, RulingEvaluation])
        for call in fake_completions.calls:
            self.assertEqual((call["timeout"], call["max_completion_tokens"]), (20, 2000))

    def test_embedding_request_has_a_timeout(self):
        openai = MagicMock()
        with patch.dict(sys.modules, {"openai": openai}):
            openai_embed("play", api_key="test-key", model="test-model", dimensions=1)
        create = openai.OpenAI.return_value.embeddings.create
        self.assertEqual(create.call_args.kwargs.get("timeout"), 20)

    def test_llm_failure_is_logged_and_falls_back(self):
        question = "A player gathers the ball while moving and takes two steps before shooting. Is this legal?"
        retrieved = self.store.retrieve(question, limit=5)
        openai = MagicMock()
        openai.OpenAI.side_effect = RuntimeError("upstream is down")
        with patch.dict(
            os.environ, {"OPENAI_API_KEY": "test-key", "ENABLE_LLM_RULINGS": "true"}
        ), patch.dict(sys.modules, {"openai": openai}), self.assertLogs("app.ruling", "ERROR") as logs:
            response = generate_ruling(question, retrieved)

        self.assertEqual(response.ruling, "Legal")
        self.assertIn("upstream is down", logs.output[0])

    def test_llm_missing_facts_cannot_return_illegal(self):
        retrieved = self.store.retrieve("A player takes one step without dribbling, then dribbles.", limit=5)
        source_url = next(r.chunk.source_url for r in retrieved if r.chunk.source_url)

        data = {
            "ruling": "Illegal",
            "call": "Traveling violation",
            "explanation": "The player traveled.",
            "rule_number": "10",
            "section": "XIII",
            "penalty": None,
            "assumptions": ["The player took more than the allowed steps."],
            "missing_information": ["Exact number of steps taken without dribbling."],
            "confidence": 0.7,
            "citations": [{"title": "Rule 10", "source_url": source_url}],
        }

        from app.ruling import _validate_generated  # noqa: PLC0415

        response = _validate_generated(data, retrieved)
        self.assertEqual(response.ruling, "Insufficient information")
        self.assertIsNone(response.call)

    def test_llm_illegal_overcall_uses_legal_deterministic_guardrail(self):
        retrieved = self.store.retrieve(
            "A player takes one step without dribbling but dribbles and then takes another step",
            limit=5,
        )
        source_url = next(r.chunk.source_url for r in retrieved if r.chunk.rule_number == "10" and r.chunk.source_url)

        class _FakeMessage:
            def __init__(self, parsed):
                self.parsed = parsed

        class _FakeChoice:
            def __init__(self, parsed):
                self.message = _FakeMessage(parsed)

        class _FakeResponse:
            def __init__(self, parsed):
                self.choices = [_FakeChoice(parsed)]

        class _FakeCompletions:
            def parse(self, **kwargs):
                if kwargs["response_format"] is PlayFacts:
                    return _FakeResponse(
                        PlayFacts(
                            action="one step before starting a dribble",
                            actor="offensive player",
                            timing="before dribbling",
                            location=None,
                            possession_control="has not yet dribbled",
                            contact_type=None,
                            exceptions=[],
                        )
                    )
                return _FakeResponse(
                    RulingEvaluation(
                        ruling="Illegal",
                        call="Traveling violation",
                        explanation="Incorrect model overcall.",
                        rule_number="10",
                        section="XIII",
                        penalty=None,
                        assumptions=["The player took more than the allowed two steps without dribbling."],
                        missing_information=[],
                        confidence=0.71,
                        cited_source_urls=[source_url],
                    )
                )

        class _FakeOpenAI:
            def __init__(self, api_key):
                self.beta = types.SimpleNamespace(
                    chat=types.SimpleNamespace(completions=_FakeCompletions())
                )

        fake_openai_module = types.SimpleNamespace(OpenAI=_FakeOpenAI)
        with patch.dict(
            os.environ,
            {"OPENAI_API_KEY": "test-key", "ENABLE_LLM_RULINGS": "true"},
            clear=False,
        ), patch.dict(sys.modules, {"openai": fake_openai_module}):
            response = generate_ruling(
                "A player takes one step without dribbling but dribbles and then takes another step",
                retrieved,
            )

        self.assertEqual(response.ruling, "Legal")
        self.assertEqual(response.call, "Legal one step before starting dribble")
        self.assertEqual(response.rule_number, "Rule 10")
        self.assertEqual(response.section, "Section XIII")

    def test_llm_insufficient_is_not_replaced_by_full_deterministic_fallback(self):
        retrieved = self.store.retrieve("A player gathers the ball and takes two steps before shooting.", limit=5)

        class _FakeMessage:
            def __init__(self, parsed):
                self.parsed = parsed

        class _FakeChoice:
            def __init__(self, parsed):
                self.message = _FakeMessage(parsed)

        class _FakeResponse:
            def __init__(self, parsed):
                self.choices = [_FakeChoice(parsed)]

        class _FakeCompletions:
            def parse(self, **kwargs):
                if kwargs["response_format"] is PlayFacts:
                    return _FakeResponse(
                        PlayFacts(
                            action="shooting after gather",
                            actor="offensive player",
                            timing="after two steps",
                            location=None,
                            possession_control="player control",
                            contact_type=None,
                            exceptions=[],
                        )
                    )
                return _FakeResponse(
                    RulingEvaluation(
                        ruling="Insufficient information",
                        call=None,
                        explanation="The retrieved evidence does not support a final ruling.",
                        rule_number=None,
                        section=None,
                        penalty=None,
                        assumptions=[],
                        missing_information=["The release timing is unclear."],
                        confidence=0.35,
                        cited_source_urls=[],
                    )
                )

        class _FakeOpenAI:
            def __init__(self, api_key):
                self.beta = types.SimpleNamespace(
                    chat=types.SimpleNamespace(completions=_FakeCompletions())
                )

        fake_openai_module = types.SimpleNamespace(OpenAI=_FakeOpenAI)
        with patch.dict(
            os.environ,
            {"OPENAI_API_KEY": "test-key", "ENABLE_LLM_RULINGS": "true"},
            clear=False,
        ), patch.dict(sys.modules, {"openai": fake_openai_module}):
            response = generate_ruling(
                "A player gathers the ball and takes two steps before shooting.",
                retrieved,
            )

        self.assertEqual(response.ruling, "Insufficient information")
        self.assertEqual(response.missing_information, ["The release timing is unclear."])

    def test_ambiguous_question_prefers_insufficient_information(self):
        response = self._ruling("Was that legal?")
        self.assertEqual(response.ruling, "Insufficient information")
        self.assertTrue(response.missing_information)

    def test_legal_two_steps_after_gather(self):
        response = self._ruling("A player gathers the ball while moving and takes two steps before shooting. Is this legal?")
        self.assertEqual(response.ruling, "Legal")
        self.assertEqual(response.call, "Legal gather and two-step move")
        self.assertEqual(response.rule_number, "Rule 10")
        self.assertEqual(response.section, "Section XIII")
        self.assertTrue(response.citations)

    def test_traveling_paraphrases_retrieve_and_rule_as_legal_two_steps(self):
        prompts = [
            "The ball-handler picks up his dribble, hops once, then hops again and releases a jump shot.",
            "A player scoops up the ball off the floor, takes a step with each foot, and lets go a shot attempt.",
            "A player picks up the ball and takes a pair of strides before laying it in. Is this legal?",
        ]
        for prompt in prompts:
            with self.subTest(prompt=prompt):
                retrieved = self.store.retrieve(prompt, limit=5)
                self.assertEqual(retrieved[0].chunk.rule_number, "10")
                self.assertEqual(retrieved[0].chunk.section, "XIII")
                response = generate_ruling(prompt, retrieved)
                self.assertEqual(response.ruling, "Legal")
                self.assertEqual(response.call, "Legal gather and two-step move")
                self.assertEqual(response.rule_number, "Rule 10")
                self.assertEqual(response.section, "Section XIII")
                self.assertTrue(response.citations)

    def test_legal_one_step_before_starting_dribble(self):
        response = self._ruling("A player takes one step without dribbling but dribbles and then takes another step. Is this legal?")
        self.assertEqual(response.ruling, "Legal")
        self.assertEqual(response.call, "Legal one step before starting dribble")
        self.assertEqual(response.rule_number, "Rule 10")
        self.assertEqual(response.section, "Section XIII")
        self.assertTrue(response.citations)

    def test_pivot_foot_lifted_before_starting_dribble_is_travel(self):
        response = self._ruling(
            "A player receives a pass, establishes their left foot as the pivot foot, lifts their left foot off the floor, "
            "and then bounces the ball to start a dribble. Is this legal?"
        )
        self.assertEqual(response.ruling, "Illegal")
        self.assertEqual(response.call, "Traveling violation")
        self.assertEqual(response.rule_number, "Rule 10")
        self.assertEqual(response.section, "Section XIII")
        self.assertTrue(response.citations)

    def test_illegal_three_steps_after_gather(self):
        response = self._ruling("A player gathers the ball and takes three steps before shooting. Is this legal?")
        self.assertEqual(response.ruling, "Illegal")
        self.assertEqual(response.call, "Traveling violation")
        self.assertEqual(response.rule_number, "Rule 10")
        self.assertEqual(response.section, "Section XIII")
        self.assertTrue(response.citations)

    def test_legal_standing_pivot(self):
        response = self._ruling("A player catches the ball standing still, pivots on one foot, and passes. Is this legal?")
        self.assertEqual(response.ruling, "Legal")
        self.assertEqual(response.call, "Legal pivot")
        self.assertEqual(response.rule_number, "Rule 10")
        self.assertEqual(response.section, "Section XIII")
        self.assertTrue(response.citations)

    def test_accidental_foot_contact_is_not_kicked_ball_violation(self):
        response = self._ruling("The ball accidentally hits a player's foot. Is that a kicked ball violation?")
        self.assertEqual(response.ruling, "Legal")
        self.assertEqual(response.call, "No kicked ball violation")
        self.assertEqual(response.rule_number, "Rule 10")
        self.assertEqual(response.section, "Section IV")
        self.assertTrue(response.citations)

    def test_intentional_kick_is_violation(self):
        response = self._ruling("A defender intentionally kicks the ball with his foot. Is that legal?")
        self.assertEqual(response.ruling, "Illegal")
        self.assertEqual(response.call, "Kicked ball violation")
        self.assertEqual(response.rule_number, "Rule 10")
        self.assertEqual(response.section, "Section IV")
        self.assertTrue(response.citations)

    def test_double_dribble_is_violation(self):
        response = self._ruling("A player dribbles, stops, then starts dribbling again. Is that legal?")
        self.assertEqual(response.ruling, "Illegal")
        self.assertEqual(response.call, "Double dribble violation")
        self.assertEqual(response.rule_number, "Rule 10")
        self.assertEqual(response.section, "Section II")
        self.assertTrue(response.citations)

    def test_second_dribble_after_deflection_is_legal(self):
        response = self._ruling("A player stops dribbling, an opponent touched the ball, and then the player dribbles again. Is that legal?")
        self.assertEqual(response.ruling, "Legal")
        self.assertEqual(response.call, "Legal second dribble after loss of control")
        self.assertEqual(response.rule_number, "Rule 10")
        self.assertEqual(response.section, "Section II")
        self.assertTrue(response.citations)

    def test_carry_is_violation(self):
        response = self._ruling("A player puts his hand under the ball, carries it, then continues to dribble. Is that legal?")
        self.assertEqual(response.ruling, "Illegal")
        self.assertEqual(response.call, "Carrying violation")
        self.assertEqual(response.rule_number, "Rule 10")
        self.assertEqual(response.section, "Section II")
        self.assertTrue(response.citations)

    def test_hand_under_lower_half_pause_then_continuation_dribble_is_carry(self):
        response = self._ruling(
            "A player dribbles up court, puts their hand underneath the lower half of the ball to pause its motion, "
            "hesitates to trick the defender, and then pushes the ball back down into a continuation dribble. Is this legal?"
        )
        self.assertEqual(response.ruling, "Illegal")
        self.assertEqual(response.call, "Carrying violation")
        self.assertEqual(response.rule_number, "Rule 10")
        self.assertEqual(response.section, "Section II")
        self.assertTrue(response.citations)

    def test_basket_interference_rim_touch_is_violation(self):
        response = self._ruling("A defender touches the rim while the ball is on it. Is that legal?")
        self.assertEqual(response.ruling, "Illegal")
        self.assertEqual(response.call, "Basket interference")
        self.assertEqual(response.rule_number, "Rule 11")
        self.assertEqual(response.section, "Section I")
        self.assertTrue(response.citations)

    def test_out_of_bounds_is_violation(self):
        response = self._ruling("A player steps out of bounds while holding the ball. Is that legal?")
        self.assertEqual(response.ruling, "Illegal")
        self.assertEqual(response.call, "Out-of-bounds violation")
        self.assertEqual(response.rule_number, "Rule 10")
        self.assertTrue(response.citations)

    def test_inbounds_save_before_landing_out_is_legal(self):
        response = self._ruling("A player jumps from inbounds and saves the ball before landing out of bounds. Is that legal?")
        self.assertEqual(response.ruling, "Legal")
        self.assertEqual(response.call, "Legal save from inbounds")
        self.assertTrue(response.citations)

    def test_defender_leaves_court_to_bypass_screen_is_illegal(self):
        response = self._ruling(
            "A defender gets caught in a tight screen near the sideline. To bypass the screener, the defender steps out "
            "of bounds around the baseline/sideline, runs around the obstacle, and steps back inbounds to contest the play. "
            "Is this legal?"
        )
        self.assertEqual(response.ruling, "Illegal")
        self.assertEqual(response.call, "Leaving the playing court violation")
        self.assertTrue(response.citations)

    def test_offensive_three_seconds_is_violation(self):
        response = self._ruling("An offensive player stays in the lane for five seconds. Is that legal?")
        self.assertEqual(response.ruling, "Illegal")
        self.assertEqual(response.call, "Offensive three-second violation")
        self.assertEqual(response.rule_number, "Rule 10")
        self.assertEqual(response.section, "Section VI")
        self.assertTrue(response.citations)

    def test_two_seconds_in_lane_is_legal(self):
        response = self._ruling("An offensive player stays in the lane for two seconds. Is that legal?")
        self.assertEqual(response.ruling, "Legal")
        self.assertEqual(response.call, "No offensive three-second violation")
        self.assertEqual(response.rule_number, "Rule 10")
        self.assertEqual(response.section, "Section VI")
        self.assertTrue(response.citations)

    def test_defender_actively_guarding_in_paint_is_legal(self):
        response = self._ruling("A defensive player is in the paint while actively guarding an opponent within arm's length. Is that legal?")
        self.assertEqual(response.ruling, "Legal")
        self.assertEqual(response.call, "No defensive three-second violation")
        self.assertEqual(response.rule_number, "Rule 10")
        self.assertEqual(response.section, "Section VII")
        self.assertTrue(response.citations)

    def test_ten_seconds_in_backcourt_is_violation(self):
        response = self._ruling("A team takes 10 seconds to advance the ball from the backcourt. Is that legal?")
        self.assertEqual(response.ruling, "Illegal")
        self.assertEqual(response.call, "Eight-second backcourt violation")
        self.assertEqual(response.rule_number, "Rule 10")
        self.assertEqual(response.section, "Section VIII")
        self.assertTrue(response.citations)

    def test_eight_seconds_to_advance_is_legal(self):
        response = self._ruling("A team takes 8 seconds to advance the ball from the backcourt. Is that legal?")
        self.assertEqual(response.ruling, "Legal")
        self.assertEqual(response.call, "No eight-second violation")
        self.assertEqual(response.rule_number, "Rule 10")
        self.assertEqual(response.section, "Section VIII")
        self.assertTrue(response.citations)

    def test_backcourt_after_defensive_tip_is_legal(self):
        response = self._ruling("A defender tipped the ball into the backcourt and the offense is first to touch it. Is that a backcourt violation?")
        self.assertEqual(response.ruling, "Legal")
        self.assertEqual(response.call, "No backcourt violation")
        self.assertEqual(response.rule_number, "Rule 10")
        self.assertEqual(response.section, "Section IX")
        self.assertTrue(response.citations)

    def test_legal_block_before_downward_flight(self):
        response = self._ruling("A defender blocks a shot on its upward flight before it hits the backboard and outside the cylinder. Is that legal?")
        self.assertEqual(response.ruling, "Legal")
        self.assertEqual(response.call, "Legal block")
        self.assertEqual(response.rule_number, "Rule 11")
        self.assertTrue(response.citations)

    def test_shot_clock_attempt_before_expiration_is_legal(self):
        response = self._ruling("The shot leaves before the shot clock expires and hits the rim. Is that legal?")
        self.assertEqual(response.ruling, "Legal")
        self.assertEqual(response.call, "Legal field goal attempt before shot-clock expiration")
        self.assertEqual(response.rule_number, "Rule 7")
        self.assertTrue(response.citations)

    def test_shot_clock_expired_before_release_is_violation(self):
        response = self._ruling("The shot clock hits zero and the shot is released after it expires. Is that legal?")
        self.assertEqual(response.ruling, "Illegal")
        self.assertEqual(response.call, "Shot-clock violation")
        self.assertEqual(response.rule_number, "Rule 7")
        self.assertTrue(response.citations)

    def test_free_throw_within_ten_seconds_is_legal(self):
        response = self._ruling("A free throw shooter releases the ball after 8 seconds. Is that legal?")
        self.assertEqual(response.ruling, "Legal")
        self.assertEqual(response.call, "Legal free throw timing")
        self.assertEqual(response.rule_number, "Rule 9")
        self.assertTrue(response.citations)

    def test_free_throw_after_ten_seconds_is_violation(self):
        response = self._ruling("A free throw shooter holds the ball for 11 seconds before shooting. Is that legal?")
        self.assertEqual(response.ruling, "Illegal")
        self.assertEqual(response.call, "Free throw timing violation")
        self.assertEqual(response.rule_number, "Rule 9")
        self.assertTrue(response.citations)

    def test_incidental_contact_is_legal(self):
        response = self._ruling("A defender makes slight incidental contact with the shooter's hand and it does not affect rhythm. Is that a foul?")
        self.assertEqual(response.ruling, "Legal")
        self.assertEqual(response.call, "Incidental contact")
        self.assertEqual(response.rule_number, "Rule 12")
        self.assertTrue(response.citations)

    def test_hand_on_ball_contact_is_legal(self):
        response = self._ruling("A defender hits the offensive player's hand while the hand is on the ball. Is that legal?")
        self.assertEqual(response.ruling, "Legal")
        self.assertEqual(response.call, "Legal contact with hand on ball")
        self.assertEqual(response.rule_number, "Rule 12")
        self.assertTrue(response.citations)

    def test_wrist_contact_affecting_shot_is_foul(self):
        response = self._ruling("A defender hits the shooter's wrist and affects the shot. Is that legal?")
        self.assertEqual(response.ruling, "Illegal")
        self.assertEqual(response.call, "Defensive personal foul")
        self.assertEqual(response.rule_number, "Rule 12")
        self.assertTrue(response.citations)

    def test_stationary_screen_with_space_is_legal(self):
        response = self._ruling("A screener sets a stationary screen and gives the defender a normal step of space. Is that legal?")
        self.assertEqual(response.ruling, "Legal")
        self.assertEqual(response.call, "Legal screen")
        self.assertEqual(response.rule_number, "Rule 12")
        self.assertTrue(response.citations)

    def test_foul_call_is_challengeable(self):
        response = self._ruling("Can a coach challenge a foul call?")
        self.assertEqual(response.ruling, "Legal")
        self.assertEqual(response.call, "Challengeable event")
        self.assertEqual(response.rule_number, "Rule 14")
        self.assertEqual(response.section, "Section I")
        self.assertTrue(response.citations)

    def test_traveling_is_not_challengeable(self):
        response = self._ruling("Can a coach challenge a traveling violation?")
        self.assertEqual(response.ruling, "Illegal")
        self.assertEqual(response.call, "Not a challengeable event")
        self.assertEqual(response.rule_number, "Rule 14")
        self.assertEqual(response.section, "Section I")
        self.assertTrue(response.citations)

    def test_get_rule_accepts_chunk_id_and_rule_number(self):
        results = self.store.retrieve("traveling pivot foot", limit=1)
        by_chunk = self.store.get_rule(results[0].chunk.chunk_id)
        by_rule = self.store.get_rule("Rule 10")
        self.assertIsNotNone(by_chunk)
        self.assertIsNotNone(by_rule)
        self.assertEqual(by_rule.rule_number, "10")

    def test_domain_flags_and_boosts_cover_traveling_paraphrases(self):
        flags = _domain_query_flags(
            "The ball-handler picks up his dribble, hops once, then hops again and releases a jump shot."
        )
        self.assertTrue(flags["q_traveling"])
        boost = _domain_boost(
            "A player scoops up the ball and takes a pair of strides.",
            {"rule_number": "10", "section": "XIII", "subsection": "", "rule_text": ""},
        )
        self.assertEqual(boost, DOMAIN_BOOSTS["traveling"])

    def test_out_of_bounds_rule_8_boost_matches_shared_constants(self):
        boost = _domain_boost(
            "A player steps out of bounds on the sideline.",
            {"rule_number": "8", "section": None, "subsection": "", "rule_text": ""},
        )
        self.assertEqual(boost, DOMAIN_BOOSTS["out_of_bounds_rule_8"])

    def test_database_url_selects_postgres_and_requires_openai(self):
        get_store.cache_clear()
        with patch.dict(os.environ, {"DATABASE_URL": "postgresql://example/db", "OPENAI_API_KEY": ""}, clear=False):
            with self.assertRaises(RuntimeError):
                get_store()


if __name__ == "__main__":
    unittest.main(verbosity=2)
