from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path
from typing import List

from .config import Config
from .models import RuleChunk

_SQLITE_DDL = """
CREATE TABLE IF NOT EXISTS rule_chunks (
    chunk_id        TEXT PRIMARY KEY,
    document_type   TEXT NOT NULL,
    season          TEXT,
    rule_number     TEXT,
    rule_title      TEXT,
    section         TEXT,
    subsection      TEXT,
    rule_text       TEXT NOT NULL,
    penalty         TEXT,
    source_url      TEXT,
    breadcrumb      TEXT,
    keywords        TEXT,        -- JSON array
    embedding       TEXT,        -- JSON array of floats
    embedding_model TEXT
);
CREATE INDEX IF NOT EXISTS idx_rule_chunks_rule ON rule_chunks(rule_number);
CREATE INDEX IF NOT EXISTS idx_rule_chunks_doctype ON rule_chunks(document_type);
"""


# ----------------------------------------------------------------------------
# JSONL
# ----------------------------------------------------------------------------
def write_jsonl(chunks: List[RuleChunk], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        for c in chunks:
            fh.write(c.to_json() + "\n")


# ----------------------------------------------------------------------------
# SQLite
# ----------------------------------------------------------------------------
def _store_sqlite(chunks: List[RuleChunk], cfg: Config) -> int:
    conn = sqlite3.connect(cfg.sqlite_path)
    try:
        conn.executescript(_SQLITE_DDL)
        conn.execute("DELETE FROM rule_chunks")
        rows = [
            (
                c.chunk_id, c.document_type, c.season, c.rule_number,
                c.rule_title, c.section, c.subsection, c.rule_text, c.penalty,
                c.source_url, c.breadcrumb, json.dumps(c.keywords),
                json.dumps(c.embedding) if c.embedding is not None else None,
                c.embedding_model,
            )
            for c in chunks
        ]
        conn.executemany(
            """
            INSERT INTO rule_chunks (
                chunk_id, document_type, season, rule_number, rule_title,
                section, subsection, rule_text, penalty, source_url,
                breadcrumb, keywords, embedding, embedding_model
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            ON CONFLICT(chunk_id) DO UPDATE SET
                document_type=excluded.document_type,
                season=excluded.season,
                rule_number=excluded.rule_number,
                rule_title=excluded.rule_title,
                section=excluded.section,
                subsection=excluded.subsection,
                rule_text=excluded.rule_text,
                penalty=excluded.penalty,
                source_url=excluded.source_url,
                breadcrumb=excluded.breadcrumb,
                keywords=excluded.keywords,
                embedding=excluded.embedding,
                embedding_model=excluded.embedding_model
            """,
            rows,
        )
        conn.commit()
        return len(rows)
    finally:
        conn.close()


# ----------------------------------------------------------------------------
# Postgres + pgvector
# ----------------------------------------------------------------------------
def _store_postgres(chunks: List[RuleChunk], cfg: Config) -> int:
    import psycopg  # type: ignore

    if not cfg.use_openai:
        raise RuntimeError("Postgres/pgvector ingestion requires OPENAI_API_KEY; refusing to store dev-hash vectors.")
    _validate_embedding_dimensions(chunks, cfg.embedding_dimensions)

    schema_sql = _postgres_schema_sql(cfg.embedding_dimensions)
    with psycopg.connect(cfg.postgres_dsn) as conn:
        with conn.cursor() as cur:
            cur.execute(schema_sql)
            cur.execute("DELETE FROM rule_chunks")
            for c in chunks:
                cur.execute(
                    """
                    INSERT INTO rule_chunks (
                        chunk_id, document_type, season, rule_number, rule_title,
                        section, subsection, rule_text, penalty, source_url,
                        breadcrumb, keywords, embedding, embedding_model
                    ) VALUES (
                        %(chunk_id)s, %(document_type)s, %(season)s, %(rule_number)s,
                        %(rule_title)s, %(section)s, %(subsection)s, %(rule_text)s,
                        %(penalty)s, %(source_url)s, %(breadcrumb)s, %(keywords)s,
                        %(embedding)s::vector, %(embedding_model)s
                    )
                    ON CONFLICT (chunk_id) DO UPDATE SET
                        document_type = EXCLUDED.document_type,
                        season = EXCLUDED.season,
                        rule_number = EXCLUDED.rule_number,
                        rule_title = EXCLUDED.rule_title,
                        section = EXCLUDED.section,
                        subsection = EXCLUDED.subsection,
                        rule_text = EXCLUDED.rule_text,
                        penalty = EXCLUDED.penalty,
                        source_url = EXCLUDED.source_url,
                        breadcrumb = EXCLUDED.breadcrumb,
                        keywords = EXCLUDED.keywords,
                        embedding = EXCLUDED.embedding,
                        embedding_model = EXCLUDED.embedding_model
                    """,
                    {
                        **c.to_dict(),
                        "keywords": c.keywords,
                        "embedding": _vector_literal(c.embedding or []),
                    },
                )
        conn.commit()
    return len(chunks)


def _validate_embedding_dimensions(chunks: List[RuleChunk], expected_dim: int) -> None:
    for c in chunks:
        actual_dim = len(c.embedding or [])
        if actual_dim != expected_dim:
            raise ValueError(
                f"Chunk {c.chunk_id} has embedding dimension {actual_dim}, "
                f"expected {expected_dim}. Re-ingest with matching EMBEDDING_DIMENSIONS."
            )


def _vector_literal(vector: List[float]) -> str:
    return "[" + ",".join(f"{v:.12g}" for v in vector) + "]"


def _postgres_schema_sql(embedding_dimensions: int) -> str:
    schema_sql = (
        (Path(__file__).resolve().parents[1] / "sql" / "001_schema.sql")
        .read_text()
        .replace("vector(1536)", f"vector({embedding_dimensions})")
    )
    if embedding_dimensions > 2000:
        schema_sql = re.sub(
            r"-- Vector similarity index.*?ON rule_chunks USING hnsw \(embedding vector_cosine_ops\);\n\n",
            (
                "-- Vector similarity index skipped because pgvector HNSW indexes "
                "support at most 2000 vector dimensions.\n"
                "-- For 3072-dimensional embeddings, this MVP uses exact scan; "
                "use 1536 dimensions or halfvec for indexed search.\n\n"
            ),
            schema_sql,
            flags=re.DOTALL,
        )
    return schema_sql


# ----------------------------------------------------------------------------
# Public API
# ----------------------------------------------------------------------------
def store_chunks(chunks: List[RuleChunk], cfg: Config) -> dict:
    """Persist chunks. Always writes JSONL; DB target chosen from config."""
    cfg.ensure_dirs()
    write_jsonl(chunks, cfg.jsonl_path)

    if cfg.use_postgres:
        count = _store_postgres(chunks, cfg)
        backend = "postgres+pgvector"
        location = cfg.postgres_dsn.split("@")[-1]
    else:
        count = _store_sqlite(chunks, cfg)
        backend = "sqlite"
        location = str(cfg.sqlite_path)

    return {
        "backend": backend,
        "location": location,
        "jsonl": str(cfg.jsonl_path),
        "stored": count,
    }
