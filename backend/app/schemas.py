from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


RulingVerdict = Literal["Legal", "Illegal", "Insufficient information"]


class RulingRequest(BaseModel):
    question: str = Field(min_length=1, max_length=4000)


class Citation(BaseModel):
    title: str
    source_url: str


class RulingResponse(BaseModel):
    ruling: RulingVerdict
    call: str | None
    explanation: str
    rule_number: str | None
    section: str | None
    penalty: str | None
    assumptions: list[str]
    missing_information: list[str]
    confidence: float = Field(ge=0.0, le=1.0)
    citations: list[Citation]


class RuleDetail(BaseModel):
    chunk_id: str
    document_type: str
    season: str | None = None
    rule_number: str | None = None
    rule_title: str | None = None
    section: str | None = None
    subsection: str | None = None
    rule_text: str
    penalty: str | None = None
    source_url: str = ""
    breadcrumb: str = ""
    keywords: list[str] = Field(default_factory=list)


class HealthResponse(BaseModel):
    ok: bool
    store: str
    rule_chunks: int
    openai_configured: bool
    database_url_configured: bool
    error: str | None = None


class RetrievedRule(BaseModel):
    chunk: RuleDetail
    score: float
    vector_score: float = 0.0
    keyword_score: float = 0.0

    def prompt_dict(self) -> dict[str, Any]:
        c = self.chunk
        return {
            "chunk_id": c.chunk_id,
            "rule_number": c.rule_number,
            "rule_title": c.rule_title,
            "section": c.section,
            "subsection": c.subsection,
            "document_type": c.document_type,
            "penalty": c.penalty,
            "source_url": c.source_url,
            "rule_text": c.rule_text,
        }
