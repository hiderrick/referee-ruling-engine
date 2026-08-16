from __future__ import annotations

import json
import os
import re
from typing import Any, Callable

from ingest.config import load_config

from .schemas import Citation, PlayFacts, RetrievedRule, RulingEvaluation, RulingResponse


SUPPORTED_RULINGS = {"Legal", "Illegal", "Insufficient information"}


def generate_ruling(
    question: str,
    retrieved: list[RetrievedRule],
    enhanced: bool = False,
) -> RulingResponse:
    if not retrieved or retrieved[0].score < 0.08:
        return RulingResponse(
            ruling="Insufficient information",
            call=None,
            explanation="I could not match the play description to enough official NBA rule text to make a supported ruling.",
            review_reason="retrieval_score_below_threshold",
            rule_number=None,
            section=None,
            penalty=None,
            assumptions=[],
            missing_information=["Describe the specific player action, timing, and game context."],
            confidence=0.2,
            citations=[],
        )

    cfg = load_config()
    if cfg.openai_api_key and os.getenv("ENABLE_LLM_RULINGS", "true").lower() not in {"0", "false", "no"}:
        try:
            generated = _generate_with_openai(
                question,
                retrieved,
                cfg.openai_api_key,
                enhanced=enhanced,
            )
            return _apply_deterministic_guardrail(question, retrieved, generated)
        except Exception:
            # Local/dev resilience: keep the API usable if generation fails.
            # Citation validation still happens in the heuristic path.
            pass

    return _generate_heuristic(question, retrieved)


def _generate_with_openai(
    question: str,
    retrieved: list[RetrievedRule],
    api_key: str,
    enhanced: bool = False,
) -> RulingResponse:
    from openai import OpenAI  # type: ignore

    client = OpenAI(api_key=api_key)
    fact_model = os.getenv("FACT_EXTRACTION_MODEL", os.getenv("RULING_MODEL", "gpt-4.1-mini"))
    ruling_model = os.getenv("RULING_MODEL", "gpt-4.1-mini")
    rules = [r.prompt_dict() for r in retrieved]

    facts = _extract_play_facts(client, fact_model, question)
    evaluation = _evaluate_structured_ruling(client, ruling_model, question, facts, rules)
    if enhanced:
        evaluation = _verify_structured_ruling(
            client,
            ruling_model,
            question,
            facts,
            rules,
            evaluation,
        )
    return _validate_generated(_evaluation_to_generated_data(evaluation, retrieved), retrieved)


def _extract_play_facts(client: Any, model: str, question: str) -> PlayFacts:
    resp = client.beta.chat.completions.parse(
        model=model,
        temperature=0.1,
        messages=[
            {
                "role": "system",
                "content": (
                    "You are an expert NBA referee assistant. Extract only objective facts from the user's play "
                    "description. Do not decide whether the play is legal."
                ),
            },
            {
                "role": "user",
                "content": question,
            },
        ],
        response_format=PlayFacts,
    )
    parsed = resp.choices[0].message.parsed
    if parsed is None:
        raise ValueError("OpenAI fact extraction returned no parsed PlayFacts")
    return parsed


def _evaluate_structured_ruling(
    client: Any,
    model: str,
    question: str,
    facts: PlayFacts,
    rules: list[dict[str, Any]],
) -> RulingEvaluation:
    resp = client.beta.chat.completions.parse(
        model=model,
        temperature=0.1,
        messages=[
            {
                "role": "system",
                "content": (
                    "You are an NBA rules RAG engine. Evaluate normalized play facts using only the retrieved NBA rule "
                    "chunks as authoritative evidence. Never invent rule numbers, sections, penalties, or citations. "
                    "Use only source_url values copied exactly from retrieved chunks in cited_source_urls. If the facts "
                    "are ambiguous or the retrieved evidence does not support a ruling, return Insufficient information. "
                    "Do not add illegal facts in assumptions. If a required fact is missing, the ruling must be "
                    "Insufficient information, not Legal or Illegal."
                ),
            },
            {
                "role": "user",
                "content": json.dumps(
                    {
                        "original_question": question,
                        "play_facts": facts.model_dump(),
                        "retrieved_rules": rules,
                        "instructions": [
                            "Return Legal when the facts satisfy an allowed rule or exception.",
                            "Return Illegal when the facts satisfy a prohibited condition.",
                            "Return Insufficient information when a required fact is missing.",
                            "Do not treat a player starting a dribble as a second dribble unless the original question says the player voluntarily ended a first dribble and then began another.",
                            "When Rule 10 Section XIII says a player who has not yet dribbled may take one step before releasing the ball, a described one-step release into a dribble is legal unless another retrieved rule condition is violated.",
                            "Base the answer only on the provided retrieved rule chunks.",
                        ],
                    },
                    ensure_ascii=False,
                ),
            },
        ],
        response_format=RulingEvaluation,
    )
    parsed = resp.choices[0].message.parsed
    if parsed is None:
        raise ValueError("OpenAI rule evaluation returned no parsed RulingEvaluation")
    return parsed


