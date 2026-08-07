from __future__ import annotations

import json
import os
import re
from typing import Any, Callable

from ingest.config import load_config

from .schemas import Citation, RetrievedRule, RulingResponse


SUPPORTED_RULINGS = {"Legal", "Illegal", "Insufficient information"}


def generate_ruling(question: str, retrieved: list[RetrievedRule]) -> RulingResponse:
    if not retrieved or retrieved[0].score < 0.08:
        return RulingResponse(
            ruling="Insufficient information",
            call=None,
            explanation="I could not match the play description to enough official NBA rule text to make a supported ruling.",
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
            return _generate_with_openai(question, retrieved, cfg.openai_api_key)
        except Exception:
            # Local/dev resilience: keep the API usable if generation fails.
            # Citation validation still happens in the heuristic path.
            pass

    return _generate_heuristic(question, retrieved)


def _generate_with_openai(question: str, retrieved: list[RetrievedRule], api_key: str) -> RulingResponse:
    from openai import OpenAI  # type: ignore

    client = OpenAI(api_key=api_key)
    model = os.getenv("RULING_MODEL", "gpt-4.1-mini")
    rules = [r.prompt_dict() for r in retrieved]
    resp = client.chat.completions.create(
        model=model,
        temperature=0.1,
        response_format={"type": "json_object"},
        messages=[
            {
                "role": "system",
                "content": (
                    "You are an NBA rules RAG engine. Use only the retrieved NBA rule chunks as authoritative evidence. "
                    "Never invent rule numbers, sections, penalties, or citations. If the facts are ambiguous or the "
                    "retrieved evidence does not support a ruling, return Insufficient information. Return only JSON "
                    "with keys: ruling, call, explanation, rule_number, section, penalty, assumptions, "
                    "missing_information, confidence, citations. ruling must be Legal, Illegal, or Insufficient information. "
                    "citations must use source_url values from the retrieved chunks."
                ),
            },
            {
                "role": "user",
                "content": json.dumps({"question": question, "retrieved_rules": rules}, ensure_ascii=False),
            },
        ],
    )
    content = resp.choices[0].message.content or "{}"
    data = json.loads(content)
    return _validate_generated(data, retrieved)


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
        data["missing_information"] = list(data.get("missing_information") or []) + [
            "The generated answer did not include a citation from the retrieved rule text."
        ]

    return RulingResponse(
        ruling=ruling,  # type: ignore[arg-type]
        call=data.get("call") if ruling != "Insufficient information" else data.get("call"),
        explanation=str(data.get("explanation") or "The retrieved rules do not support a more specific ruling."),
        rule_number=rule_number,
        section=_normalise_section(section),
        penalty=data.get("penalty"),
        assumptions=[str(v) for v in data.get("assumptions") or []],
        missing_information=[str(v) for v in data.get("missing_information") or []],
        confidence=max(0.0, min(float(data.get("confidence") or 0.0), 1.0)),
        citations=citations,
    )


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
        mentions_gather = any(term in question for term in ["gather", "gathers", "gathered", "ends his dribble", "ends her dribble"])
        mentions_shot_or_pass = any(term in question for term in ["shoot", "shot", "layup", "pass", "passes"])
        standing_pivot = (
            any(term in question for term in ["standing still", "stationary", "catches the ball", "receives the ball"])
            and "pivot" in question
        )
        pivot_returns = "pivot foot" in question and any(
            term in question
            for term in ["returns to the floor", "return to the floor", "comes back down", "touches the floor again"]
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

    out_of_bounds = _first_relevant_rule(retrieved, lambda r: (
        r.chunk.rule_number == "10"
        and (r.chunk.section or "").upper() in {"I", "XIV", "XV"}
    ))
    if out_of_bounds is not None:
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
    word_numbers = {
        "one": 1,
        "two": 2,
        "three": 3,
        "four": 4,
        "five": 5,
    }
    m = re.search(r"\b([1-5])\s+steps?\b", question)
    if m:
        return int(m.group(1))
    for word, value in word_numbers.items():
        if re.search(rf"\b{word}\s+steps?\b", question):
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
