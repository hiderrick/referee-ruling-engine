from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


RulingVerdict = Literal["Legal", "Illegal", "Insufficient information"]


class RulingRequest(BaseModel):
    question: str = Field(min_length=1, max_length=4000)
    review_mode: Literal["standard", "enhanced"] = "standard"


class Citation(BaseModel):
    title: str
    source_url: str


class RulingResponse(BaseModel):
    ruling: RulingVerdict
    call: str | None
    explanation: str
    review_reason: str | None = None
    rule_number: str | None
    section: str | None
    penalty: str | None
    assumptions: list[str]
    missing_information: list[str]
    confidence: float = Field(ge=0.0, le=1.0)
    citations: list[Citation]


class PlayFacts(BaseModel):
    action: str = Field(
        description="Primary basketball action, such as dribbling, shooting, passing, screening, or challenging."
    )
    actor: str = Field(description="Player, team, coach, or official involved in the action.")
    timing: str | None = Field(description="Timing facts, such as after gathering, before expiration, or for a stated count.")
    location: str | None = Field(
        description="Court location, such as backcourt, frontcourt, lane, paint, rim, or out of bounds."
    )
    possession_control: str | None = Field(
        description="Ball possession or control state, such as team control, player control, loose ball, or ended dribble."
    )
    contact_type: str | None = Field(description="Physical contact details, if any.")
    exceptions: list[str] = Field(description="Potential rule exceptions described in the play facts.")


class RulingEvaluation(BaseModel):
    ruling: RulingVerdict
    call: str | None
    explanation: str
    rule_number: str | None
    section: str | None
    penalty: str | None
    assumptions: list[str]
    missing_information: list[str]
    confidence: float = Field(ge=0.0, le=1.0)
    cited_source_urls: list[str] = Field(
        description="source_url values copied exactly from the retrieved rule chunks used for the ruling."
    )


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
