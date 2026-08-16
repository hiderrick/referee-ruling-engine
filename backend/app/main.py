from __future__ import annotations

import os
import secrets
from typing import Optional

from fastapi import FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from .retrieval import get_store, runtime_config_status
from .ruling import generate_ruling
from .schemas import HealthResponse, RuleDetail, RulingRequest, RulingResponse


def _configured_origins() -> list[str]:
    raw = os.getenv(
        "FRONTEND_ORIGINS",
        "http://localhost:3000,https://ask-the-ref.com,https://www.ask-the-ref.com",
    )
    return [origin.strip().rstrip("/") for origin in raw.split(",") if origin.strip()]


app = FastAPI(title="Ask the Ref API", version="0.2.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=_configured_origins(),
    allow_origin_regex=r"https://.*\.up\.railway\.app",
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)


@app.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    status = runtime_config_status()
    try:
        store = get_store()
        count = store.count()
        return HealthResponse(
            ok=count > 0,
            store=store.name,
            rule_chunks=count,
            openai_configured=status["openai_configured"],
            database_url_configured=status["database_url_configured"],
            error=None if count > 0 else "No rule chunks are available. Run ingestion for this environment.",
        )
    except Exception as exc:
        return HealthResponse(
            ok=False,
            store="postgres" if status["database_url_configured"] else "local",
            rule_chunks=0,
            openai_configured=status["openai_configured"],
            database_url_configured=status["database_url_configured"],
            error=str(exc),
        )


@app.post("/api/v1/rulings", response_model=RulingResponse)
def create_ruling(
    payload: RulingRequest,
    x_ruling_api_key: Optional[str] = Header(default=None),
) -> RulingResponse:
    internal_secret = os.getenv("RULING_API_INTERNAL_SECRET")
    if internal_secret and (
        not x_ruling_api_key
        or not secrets.compare_digest(x_ruling_api_key, internal_secret)
    ):
        raise HTTPException(status_code=401, detail="Invalid ruling API credentials")
    try:
        matches = get_store().retrieve(payload.question)
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Rule retrieval is unavailable: {exc}") from exc
    return generate_ruling(
        payload.question,
        matches,
        enhanced=payload.review_mode == "enhanced",
    )


@app.get("/api/v1/rules/{rule_id}", response_model=RuleDetail)
def get_rule(rule_id: str) -> RuleDetail:
    try:
        rule = get_store().get_rule(rule_id)
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Rule store is unavailable: {exc}") from exc
    if rule is None:
        raise HTTPException(status_code=404, detail="Rule not found")
    return rule
