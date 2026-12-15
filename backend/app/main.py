from __future__ import annotations

import logging
import os

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware

from .rate_limit import RateLimiter
from .retrieval import get_store, runtime_config_status
from .ruling import generate_ruling
from .schemas import HealthResponse, RuleDetail, RulingRequest, RulingResponse

logger = logging.getLogger(__name__)


def _configured_origins() -> list[str]:
    raw = os.getenv(
        "FRONTEND_ORIGINS",
        "http://localhost:3000,https://ask-the-ref.com,https://www.ask-the-ref.com",
    )
    return [origin.strip().rstrip("/") for origin in raw.split(",") if origin.strip()]


# Fits the longest question we accept, even when every character is JSON-escaped.
MAX_BODY_BYTES = 64 * 1024

app = FastAPI(title="Ask the Ref API", version="0.2.0", max_body_size=MAX_BODY_BYTES)
app.add_middleware(
    CORSMiddleware,
    allow_origins=_configured_origins(),
    allow_origin_regex=r"https://.*\.up\.railway\.app",
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)

# Each ruling makes up to three paid OpenAI requests.
ruling_limiter = RateLimiter(limit=int(os.getenv("RULING_RATE_LIMIT", "20")), window_seconds=600)


async def limit_rulings(request: Request) -> None:
    # Railway's edge overwrites X-Real-IP, so callers cannot choose their own key. A server
    # calling this on behalf of its users must be exempted, or they would all share one key.
    client = request.headers.get("x-real-ip") or (request.client.host if request.client else "")
    retry_after = ruling_limiter.hit(client)
    if retry_after:
        raise HTTPException(
            status_code=429,
            detail="Too many rulings requested. Please try again in a few minutes.",
            headers={"Retry-After": str(retry_after)},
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
    except Exception:
        logger.exception("Health check could not read the rule store")
        return HealthResponse(
            ok=False,
            store="postgres" if status["database_url_configured"] else "local",
            rule_chunks=0,
            openai_configured=status["openai_configured"],
            database_url_configured=status["database_url_configured"],
            error="The rule store is unavailable. See the server logs.",
        )


@app.post("/api/v1/rulings", response_model=RulingResponse, dependencies=[Depends(limit_rulings)])
def create_ruling(payload: RulingRequest) -> RulingResponse:
    try:
        matches = get_store().retrieve(payload.question)
    except Exception as exc:
        logger.exception("Rule retrieval failed")
        raise HTTPException(
            status_code=503, detail="Rule retrieval is unavailable. Please try again later."
        ) from exc
    return generate_ruling(payload.question, matches)


@app.get("/api/v1/rules/{rule_id}", response_model=RuleDetail)
def get_rule(rule_id: str) -> RuleDetail:
    try:
        rule = get_store().get_rule(rule_id)
    except Exception as exc:
        logger.exception("Rule lookup failed")
        raise HTTPException(status_code=503, detail="Rule store is unavailable.") from exc
    if rule is None:
        raise HTTPException(status_code=404, detail="Rule not found")
    return rule
