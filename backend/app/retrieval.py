from __future__ import annotations

import json
import os
import re
import sqlite3
from abc import ABC, abstractmethod
from functools import lru_cache
from typing import Any

from ingest.config import Config, load_config

from .embeddings import cosine_similarity, dev_embed, openai_embed
from .schemas import RetrievedRule, RuleDetail


STOP_WORDS = {
    "about", "after", "against", "also", "been", "being", "call", "does",
    "from", "have", "into", "more", "over", "play", "player", "question",
    "should", "that", "their", "there", "this", "what", "when", "where",
    "which", "while", "with", "would", "legal", "illegal",
}


def _tokens(text: str) -> set[str]:
    return {
        token
        for token in re.findall(r"[a-z0-9']+", text.lower())
        if len(token) > 2 and token not in STOP_WORDS
    }


def _domain_boost(question: str, row: dict[str, Any]) -> float:
    """Small rulebook-aware boost for exact MVP basketball concepts.

    The offline dev embedding is deterministic, not semantic. These boosts keep
    local MVP behavior aligned with obvious rule references without changing the
    stored authoritative source.
    """
    q = question.lower()
    rule = str(row.get("rule_number") or "")
    section = str(row.get("section") or "").upper()
    subsection = str(row.get("subsection") or "").lower()
    text = str(row.get("rule_text") or "").lower()

    boost = 0.0
    if any(term in q for term in ["travel", "traveling", "gather", "pivot foot", "start a dribble", "starts a dribble", "starting a dribble", "step without dribbling", "without dribbling", "before dribbling", "has not yet dribbled"]):
        if rule == "10" and section == "XIII":
            boost += 0.9
    if any(term in q for term in ["double dribble", "dribbles again", "starts dribbling again", "second dribble", "carry", "carries", "carrying", "palms the ball", "hand under the ball", "hand underneath", "lower half of the ball", "pause its motion", "continuation dribble"]):
        if rule == "10" and section == "II":
            boost += 1.1
    if any(term in q for term in ["out of bounds", "out-of-bounds", "steps out", "stepped out", "sideline", "baseline"]):
        if rule == "10" and section in {"I", "XIV", "XV"}:
            boost += 0.8
        if rule == "8":
            boost += 0.35
    if any(term in q for term in ["leave the playing court", "leaves the playing court", "leaves the playing area", "steps out of bounds", "stepped out of bounds", "runs around", "bypass the screener", "bypass a screener"]):
        if rule == "3":
            boost += 0.9
        if rule == "10" and section in {"XIV", "XV"}:
            boost += 0.9
    if any(term in q for term in ["three seconds", "three-second", "3 seconds", "3-second", "lane", "paint"]):
        if rule == "10" and section in {"VI", "VII"}:
            boost += 0.85
    if any(term in q for term in ["8 seconds", "eight seconds", "10 seconds", "ten seconds", "advance", "backcourt"]):
        if rule == "10" and section in {"VIII", "IX"}:
            boost += 0.85
    if any(term in q for term in ["shot clock", "24 seconds", "twenty four seconds", "twenty-four seconds", "hits the rim", "hit the rim"]):
        if rule == "7":
            boost += 0.85
    if any(term in q for term in ["free throw", "free-throw", "foul shot", "lane violation", "disconcert"]):
        if rule == "9":
            boost += 0.85
    if any(term in q for term in ["rim", "cylinder", "basket interference", "goaltend", "goaltending", "on the basket"]):
        if rule == "11":
            boost += 0.9
    if "challenge" in q:
        if rule == "14":
            boost += 0.9
    if any(term in q for term in ["foul", "contact", "wrist", "hand", "shooter", "incidental", "rhythm", "balance", "push", "hold", "charge", "block", "screen", "legal guarding"]):
        if rule == "12":
            boost += 0.85
    if any(term in q for term in ["kick", "kicked", "foot", "leg"]):
        if rule == "10" and (section == "IV" or "kick" in text or "strike the ball" in subsection):
            boost += 0.8
    return boost