def _verify_structured_ruling(
    client: Any,
    model: str,
    question: str,
    facts: PlayFacts,
    rules: list[dict[str, Any]],
    preliminary: RulingEvaluation,
) -> RulingEvaluation:
    """Premium verification pass using the same model and authoritative rules."""
    resp = client.beta.chat.completions.parse(
        model=model,
        temperature=0.0,
        messages=[
            {
                "role": "system",
                "content": (
                    "You are the final-review referee for an NBA rules RAG engine. Audit the preliminary ruling "
                    "against the normalized facts and retrieved NBA rules. Correct unsupported conclusions, missing "
                    "qualifications, and invalid citations. Use only the retrieved rules and their exact source_url "
                    "values. If any fact required for Legal or Illegal is missing, return Insufficient information."
                ),
            },
            {
                "role": "user",
                "content": json.dumps(
                    {
                        "original_question": question,
                        "play_facts": facts.model_dump(),
                        "retrieved_rules": rules,
                        "preliminary_ruling": preliminary.model_dump(),
                        "instruction": "Return the corrected final ruling after an independent evidence check.",
                    },
                    ensure_ascii=False,
                ),
            },
        ],
        response_format=RulingEvaluation,
    )
    parsed = resp.choices[0].message.parsed
    if parsed is None:
        raise ValueError("OpenAI enhanced verification returned no parsed RulingEvaluation")
    return parsed


def _evaluation_to_generated_data(evaluation: RulingEvaluation, retrieved: list[RetrievedRule]) -> dict[str, Any]:
    by_url = {r.chunk.source_url: r for r in retrieved if r.chunk.source_url}
    citations = [
        {"title": _citation(by_url[url]).title, "source_url": url}
        for url in evaluation.cited_source_urls
        if url in by_url
    ]
    return {
        "ruling": evaluation.ruling,
        "call": evaluation.call,
        "explanation": evaluation.explanation,
        "rule_number": evaluation.rule_number,
        "section": evaluation.section,
        "penalty": evaluation.penalty,
        "assumptions": evaluation.assumptions,
        "missing_information": evaluation.missing_information,
        "confidence": evaluation.confidence,
        "citations": citations,
    }


def _validate_generated(data: dict[str, Any], retrieved: list[RetrievedRule]) -> RulingResponse:
    allowed_urls = {r.chunk.source_url for r in retrieved if r.chunk.source_url}
    allowed_rule_numbers = {r.chunk.rule_number for r in retrieved if r.chunk.rule_number}
    allowed_sections = {r.chunk.section for r in retrieved if r.chunk.section}

    ruling = str(data.get("ruling") or "Insufficient information")
    if ruling not in SUPPORTED_RULINGS:
        ruling = "Insufficient information"

    citations = [
        Citation(title=str(c.get("title") or ""), source_url=str(c.get("source_url") or ""))
        for c in data.get("citations", [])
        if isinstance(c, dict) and c.get("source_url") in allowed_urls
    ]

    rule_number = _normalise_rule_number(data.get("rule_number"))
    if rule_number and rule_number.replace("Rule ", "") not in allowed_rule_numbers:
        rule_number = None

    section = data.get("section")
    if section and section not in allowed_sections and section.replace("Section ", "") not in allowed_sections:
        section = None

    if ruling != "Insufficient information" and not citations:
        ruling = "Insufficient information"
        data["call"] = None
        data["review_reason"] = "missing_valid_citation"
        data["missing_information"] = list(data.get("missing_information") or []) + [
            "The generated answer did not include a citation from the retrieved rule text."
        ]

    missing_information = [str(v) for v in data.get("missing_information") or []]
    if ruling != "Insufficient information" and missing_information:
        ruling = "Insufficient information"
        data["call"] = None
        data["review_reason"] = "generated_missing_information"
        data["explanation"] = (
            "The generated answer identified missing facts needed for a final ruling, so it cannot support a legal "
            "or illegal call."
        )

    return RulingResponse(
        ruling=ruling,  # type: ignore[arg-type]
        call=data.get("call") if ruling != "Insufficient information" else data.get("call"),
        explanation=str(data.get("explanation") or "The retrieved rules do not support a more specific ruling."),
        review_reason=data.get("review_reason") if ruling == "Insufficient information" else None,
        rule_number=rule_number,
        section=_normalise_section(section),
        penalty=data.get("penalty"),
        assumptions=[str(v) for v in data.get("assumptions") or []],
        missing_information=missing_information,
        confidence=max(0.0, min(float(data.get("confidence") or 0.0), 1.0)),
        citations=citations,
    )


def _apply_deterministic_guardrail(
    question: str,
    retrieved: list[RetrievedRule],
    generated: RulingResponse,
) -> RulingResponse:
    deterministic = _deterministic_mvp_ruling(question.lower(), retrieved)
    if deterministic is None:
        return generated
    if (
        generated.ruling == "Illegal"
        and deterministic.ruling == "Legal"
        and deterministic.confidence >= 0.75
    ):
        return deterministic
    return generated


def _generate_heuristic(question: str, retrieved: list[RetrievedRule]) -> RulingResponse:
    q = question.lower()
    if _looks_ambiguous(q):
        return _insufficient_from_retrieval(retrieved)

    deterministic = _deterministic_mvp_ruling(q, retrieved)
    if deterministic is not None:
        return deterministic

    return _insufficient_from_retrieval(retrieved)


