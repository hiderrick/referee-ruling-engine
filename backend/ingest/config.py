from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_DIR = BACKEND_DIR.parent
DATA_DIR = BACKEND_DIR / "data"
FIXTURES_DIR = BACKEND_DIR / "fixtures"
RULEBOOK_DIR = REPO_DIR / "rulebook"

RULEBOOK_URL = "https://official.nba.com/rulebook/"


def _load_dotenv(path: Path) -> None:
    if not path.exists():
        return
    for raw_line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


_load_dotenv(BACKEND_DIR / ".env")


def _env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass
class Config:
    rulebook_url: str = field(default_factory=lambda: os.getenv("NBA_RULEBOOK_URL", RULEBOOK_URL))
    season: str = field(default_factory=lambda: os.getenv("NBA_SEASON", "2025-26"))
    source_dir: str = field(default_factory=lambda: os.getenv("NBA_RULEBOOK_DIR", str(RULEBOOK_DIR)))
    source_file: str = field(default_factory=lambda: os.getenv("NBA_SOURCE_FILE", ""))

    # --- Storage ---
    data_dir: Path = field(default_factory=lambda: DATA_DIR)
    postgres_dsn: str = field(default_factory=lambda: os.getenv("DATABASE_URL", ""))

    # --- Embeddings ---
    openai_api_key: str = field(default_factory=lambda: os.getenv("OPENAI_API_KEY", ""))
    embedding_model: str = field(default_factory=lambda: os.getenv("EMBEDDING_MODEL", "text-embedding-3-small"))
    embedding_dimensions: int = field(
        default_factory=lambda: int(
            os.getenv("EMBEDDING_DIMENSIONS")
            or os.getenv("OPENAI_EMBEDDING_DIMENSIONS")
            or os.getenv("DEV_EMBEDDING_DIM")
            or "1536"
        )
    )

    dev_embedding_dim: int = field(default_factory=lambda: int(os.getenv("DEV_EMBEDDING_DIM", "256")))

    # --- Behaviour ---
    cache: bool = field(default_factory=lambda: _env_bool("NBA_CACHE", True))
    request_timeout: int = field(default_factory=lambda: int(os.getenv("NBA_HTTP_TIMEOUT", "30")))
    user_agent: str = field(
        default_factory=lambda: os.getenv(
            "NBA_USER_AGENT",
            "ScottFosterNBARAG/0.1 (Phase1 ingestion; contact: eng@localhost)",
        )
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