def _domain_query_flags(question: str) -> dict[str, bool]:
    q = question.lower()
    return {
        "q_traveling": any(term in q for term in ["travel", "traveling", "gather", "pivot foot", "start a dribble", "starts a dribble", "starting a dribble", "step without dribbling", "without dribbling", "before dribbling", "has not yet dribbled"]),
        "q_double_dribble": any(term in q for term in ["double dribble", "dribbles again", "starts dribbling again", "second dribble", "carry", "carries", "carrying", "palms the ball", "hand under the ball", "hand underneath", "lower half of the ball", "pause its motion", "continuation dribble"]),
        "q_out_of_bounds": any(term in q for term in ["out of bounds", "out-of-bounds", "steps out", "stepped out", "sideline", "baseline"]),
        "q_leaves_court": any(term in q for term in ["leave the playing court", "leaves the playing court", "leaves the playing area", "steps out of bounds", "stepped out of bounds", "runs around", "bypass the screener", "bypass a screener"]),
        "q_three_seconds": any(term in q for term in ["three seconds", "three-second", "3 seconds", "3-second", "lane", "paint"]),
        "q_backcourt_clock": any(term in q for term in ["8 seconds", "eight seconds", "10 seconds", "ten seconds", "advance", "backcourt"]),
        "q_shot_clock": any(term in q for term in ["shot clock", "24 seconds", "twenty four seconds", "twenty-four seconds", "hits the rim", "hit the rim"]),
        "q_free_throw": any(term in q for term in ["free throw", "free-throw", "foul shot", "lane violation", "disconcert"]),
        "q_basket_interference": any(term in q for term in ["rim", "cylinder", "basket interference", "goaltend", "goaltending", "on the basket"]),
        "q_challenge": "challenge" in q,
        "q_foul_contact": any(term in q for term in ["foul", "contact", "wrist", "hand", "shooter", "incidental", "rhythm", "balance", "push", "hold", "charge", "block", "screen", "legal guarding"]),
        "q_kicked_ball": any(term in q for term in ["kick", "kicked", "foot", "leg"]),
    }


def _embedding_input(row: dict[str, Any]) -> str:
    return "\n".join(
        part
        for part in [
            str(row.get("breadcrumb") or ""),
            str(row.get("rule_text") or ""),
        ]
        if part
    ).strip()


def _rule_detail(row: dict[str, Any]) -> RuleDetail:
    keywords = row.get("keywords") or []
    if isinstance(keywords, str):
        try:
            parsed = json.loads(keywords)
            keywords = parsed if isinstance(parsed, list) else []
        except json.JSONDecodeError:
            keywords = []
    return RuleDetail(
        chunk_id=str(row.get("chunk_id") or ""),
        document_type=str(row.get("document_type") or "official_rule"),
        season=row.get("season"),
        rule_number=row.get("rule_number"),
        rule_title=row.get("rule_title"),
        section=row.get("section"),
        subsection=row.get("subsection"),
        rule_text=str(row.get("rule_text") or ""),
        penalty=row.get("penalty"),
        source_url=str(row.get("source_url") or ""),
        breadcrumb=str(row.get("breadcrumb") or ""),
        keywords=[str(k) for k in keywords],
    )


def _vector_literal(vector: list[float]) -> str:
    return "[" + ",".join(f"{v:.12g}" for v in vector) + "]"


class RuleStore(ABC):
    name: str

    @abstractmethod
    def count(self) -> int:
        raise NotImplementedError

    @abstractmethod
    def retrieve(self, question: str, limit: int = 6) -> list[RetrievedRule]:
        raise NotImplementedError

    @abstractmethod
    def get_rule(self, rule_id: str) -> RuleDetail | None:
        raise NotImplementedError


class LocalRuleStore(RuleStore):
    name = "local"

    def __init__(self, cfg: Config):
        self.cfg = cfg

    @lru_cache(maxsize=1)
    def _rows(self) -> tuple[dict[str, Any], ...]:
        if self.cfg.sqlite_path.exists():
            conn = sqlite3.connect(self.cfg.sqlite_path)
            conn.row_factory = sqlite3.Row
            try:
                rows = conn.execute("SELECT * FROM rule_chunks").fetchall()
                return tuple(dict(r) for r in rows)
            finally:
                conn.close()

        if self.cfg.jsonl_path.exists():
            rows: list[dict[str, Any]] = []
            for line in self.cfg.jsonl_path.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    rows.append(json.loads(line))
            return tuple(rows)

        return tuple()

    def count(self) -> int:
        return len(self._rows())

    def retrieve(self, question: str, limit: int = 6) -> list[RetrievedRule]:
        query_tokens = _tokens(question)
        if not query_tokens:
            return []

        query_vec = dev_embed(question, self.cfg.dev_embedding_dim)
        scored: list[RetrievedRule] = []
        for row in self._rows():
            haystack = _tokens(
                " ".join(
                    [
                        str(row.get("rule_title") or ""),
                        str(row.get("section") or ""),
                        str(row.get("subsection") or ""),
                        str(row.get("rule_text") or ""),
                        " ".join(_rule_detail(row).keywords),
                    ]
                )
            )
            keyword_score = len(query_tokens & haystack) / max(len(query_tokens), 1)
            try:
                row_vec = json.loads(row.get("embedding") or "[]")
            except (TypeError, json.JSONDecodeError):
                row_vec = []
            vector_score = max(cosine_similarity(query_vec, row_vec), 0.0)
            domain_boost = _domain_boost(question, row)
            score = (0.50 * vector_score) + (0.40 * min(keyword_score, 1.0)) + domain_boost
            if score > 0:
                scored.append(
                    RetrievedRule(
                        chunk=_rule_detail(row),
                        score=round(score, 6),
                        vector_score=round(vector_score, 6),
                        keyword_score=round(keyword_score + domain_boost, 6),
                    )
                )

        scored.sort(key=lambda r: (r.score, r.keyword_score, r.vector_score), reverse=True)
        return scored[:limit]

    def get_rule(self, rule_id: str) -> RuleDetail | None:
        wanted = rule_id.lower().removeprefix("rule-").removeprefix("rule ").strip()
        for row in self._rows():
            chunk = _rule_detail(row)
            if chunk.chunk_id == rule_id or (chunk.rule_number or "").lower() == wanted:
                return chunk
        return None