def _deterministic_mvp_ruling(question: str, retrieved: list[RetrievedRule]) -> RulingResponse | None:
    traveling = _first_relevant_rule(retrieved, lambda r: (
        r.chunk.rule_number == "10"
        and (
            (r.chunk.section or "").upper() == "XIII"
            or "travel" in (r.chunk.subsection or "").lower()
        )
    ))
    if traveling is not None:
        steps = _step_count(question)
        mentions_gather = any(
            term in question
            for term in [
                "gather", "gathers", "gathered", "picks up", "picked up", "scoops up", "scooped up",
                "collects the ball", "secures the ball", "ends his dribble", "ends her dribble",
                "ends their dribble",
            ]
        )
        mentions_shot_or_pass = any(
            term in question
            for term in ["shoot", "shot", "jump shot", "layup", "laying it in", "lays it in", "release", "releases", "lets go", "pass", "passes"]
        )
        standing_pivot = (
            any(term in question for term in ["standing still", "stationary", "catches the ball", "receives the ball"])
            and "pivot" in question
        )
        pivot_returns = "pivot foot" in question and any(
            term in question
            for term in ["returns to the floor", "return to the floor", "comes back down", "touches the floor again"]
        )
        pivot_lifted_to_start_dribble = (
            "pivot foot" in question
            and any(term in question for term in ["lifts", "lifted", "raises", "raised", "off the floor", "loses contact"])
            and any(term in question for term in ["start a dribble", "starts a dribble", "starting a dribble", "bounces the ball", "bounce the ball", "dribbles"])
        )
        one_step_before_dribble = (
            steps == 1
            and any(term in question for term in ["without dribbling", "before dribbling", "has not yet dribbled"])
            and any(term in question for term in ["dribbles", "starts a dribble", "starts dribbling", "begins a dribble", "begins dribbling"])
            and not any(term in question for term in ["dribbles again", "starts dribbling again", "second dribble", "double dribble"])
        )

        if pivot_returns:
            return _supported_response(
                ruling="Illegal",
                call="Traveling violation",
                rule=traveling,
                explanation=(
                    "The described play says the pivot foot returned to the floor before the player released the ball. "
                    "The retrieved traveling rule requires the player to pass or shoot before the raised pivot foot returns."
                ),
                assumptions=["The referenced foot was the established pivot foot."],
                confidence=0.78,
            )
        if pivot_lifted_to_start_dribble:
            return _supported_response(
                ruling="Illegal",
                call="Traveling violation",
                rule=traveling,
                explanation=(
                    "The described play has the player lift the established pivot foot before releasing the ball to start "
                    "a dribble. The retrieved traveling rule requires the ball to be out of the player's hand before the "
                    "pivot foot is raised when starting a dribble."
                ),
                assumptions=["The left foot was the established pivot foot and the ball was still in the player's hand when that foot was lifted."],
                confidence=0.82,
            )
        if one_step_before_dribble:
            return _supported_response(
                ruling="Legal",
                call="Legal one step before starting dribble",
                rule=traveling,
                explanation=(
                    "The described play has the player take one step before releasing the ball to dribble. The retrieved "
                    "traveling rule allows a player who has not yet dribbled to take one step prior to releasing the ball."
                ),
                assumptions=["The player had not already voluntarily ended a previous dribble and released the ball before taking any additional non-dribbling step."],
                confidence=0.76,
            )
        if steps is not None and steps >= 3 and mentions_gather and mentions_shot_or_pass:
            return _supported_response(
                ruling="Illegal",
                call="Traveling violation",
                rule=traveling,
                explanation=(
                    "The described play includes three or more steps after the gather before the shot or pass. "
                    "The retrieved traveling rule permits two steps in this situation."
                ),
                assumptions=["The player had gathered or ended the dribble before counting the steps."],
                confidence=0.82,
            )
        if steps == 2 and mentions_gather and mentions_shot_or_pass:
            return _supported_response(
                ruling="Legal",
                call="Legal gather and two-step move",
                rule=traveling,
                explanation=(
                    "The described play matches the retrieved traveling rule allowing a progressing player who gathers "
                    "the ball to take two steps before stopping, passing, or shooting."
                ),
                assumptions=["The player released the ball before taking any additional step."],
                confidence=0.78,
            )
        if standing_pivot and not pivot_returns:
            return _supported_response(
                ruling="Legal",
                call="Legal pivot",
                rule=traveling,
                explanation=(
                    "The described play matches the retrieved traveling rule allowing a player who receives the ball "
                    "while standing still to pivot using either foot."
                ),
                assumptions=["The player kept one foot established as the pivot foot and did not return a raised pivot foot before release."],
                confidence=0.75,
            )

    kicked_ball = _first_relevant_rule(retrieved, lambda r: (
        r.chunk.rule_number == "10"
        and (
            (r.chunk.section or "").upper() == "IV"
            or "strike the ball" in (r.chunk.subsection or "").lower()
            or "kick" in r.chunk.rule_text.lower()
        )
    ))
    if kicked_ball is not None and any(term in question for term in ["kick", "kicked", "foot", "leg"]):
        if any(term in question for term in ["accidental", "accidentally", "unintentional", "unintentionally", "inadvertent"]):
            return _supported_response(
                ruling="Legal",
                call="No kicked ball violation",
                rule=kicked_ball,
                explanation=(
                    "The retrieved rule states that kicking or striking the ball with the leg is a violation only when "
                    "it is intentional, and accidental contact with the foot or leg is not a violation."
                ),
                assumptions=["The contact with the foot or leg was accidental."],
                confidence=0.8,
            )
        if any(term in question for term in ["intentional", "intentionally", "purposely", "deliberately"]):
            return _supported_response(
                ruling="Illegal",
                call="Kicked ball violation",
                rule=kicked_ball,
                explanation=(
                    "The described play says the player intentionally kicked or used the leg to move the ball. "
                    "The retrieved rule treats intentional kicking or striking the ball with the leg as a violation."
                ),
                assumptions=["The player intentionally used the foot or leg to contact or move the ball."],
                confidence=0.82,
            )

    dribble = _first_relevant_rule(retrieved, lambda r: r.chunk.rule_number == "10" and (r.chunk.section or "").upper() == "II")
    if dribble is not None:
        if any(term in question for term in ["opponent touched", "defender touched", "deflected", "lost control", "fumbled", "shot hit the rim", "shot hits the rim", "hit the backboard"]):
            return _supported_response(
                ruling="Legal",
                call="Legal second dribble after loss of control",
                rule=dribble,
                explanation=(
                    "The retrieved dribble rule allows a second dribble after loss of control caused by a field goal attempt "
                    "that touches the basket/backboard, an opponent touching the ball, or a qualifying pass or fumble."
                ),
                assumptions=["The first dribble ended because of the described loss-of-control event, not voluntarily."],
                confidence=0.74,
            )
        if any(term in question for term in ["double dribble", "dribbles again", "starts dribbling again", "second dribble"]):
            return _supported_response(
                ruling="Illegal",
                call="Double dribble violation",
                rule=dribble,
                explanation=(
                    "The described play says the player ended a dribble and then began another dribble. "
                    "The retrieved rule says a player may not dribble a second time after voluntarily ending the first dribble."
                ),
                assumptions=["The first dribble had voluntarily ended before the second dribble began."],
                confidence=0.82,
            )
        if any(term in question for term in ["carry", "carries", "carrying", "palms the ball", "hand under the ball", "hand underneath", "lower half of the ball", "pause its motion", "continuation dribble", "continues to dribble"]):
            return _supported_response(
                ruling="Illegal",
                call="Carrying violation",
                rule=dribble,
                explanation=(
                    "The described play has the dribbler putting a hand under the ball, carrying it, or pausing it and "
                    "then continuing the dribble. The retrieved dribble rule prohibits that action."
                ),
                assumptions=["The hand went under the ball enough to carry or pause the dribble."],
                confidence=0.78,
            )

    leaving_court = _first_relevant_rule(retrieved, lambda r: (
        r.chunk.rule_number == "3"
        or (
            r.chunk.rule_number == "10"
            and (r.chunk.section or "").upper() in {"XIV", "XV"}
        )
    ))
    if leaving_court is not None:
        if (
            any(term in question for term in ["steps out of bounds", "stepped out of bounds", "leaves the playing court", "leaves the playing area", "runs around", "bypass"])
            and any(term in question for term in ["screen", "screener", "sideline", "baseline", "obstacle", "gain an advantage", "contest"])
        ):
            return _supported_response(
                ruling="Illegal",
                call="Leaving the playing court violation",
                rule=leaving_court,
                explanation=(
                    "The described player voluntarily leaves the playing court to get around a screen or obstacle and "
                    "return with an advantage. The retrieved rules treat leaving and re-entering the playing court while "
                    "play continues as restricted conduct, with Rule 10's out-of-bounds provisions applying when the player leaves to gain an advantage."
                ),
                assumptions=["The player intentionally left the court during live play and did not leave because of injury, a throw-in, momentum, or another unusual circumstance."],
                confidence=0.7,
            )

    out_of_bounds = _first_relevant_rule(retrieved, lambda r: (
        r.chunk.rule_number == "10"
        and (r.chunk.section or "").upper() in {"I", "XIV", "XV"}
    ))
    if out_of_bounds is not None:
        if any(term in question for term in ["saves the ball", "save the ball", "jumps from inbounds", "before landing out"]):
            return _supported_response(
                ruling="Legal",
                call="Legal save from inbounds",
                rule=out_of_bounds,
                explanation=(
                    "The retrieved out-of-bounds rules make player location depend on court contact. A player who jumps "
                    "from inbounds and releases the ball before landing out has not yet touched out of bounds."
                ),
                assumptions=["The player last touched the floor inbounds and released the ball before touching out of bounds."],
                confidence=0.7,
            )
        if any(term in question for term in ["steps out", "stepped out", "out of bounds", "out-of-bounds"]):
            return _supported_response(
                ruling="Illegal",
                call="Out-of-bounds violation",
                rule=out_of_bounds,
                explanation=(
                    "The described play puts the player or ball out of bounds. The retrieved rule treats being the last "
                    "to touch the ball before it goes out of bounds, or leaving the playing area illegally, as a violation."
                ),
                assumptions=["The player was in possession or was the last player to touch the ball before it went out of bounds."],
                confidence=0.76,
            )

    offensive_three_seconds = _first_relevant_rule(retrieved, lambda r: (
        r.chunk.rule_number == "10"
        and (r.chunk.section or "").upper() == "VI"
    ))
    if offensive_three_seconds is not None:
        seconds = _second_count(question)
        if (
            seconds is not None
            and seconds <= 3
            and any(term in question for term in ["lane", "paint", "key"])
            and any(term in question for term in ["offensive", "offense", "attacking"])
        ):
            return _supported_response(
                ruling="Legal",
                call="No offensive three-second violation",
                rule=offensive_three_seconds,
                explanation=(
                    "The retrieved rule prohibits an offensive player from remaining in the lane for more than three "
                    "seconds. The described count is not more than three seconds."
                ),
                assumptions=["The stated time in the lane is accurate and no separate violation occurred."],
                confidence=0.72,
            )
        if (
            any(term in question for term in ["shooting", "goes up for a shot", "act of shooting", "leaves the lane", "exits the lane"])
            and any(term in question for term in ["lane", "paint", "key"])
            and any(term in question for term in ["offensive", "offense", "attacking"])
        ):
            return _supported_response(
                ruling="Legal",
                call="No offensive three-second violation",
                rule=offensive_three_seconds,
                explanation=(
                    "The retrieved rule allows an offensive player who has been in the lane for less than three seconds "
                    "to continue a shooting motion at the end of the third second, and no violation occurs when the player exits or is imminently exiting."
                ),
                assumptions=["The player began the shooting motion or was exiting before the count became illegal."],
                confidence=0.68,
            )
        if (
            any(term in question for term in ["three seconds", "three-second", "3 seconds", "3-second", "five seconds", "5 seconds"])
            and any(term in question for term in ["lane", "paint", "key"])
            and any(term in question for term in ["offensive", "offense", "attacking"])
        ):
            return _supported_response(
                ruling="Illegal",
                call="Offensive three-second violation",
                rule=offensive_three_seconds,
                explanation=(
                    "The described play has an offensive player remaining in the lane for longer than three seconds. "
                    "The retrieved rule prohibits an offensive player from remaining in that part of the lane for more than three seconds while the team controls the ball."
                ),
                assumptions=["The offensive team had control in the frontcourt and no exception applied."],
                confidence=0.8,
            )

    defensive_three_seconds = _first_relevant_rule(retrieved, lambda r: (
        r.chunk.rule_number == "10"
        and (r.chunk.section or "").upper() == "VII"
    ))
    if defensive_three_seconds is not None:
        if (
            any(term in question for term in ["defensive three", "defender stays", "defender remains", "defensive player"])
            and any(term in question for term in ["lane", "paint", "key"])
            and any(term in question for term in ["actively guarding", "guarding an opponent", "within arm", "arm's length"])
        ):
            return _supported_response(
                ruling="Legal",
                call="No defensive three-second violation",
                rule=defensive_three_seconds,
                explanation=(
                    "The retrieved defensive three-second rule requires a defender in the lane to be actively guarding "
                    "an opponent within three seconds. The described defender is actively guarding."
                ),
                assumptions=["The defender was within arm's length and in a guarding position."],
                confidence=0.74,
            )
        if (
            any(term in question for term in ["defensive three", "defender stays", "defender remains", "defensive player"])
            and any(term in question for term in ["lane", "paint", "key"])
            and not any(term in question for term in ["actively guarding", "guarding an opponent", "within arm"])
        ):
            return _supported_response(
                ruling="Illegal",
                call="Defensive three-second violation",
                rule=defensive_three_seconds,
                explanation=(
                    "The described play has a defensive player remaining in the lane without actively guarding. "
                    "The retrieved rule requires a defensive player in the lane area to be actively guarding an opponent within three seconds."
                ),
                assumptions=["The defender was not actively guarding an opponent and no shot/control exception applied."],
                confidence=0.76,
            )

    eight_seconds = _first_relevant_rule(retrieved, lambda r: (
        r.chunk.rule_number == "10"
        and (r.chunk.section or "").upper() == "VIII"
    ))
    if eight_seconds is not None:
        seconds = _second_count(question)
        if seconds is not None and seconds <= 8 and any(term in question for term in ["advance", "backcourt", "frontcourt"]):
            return _supported_response(
                ruling="Legal",
                call="No eight-second violation",
                rule=eight_seconds,
                explanation=(
                    "The retrieved rule prohibits continuous possession in the backcourt for more than eight consecutive "
                    "seconds. The described team advanced within eight seconds."
                ),
                assumptions=["The team had continuous possession and the stated count is accurate."],
                confidence=0.74,
            )
        if seconds is not None and seconds > 8 and any(term in question for term in ["advance", "backcourt", "frontcourt"]):
            return _supported_response(
                ruling="Illegal",
                call="Eight-second backcourt violation",
                rule=eight_seconds,
                explanation=(
                    "The described play says the team stayed in the backcourt for more than eight seconds before advancing. "
                    "The retrieved rule prohibits continuous possession in the backcourt for more than eight consecutive seconds."
                ),
                assumptions=["The team had continuous possession in its backcourt and no reset exception applied."],
                confidence=0.8,
            )

    ball_in_backcourt = _first_relevant_rule(retrieved, lambda r: (
        r.chunk.rule_number == "10"
        and (r.chunk.section or "").upper() == "IX"
    ))
    if ball_in_backcourt is not None:
        if any(term in question for term in ["defender tipped", "defense tipped", "opponent tipped", "during a rebound", "jump ball", "shot attempt"]):
            return _supported_response(
                ruling="Legal",
                call="No backcourt violation",
                rule=ball_in_backcourt,
                explanation=(
                    "The retrieved backcourt rule applies when a team in control causes the ball to go from frontcourt "
                    "to backcourt and is first to touch it. It does not apply when the ball is tipped away by an opponent, on a try for goal, jump ball, or similar no-control situation."
                ),
                assumptions=["The offensive team did not cause the ball into the backcourt while in team control."],
                confidence=0.72,
            )
        if any(term in question for term in ["backcourt violation", "frontcourt to backcourt", "over and back", "first to touch"]):
            return _supported_response(
                ruling="Illegal",
                call="Backcourt violation",
                rule=ball_in_backcourt,
                explanation=(
                    "The described play matches the retrieved backcourt rule: a player may not be first to touch a ball "
                    "that he or a teammate caused to go from frontcourt to backcourt while the team was in control."
                ),
                assumptions=["The team had control and caused the ball to move from frontcourt to backcourt before touching it first."],
                confidence=0.76,
            )

    basket_interference = _first_relevant_rule(retrieved, lambda r: r.chunk.rule_number == "11")
    if basket_interference is not None:
        if any(term in question for term in ["blocks", "block", "swats", "touches the shot"]) and any(
            term in question for term in ["upward flight", "going up", "before it hits the backboard", "before reaching the rim", "outside the cylinder"]
        ):
            return _supported_response(
                ruling="Legal",
                call="Legal block",
                rule=basket_interference,
                explanation=(
                    "The retrieved basket-interference/goaltending rule prohibits touching the ball under specific conditions "
                    "such as within the cylinder, after certain backboard contact, or on downward flight with a chance to score. "
                    "The described block occurs before those prohibited conditions."
                ),
                assumptions=["The ball was not in the cylinder, not on downward flight with a chance to score, and had not already hit the backboard in a prohibited way."],
                confidence=0.68,
            )
        if any(term in question for term in ["touches the rim", "touches rim", "grabs the rim", "pulls the rim"]) and any(
            term in question for term in ["ball is on", "ball on", "on the basket", "within the basket", "on it"]
        ):
            return _supported_response(
                ruling="Illegal",
                call="Basket interference",
                rule=basket_interference,
                explanation=(
                    "The described play has a player touching the rim or basket while the ball is on or within the basket. "
                    "The retrieved basket-interference/goaltending rule prohibits this action."
                ),
                assumptions=["The ball was live and was on or within the basket when the rim was touched."],
                confidence=0.8,
            )
        if "goaltend" in question or "goaltending" in question:
            return _supported_response(
                ruling="Illegal",
                call="Goaltending",
                rule=basket_interference,
                explanation=(
                    "The described play concerns goaltending or basket interference and the retrieved rule lists prohibited "
                    "actions involving the ball near the basket, rim, or cylinder."
                ),
                assumptions=["The shot or ball location met the rule's goaltending/basket-interference conditions."],
                confidence=0.68,
            )

    shot_clock = _first_relevant_rule(retrieved, lambda r: r.chunk.rule_number == "7")
    if shot_clock is not None:
        if any(term in question for term in ["shot clock", "24 seconds", "twenty four seconds", "twenty-four seconds"]):
            if any(term in question for term in ["leaves before", "released before", "left before", "before the shot clock expires"]) and any(
                term in question for term in ["hits the rim", "hit the rim", "touches the rim", "touches ring", "hits ring"]
            ):
                return _supported_response(
                    ruling="Legal",
                    call="Legal field goal attempt before shot-clock expiration",
                    rule=shot_clock,
                    explanation=(
                        "The retrieved shot-clock rule requires the ball to leave the shooter's hand before expiration "
                        "and then contact the basket ring. The described shot satisfies both conditions."
                    ),
                    assumptions=["The ball left the hand before the shot clock expired and contacted the basket ring."],
                    confidence=0.78,
                )
            if any(term in question for term in ["after the shot clock", "after it expires", "after clock expires", "clock hits zero", "shot clock reads 0", "does not hit the rim", "misses the rim"]):
                return _supported_response(
                    ruling="Illegal",
                    call="Shot-clock violation",
                    rule=shot_clock,
                    explanation=(
                        "The retrieved shot-clock rule requires a legal field goal attempt before the clock expires and "
                        "requires the ball to contact the basket ring. The described play fails one of those conditions."
                    ),
                    assumptions=["No defensive foul, kicked ball, or other reset exception occurred before the violation."],
                    confidence=0.78,
                )

    free_throw = _first_relevant_rule(retrieved, lambda r: r.chunk.rule_number == "9")
    if free_throw is not None:
        seconds = _second_count(question)
        if any(term in question for term in ["free throw", "free-throw", "foul shot"]):
            if seconds is not None and seconds <= 10 and any(term in question for term in ["releases", "shoots", "attempts"]):
                return _supported_response(
                    ruling="Legal",
                    call="Legal free throw timing",
                    rule=free_throw,
                    explanation=(
                        "The retrieved free-throw rule requires the shooter to attempt the free throw within 10 seconds. "
                        "The described attempt is within that limit."
                    ),
                    assumptions=["The official had already placed the ball at the shooter's disposal."],
                    confidence=0.72,
                )
            if seconds is not None and seconds > 10:
                return _supported_response(
                    ruling="Illegal",
                    call="Free throw timing violation",
                    rule=free_throw,
                    explanation=(
                        "The retrieved free-throw rule requires the shooter to attempt the free throw within 10 seconds "
                        "of controlling the ball. The described shooter exceeds that limit."
                    ),
                    assumptions=["The official had placed the ball at the shooter's disposal and the shooter controlled it for the stated time."],
                    confidence=0.78,
                )
            if any(term in question for term in ["steps over", "crosses the free throw line", "over the free throw line"]) and any(
                term in question for term in ["before it hits", "before the ball touches", "before the ball hits", "before the free throw ends"]
            ):
                return _supported_response(
                    ruling="Illegal",
                    call="Free throw line violation",
                    rule=free_throw,
                    explanation=(
                        "The retrieved free-throw rule says the shooter may not step over the plane of the free throw "
                        "line until the ball touches the basket ring, backboard, or the free throw ends."
                    ),
                    assumptions=["The shooter crossed the plane before the ball touched the ring/backboard or the free throw ended."],
                    confidence=0.78,
                )

    personal_foul = _first_relevant_rule(retrieved, lambda r: r.chunk.rule_number == "12")
    if personal_foul is not None:
        if any(term in question for term in ["hand on the ball", "hand is on the ball", "hand while it is touching the ball", "part of the hand is in contact with the ball"]):
            return _supported_response(
                ruling="Legal",
                call="Legal contact with hand on ball",
                rule=personal_foul,
                explanation=(
                    "The retrieved personal-foul rule says contact on the offensive player's hand is legal while that "
                    "part of the hand is in contact with the ball, except for flagrant or punching fouls."
                ),
                assumptions=["The contact was only on the hand while that hand was in contact with the ball, and it was not flagrant or punching contact."],
                confidence=0.78,
            )
        no_effect = any(term in question for term in ["does not affect", "did not affect", "no effect", "no impact", "doesn't affect"])
        effect_terms = any(term in question for term in ["affects", "changes", "reroutes", "knocks", "dislodges", "balance", "rhythm", "speed", "quickness"])
        if any(term in question for term in ["incidental", "minor", "slight", "brushes", "light contact"]) and (no_effect or not effect_terms):
            return _supported_response(
                ruling="Legal",
                call="Incidental contact",
                rule=personal_foul,
                explanation=(
                    "The retrieved personal-foul rule says incidental hand contact should be ignored if it does not affect "
                    "the offensive player's speed, quickness, balance, or rhythm."
                ),
                assumptions=["The contact did not affect the player's speed, quickness, balance, rhythm, or shot motion."],
                confidence=0.72,
            )
        if any(term in question for term in ["hits the wrist", "hits his wrist", "hits her wrist", "slaps the wrist", "fouls the wrist", "affects the shot", "affects his shot", "affects her shot"]):
            return _supported_response(
                ruling="Illegal",
                call="Defensive personal foul",
                rule=personal_foul,
                explanation=(
                    "The described contact affects the offensive player's shooting motion or body control. The retrieved "
                    "personal-foul rule prohibits illegal defensive contact and only ignores incidental hand contact that does not affect the player."
                ),
                assumptions=["The contact was not limited to the hand while it was on the ball and it affected the shooter's motion, balance, or rhythm."],
                confidence=0.76,
            )
        if any(term in question for term in ["pushes", "push", "holds", "hold", "impedes", "body check", "reroutes", "dislodges"]):
            return _supported_response(
                ruling="Illegal",
                call="Personal foul",
                rule=personal_foul,
                explanation=(
                    "The retrieved personal-foul rule prohibits holding, pushing, charging into, impeding, body-checking, "
                    "or re-routing an opponent through illegal contact."
                ),
                assumptions=["The contact caused displacement, re-routing, or an advantage and was not incidental."],
                confidence=0.78,
            )
        if any(term in question for term in ["legal guarding position", "established position"]) and any(
            term in question for term in ["dribbler charges", "offensive player charges", "runs into", "plows into"]
        ):
            return _supported_response(
                ruling="Illegal",
                call="Offensive foul",
                rule=personal_foul,
                explanation=(
                    "The retrieved rule for a dribbler says the dribbler may not charge into an opponent who has established "
                    "a legal guarding position, and responsibility for illegal contact is on the dribbler."
                ),
                assumptions=["The defender established legal guarding position before the contact."],
                confidence=0.78,
            )
        if any(term in question for term in ["screen", "pick"]) and any(term in question for term in ["stationary", "set", "gives space", "normal step"]):
            return _supported_response(
                ruling="Legal",
                call="Legal screen",
                rule=personal_foul,
                explanation=(
                    "The retrieved screening rule prohibits screens that are too close, moving into contact, or deny a moving "
                    "opponent a chance to avoid contact. A stationary screen with proper space fits the legal side of that rule."
                ),
                assumptions=["The screener was stationary, gave the opponent proper space, and did not move into illegal contact."],
                confidence=0.7,
            )

    challenge = _first_relevant_rule(retrieved, lambda r: r.chunk.rule_number == "14")
    if challenge is not None and "challenge" in question:
        if any(term in question for term in ["foul", "out-of-bounds", "out of bounds", "goaltending", "basket interference"]):
            return _supported_response(
                ruling="Legal",
                call="Challengeable event",
                rule=challenge,
                explanation=(
                    "The retrieved Coach's Challenge rule allows a team to challenge certain called events, including "
                    "called fouls, called out-of-bounds violations, and called goaltending or basket-interference violations."
                ),
                assumptions=["The team has an available Challenge and follows the timeout/signal procedure in Rule 14."],
                confidence=0.74,
            )
        if any(term in question for term in ["travel", "double dribble", "three-second", "three seconds", "non-call", "no-call"]):
            return _supported_response(
                ruling="Illegal",
                call="Not a challengeable event",
                rule=challenge,
                explanation=(
                    "The retrieved Coach's Challenge rule says violations such as traveling, double dribble, and three-seconds, "
                    "as well as non-calls, are not challengeable events."
                ),
                assumptions=["The challenge is aimed only at that non-reviewable event and not at a separately challengeable called foul."],
                confidence=0.76,
            )

    return None


