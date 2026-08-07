from __future__ import annotations

import json
import os
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field


DATA_PATH = Path(__file__).resolve().parents[1] / "data" / "rule_chunks.jsonl"
STOP_WORDS = {
    "about",
    "after",
    "against",
    "also",
    "been",
    "being",
    "call",
    "does",
    "from",
    "have",
    "into",
    "more",
    "over",
    "play",
    "player",
    "question",
    "should",
    "that",
    "their",
    "there",
    "this",
    "what",
    "when",
    "where",
    "which",
    "while",
    "with",
    "would",
}


class RulingRequest(BaseModel):
    question: str = Field(min_length=1, max_length=4000)


class Citation(BaseModel):
    title: str
    source_url: str


class RulingResponse(BaseModel):
    ruling: str
    call: str | None
    explanation: str
    rule_number: str | None
    section: str | None
    penalty: str | None
    assumptions: list[str]
    missing_information: list[str]
    citations: list[Citation]


def _configured_origins() -> list[str]:
    raw = os.getenv(
        "FRONTEND_ORIGINS",
        "http://localhost:3000,https://ask-the-ref.com,https://www.ask-the-ref.com",
    )
    return [origin.strip().rstrip("/") for origin in raw.split(",") if origin.strip()]


app = FastAPI(title="Ask the Ref API", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=_configured_origins(),
    allow_origin_regex=r"https://.*\.up\.railway\.app",
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)


@lru_cache(maxsize=1)
def _load_chunks() -> list[dict[str, Any]]:
    if not DATA_PATH.exists():
        return []

    chunks: list[dict[str, Any]] = []
    with DATA_PATH.open("r", encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            row = json.loads(line)
            chunks.append(
                {
                    "rule_number": row.get("rule_number"),
                    "rule_title": row.get("rule_title"),
                    "section": row.get("section"),
                    "subsection": row.get("subsection"),
                    "rule_text": row.get("rule_text") or "",
                    "penalty": row.get("penalty"),
                    "source_url": row.get("source_url") or "",
                    "keywords": row.get("keywords") or [],
                }
            )
    return chunks


def _tokens(text: str) -> set[str]:
    return {
        token
        for token in re.findall(r"[a-z0-9']+", text.lower())
        if len(token) > 2 and token not in STOP_WORDS
    }


def _score_chunk(query_tokens: set[str], chunk: dict[str, Any]) -> int:
    haystack = _tokens(
        " ".join(
            [
                str(chunk.get("rule_title") or ""),
                str(chunk.get("subsection") or ""),
                str(chunk.get("rule_text") or ""),
                " ".join(chunk.get("keywords") or []),
            ]
        )
    )
    return len(query_tokens & haystack)


def _top_matches(question: str, limit: int = 3) -> list[dict[str, Any]]:
    query_tokens = _tokens(question)
    if not query_tokens:
        return []

    scored = [
        (_score_chunk(query_tokens, chunk), chunk)
        for chunk in _load_chunks()
    ]
    return [chunk for score, chunk in sorted(scored, key=lambda item: item[0], reverse=True)[:limit] if score > 0]


@app.get("/health")
def health() -> dict[str, Any]:
    chunks = _load_chunks()
    return {"ok": True, "rule_chunks": len(chunks)}


@app.post("/api/v1/rulings", response_model=RulingResponse)
def create_ruling(payload: RulingRequest) -> RulingResponse:
    matches = _top_matches(payload.question)
    if not matches:
        return RulingResponse(
            ruling="Insufficient information",
            call=None,
            explanation=(
                "The deployed MVP could not match that play description to a rulebook chunk yet. "
                "The ingestion data is live, but the full retrieval and ruling engine is still in progress."
            ),
            rule_number=None,
            section=None,
            penalty=None,
            assumptions=[],
            missing_information=["More specific game action is needed."],
            citations=[],
        )

    primary = matches[0]
    title = " ".join(
        part
        for part in [
            f"Rule {primary.get('rule_number')}" if primary.get("rule_number") else "",
            str(primary.get("rule_title") or ""),
            str(primary.get("subsection") or ""),
        ]
        if part
    )
    excerpt = str(primary.get("rule_text") or "").strip().replace("\n", " ")
    if len(excerpt) > 420:
        excerpt = excerpt[:417].rstrip() + "..."

    citations = [
        Citation(
            title=" - ".join(
                part
                for part in [
                    f"Rule {match.get('rule_number')}" if match.get("rule_number") else "",
                    str(match.get("rule_title") or ""),
                    str(match.get("subsection") or ""),
                ]
                if part
            ),
            source_url=str(match.get("source_url") or ""),
        )
        for match in matches
        if match.get("source_url")
    ]

    return RulingResponse(
        ruling="Insufficient information",
        call=None,
        explanation=(
            f"The deployed MVP found a likely rulebook match ({title}), but the final adjudication "
            f"logic is not implemented yet. Relevant rule text: {excerpt}"
        ),
        rule_number=primary.get("rule_number"),
        section=primary.get("section"),
        penalty=primary.get("penalty"),
        assumptions=["This is a retrieval-only MVP response, not a final officiating decision."],
        missing_information=["Full RAG ranking and legal/illegal ruling logic are still being built."],
        citations=citations,
    )