class PostgresRuleStore(RuleStore):
    name = "postgres"

    def __init__(self, cfg: Config):
        self.cfg = cfg
        if not cfg.openai_api_key:
            raise RuntimeError("OPENAI_API_KEY is required when DATABASE_URL is configured.")

    def _connect(self):
        import psycopg  # type: ignore

        return psycopg.connect(self.cfg.postgres_dsn)

    def count(self) -> int:
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT COUNT(*) FROM rule_chunks")
                return int(cur.fetchone()[0])

    def retrieve(self, question: str, limit: int = 6) -> list[RetrievedRule]:
        query_vec = openai_embed(
            question,
            api_key=self.cfg.openai_api_key,
            model=self.cfg.embedding_model,
            dimensions=self.cfg.embedding_dimensions,
        )
        vector = _vector_literal(query_vec)
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    WITH q AS (
                        SELECT
                            %(embedding)s::vector AS embedding,
                            websearch_to_tsquery('english', %(question)s) AS tsq
                    ),
                    vector_hits AS (
                        SELECT
                            rc.*,
                            (1 - (rc.embedding <=> q.embedding))::float AS vector_score,
                            0.0::float AS keyword_score
                        FROM rule_chunks rc, q
                        WHERE rc.embedding IS NOT NULL
                        ORDER BY rc.embedding <=> q.embedding
                        LIMIT %(candidate_limit)s
                    ),
                    keyword_hits AS (
                        SELECT
                            rc.*,
                            0.0::float AS vector_score,
                            ts_rank_cd(rc.fts, q.tsq)::float AS keyword_score
                        FROM rule_chunks rc, q
                        WHERE rc.fts @@ q.tsq
                        ORDER BY ts_rank_cd(rc.fts, q.tsq) DESC
                        LIMIT %(candidate_limit)s
                    ),
                    domain_hits AS (
                        SELECT
                            rc.*,
                            0.0::float AS vector_score,
                            CASE
                                WHEN %(q_traveling)s AND rc.rule_number = '10' AND upper(coalesce(rc.section, '')) = 'XIII' THEN 0.95
                                WHEN %(q_double_dribble)s AND rc.rule_number = '10' AND upper(coalesce(rc.section, '')) = 'II' THEN 1.15
                                WHEN %(q_out_of_bounds)s AND rc.rule_number = '10' AND upper(coalesce(rc.section, '')) IN ('I', 'XIV', 'XV') THEN 0.95
                                WHEN %(q_leaves_court)s AND rc.rule_number = '3' THEN 0.95
                                WHEN %(q_leaves_court)s AND rc.rule_number = '10' AND upper(coalesce(rc.section, '')) IN ('XIV', 'XV') THEN 0.95
                                WHEN %(q_three_seconds)s AND rc.rule_number = '10' AND upper(coalesce(rc.section, '')) IN ('VI', 'VII') THEN 0.95
                                WHEN %(q_backcourt_clock)s AND rc.rule_number = '10' AND upper(coalesce(rc.section, '')) IN ('VIII', 'IX') THEN 0.95
                                WHEN %(q_shot_clock)s AND rc.rule_number = '7' THEN 0.95
                                WHEN %(q_free_throw)s AND rc.rule_number = '9' THEN 0.95
                                WHEN %(q_basket_interference)s AND rc.rule_number = '11' THEN 0.95
                                WHEN %(q_challenge)s AND rc.rule_number = '14' THEN 0.95
                                WHEN %(q_foul_contact)s AND rc.rule_number = '12' THEN 0.95
                                WHEN %(q_kicked_ball)s AND rc.rule_number = '10' AND (
                                    upper(coalesce(rc.section, '')) = 'IV'
                                    OR lower(coalesce(rc.rule_text, '')) LIKE '%%kick%%'
                                    OR lower(coalesce(rc.subsection, '')) LIKE '%%strike the ball%%'
                                ) THEN 0.95
                                ELSE 0.0
                            END AS keyword_score
                        FROM rule_chunks rc
                        WHERE
                            (%(q_traveling)s AND rc.rule_number = '10' AND upper(coalesce(rc.section, '')) = 'XIII')
                            OR (%(q_double_dribble)s AND rc.rule_number = '10' AND upper(coalesce(rc.section, '')) = 'II')
                            OR (%(q_out_of_bounds)s AND rc.rule_number = '10' AND upper(coalesce(rc.section, '')) IN ('I', 'XIV', 'XV'))
                            OR (%(q_leaves_court)s AND rc.rule_number = '3')
                            OR (%(q_leaves_court)s AND rc.rule_number = '10' AND upper(coalesce(rc.section, '')) IN ('XIV', 'XV'))
                            OR (%(q_three_seconds)s AND rc.rule_number = '10' AND upper(coalesce(rc.section, '')) IN ('VI', 'VII'))
                            OR (%(q_backcourt_clock)s AND rc.rule_number = '10' AND upper(coalesce(rc.section, '')) IN ('VIII', 'IX'))
                            OR (%(q_shot_clock)s AND rc.rule_number = '7')
                            OR (%(q_free_throw)s AND rc.rule_number = '9')
                            OR (%(q_basket_interference)s AND rc.rule_number = '11')
                            OR (%(q_challenge)s AND rc.rule_number = '14')
                            OR (%(q_foul_contact)s AND rc.rule_number = '12')
                            OR (%(q_kicked_ball)s AND rc.rule_number = '10' AND (
                                upper(coalesce(rc.section, '')) = 'IV'
                                OR lower(coalesce(rc.rule_text, '')) LIKE '%%kick%%'
                                OR lower(coalesce(rc.subsection, '')) LIKE '%%strike the ball%%'
                            ))
                    ),
                    combined AS (
                        SELECT * FROM vector_hits
                        UNION ALL
                        SELECT * FROM keyword_hits
                        UNION ALL
                        SELECT * FROM domain_hits
                    )
                    SELECT
                        chunk_id, document_type, season, rule_number, rule_title,
                        section, subsection, rule_text, penalty, source_url,
                        breadcrumb, keywords,
                        max(vector_score) AS vector_score,
                        max(keyword_score) AS keyword_score,
                        ((0.65 * max(vector_score)) + (0.35 * LEAST(max(keyword_score), 1.0))) AS score
                    FROM combined
                    GROUP BY
                        chunk_id, document_type, season, rule_number, rule_title,
                        section, subsection, rule_text, penalty, source_url,
                        breadcrumb, keywords
                    ORDER BY score DESC, keyword_score DESC, vector_score DESC
                    LIMIT %(limit)s
                    """,
                    {
                        "embedding": vector,
                        "question": question,
                        "candidate_limit": max(limit * 4, 20),
                        "limit": limit,
                        **_domain_query_flags(question),
                    },
                )
                columns = [desc[0] for desc in cur.description]
                rows = [dict(zip(columns, row)) for row in cur.fetchall()]

        return [
            RetrievedRule(
                chunk=_rule_detail(row),
                score=round(float(row.get("score") or 0.0), 6),
                vector_score=round(float(row.get("vector_score") or 0.0), 6),
                keyword_score=round(float(row.get("keyword_score") or 0.0), 6),
            )
            for row in rows
            if float(row.get("score") or 0.0) > 0
        ]

    def get_rule(self, rule_id: str) -> RuleDetail | None:
        wanted = rule_id.lower().removeprefix("rule-").removeprefix("rule ").strip()
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT
                        chunk_id, document_type, season, rule_number, rule_title,
                        section, subsection, rule_text, penalty, source_url,
                        breadcrumb, keywords
                    FROM rule_chunks
                    WHERE chunk_id = %(rule_id)s OR lower(coalesce(rule_number, '')) = %(wanted)s
                    ORDER BY
                        CASE WHEN chunk_id = %(rule_id)s THEN 0 ELSE 1 END,
                        document_type,
                        section NULLS LAST
                    LIMIT 1
                    """,
                    {"rule_id": rule_id, "wanted": wanted},
                )
                row = cur.fetchone()
                if row is None:
                    return None
                columns = [desc[0] for desc in cur.description]
                return _rule_detail(dict(zip(columns, row)))


@lru_cache(maxsize=1)
def get_store() -> RuleStore:
    cfg = load_config()
    if cfg.postgres_dsn:
        return PostgresRuleStore(cfg)
    return LocalRuleStore(cfg)


def runtime_config_status() -> dict[str, Any]:
    cfg = load_config()
    return {
        "openai_configured": bool(cfg.openai_api_key),
        "database_url_configured": bool(cfg.postgres_dsn),
        "railway_environment": bool(os.getenv("RAILWAY_ENVIRONMENT") or os.getenv("RAILWAY_PROJECT_ID")),
    }