def _supported_response(
    *,
    ruling: str,
    call: str,
    rule: RetrievedRule,
    explanation: str,
    assumptions: list[str],
    confidence: float,
) -> RulingResponse:
    return RulingResponse(
        ruling=ruling,  # type: ignore[arg-type]
        call=call,
        explanation=explanation,
        rule_number=_normalise_rule_number(rule.chunk.rule_number),
        section=_normalise_section(rule.chunk.section),
        penalty=rule.chunk.penalty,
        assumptions=assumptions,
        missing_information=[],
        confidence=confidence,
        citations=[_citation(rule)] if rule.chunk.source_url else [],
    )


def _insufficient_from_retrieval(retrieved: list[RetrievedRule]) -> RulingResponse:
    primary = retrieved[0].chunk
    call = _infer_call(
        "",
        " ".join([primary.rule_text, primary.rule_title or "", primary.subsection or ""]).lower(),
        primary.subsection,
        primary.rule_title,
    )
    return RulingResponse(
        ruling="Insufficient information",
        call=call,
        explanation=_explanation("Insufficient information", call, primary.rule_text),
        rule_number=_normalise_rule_number(primary.rule_number),
        section=_normalise_section(primary.section),
        penalty=primary.penalty,
        assumptions=[],
        missing_information=[
            "The retrieved rule text is relevant, but the play facts are not specific enough for a supported legal/illegal ruling."
        ],
        review_reason="deterministic_fallback_no_match",
        confidence=round(min(retrieved[0].score, 0.55), 2),
        citations=[_citation(r) for r in retrieved[:3] if r.chunk.source_url],
    )


