"""Environment-driven configuration for the ingestion pipeline.

Everything is overridable via environment variables so the exact same code
runs offline (stdlib + local files) or in production (OpenAI + Postgres).
Nothing here imports a third-party library.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

# Repo layout: <repo>/backend/ingest/config.py -> backend dir is parents[1]
BACKEND_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = BACKEND_DIR / "data"
FIXTURES_DIR = BACKEND_DIR / "fixtures"

RULEBOOK_URL = "https://official.nba.com/rulebook/"


def _env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass
class Config:
    """Resolved runtime configuration."""

    # --- Source ---
    rulebook_url: str = os.getenv("NBA_RULEBOOK_URL", RULEBOOK_URL)
    season: str = os.getenv("NBA_SEASON", "2025-26")
    # When network is unavailable, point the fetcher at a local HTML file.
    source_file: str = os.getenv("NBA_SOURCE_FILE", "")

    # --- Storage ---
    data_dir: Path = field(default_factory=lambda: DATA_DIR)
    # Postgres DSN. When empty, the pipeline uses the local SQLite store.
    postgres_dsn: str = os.getenv("DATABASE_URL", "")

    # --- Embeddings ---
    openai_api_key: str = os.getenv("OPENAI_API_KEY", "")
    embedding_model: str = os.getenv("EMBEDDING_MODEL", "text-embedding-3-small")
    # Dimensionality of the deterministic offline embedding fallback.
    dev_embedding_dim: int = int(os.getenv("DEV_EMBEDDING_DIM", "256"))

    # --- Behaviour ---
    cache: bool = _env_bool("NBA_CACHE", True)
    request_timeout: int = int(os.getenv("NBA_HTTP_TIMEOUT", "30"))
    user_agent: str = os.getenv(
        "NBA_USER_AGENT",
        "ScottFosterNBARAG/0.1 (Phase1 ingestion; contact: eng@localhost)",
    )

    @property
    def use_openai(self) -> bool:
        return bool(self.openai_api_key)

    @property
    def use_postgres(self) -> bool:
        return bool(self.postgres_dsn)

    @property
    def cache_path(self) -> Path:
        return self.data_dir / "rulebook_cache.html"

    @property
    def sqlite_path(self) -> Path:
        return self.data_dir / "rules.sqlite3"

    @property
    def jsonl_path(self) -> Path:
        return self.data_dir / "rule_chunks.jsonl"

    def ensure_dirs(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)


def load_config() -> Config:
    cfg = Config()
    cfg.ensure_dirs()
    return cfg