def _first_relevant_rule(
    retrieved: list[RetrievedRule],
    predicate: Callable[[RetrievedRule], bool],
) -> RetrievedRule | None:
    for rule in retrieved:
        if predicate(rule):
            return rule
    return None


def _step_count(question: str) -> int | None:
    if re.search(r"\bhops?\s+once\b.*\bhops?\s+again\b", question):
        return 2
    if re.search(r"\b(?:takes\s+)?a\s+step\b.*\b(?:with|on)\s+each\s+foot\b", question):
        return 2
    if re.search(r"\b(?:pair|couple)\s+of\s+(?:steps?|strides?|hops?)\b", question):
        return 2
    word_numbers = {
        "a": 1,
        "one": 1,
        "once": 1,
        "pair": 2,
        "couple": 2,
        "two": 2,
        "twice": 2,
        "three": 3,
        "four": 4,
        "five": 5,
    }
    m = re.search(r"\b([1-5])\s+(?:steps?|strides?|hops?)\b", question)
    if m:
        return int(m.group(1))
    for word, value in word_numbers.items():
        if re.search(rf"\b{word}\s+(?:steps?|strides?|hops?)\b", question):
            return value
    return None


def _second_count(question: str) -> int | None:
    word_numbers = {
        "one": 1,
        "two": 2,
        "three": 3,
        "four": 4,
        "five": 5,
        "six": 6,
        "seven": 7,
        "eight": 8,
        "nine": 9,
        "ten": 10,
    }
    m = re.search(r"\b([1-9]|1[0-9])\s+seconds?\b", question)
    if m:
        return int(m.group(1))
    for word, value in word_numbers.items():
        if re.search(rf"\b{word}\s+seconds?\b", question):
            return value
    return None


def _infer_call(question: str, text: str, subsection: str | None, title: str | None) -> str | None:
    candidates = [
        ("travel", "Traveling violation"),
        ("double dribble", "Double dribble violation"),
        ("goaltend", "Goaltending"),
        ("basket interference", "Basket interference"),
        ("backcourt", "Backcourt violation"),
        ("shot clock", "Shot-clock violation"),
        ("three second", "Three-second violation"),
        ("3 second", "Three-second violation"),
        ("foul", "Foul"),
        ("technical", "Technical foul"),
        ("flagrant", "Flagrant foul"),
        ("out of bounds", "Out-of-bounds violation"),
        ("challenge", "Coach's Challenge eligibility"),
    ]
    haystack = f"{question} {text}"
    for needle, call in candidates:
        if needle in haystack:
            return call
    if subsection:
        return subsection
    if title:
        return title
    return None


def _looks_ambiguous(question: str) -> bool:
    ambiguity_terms = {"maybe", "might", "could", "unclear", "not sure", "depends"}
    too_short = len(re.findall(r"[a-z0-9']+", question.lower())) < 5
    return too_short or any(term in question.lower() for term in ambiguity_terms)


def _explanation(ruling: str, call: str | None, rule_text: str) -> str:
    excerpt = " ".join(rule_text.split())
    if len(excerpt) > 360:
        excerpt = excerpt[:357].rstrip() + "..."
    if ruling == "Insufficient information":
        return f"The retrieved rule text is relevant, but the described play is missing facts needed for a final ruling. Relevant rule text: {excerpt}"
    return f"The retrieved NBA rule text supports {call or 'the ruling'}. Relevant rule text: {excerpt}"


def _citation(rule: RetrievedRule) -> Citation:
    c = rule.chunk
    title = " - ".join(
        part
        for part in [
            _normalise_rule_number(c.rule_number),
            c.rule_title,
            _normalise_section(c.section),
            c.subsection,
        ]
        if part
    )
    return Citation(title=title or c.chunk_id, source_url=c.source_url)


def _normalise_rule_number(value: Any) -> str | None:
    if value is None:
        return None
    raw = str(value).strip()
    if not raw:
        return None
    if raw.lower().startswith("rule "):
        return raw
    return f"Rule {raw}"


def _normalise_section(value: Any) -> str | None:
    if value is None:
        return None
    raw = str(value).strip()
    if not raw:
        return None
    if raw.lower().startswith("section "):
        return raw
    return f"Section {raw}"
