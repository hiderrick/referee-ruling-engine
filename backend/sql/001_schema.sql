-- Phase 1 storage schema for the Scott Foster NBA Rule RAG.
-- Target: PostgreSQL with the pgvector extension.
--
-- Embedding dimension defaults to 1536 (OpenAI text-embedding-3-small).
-- If you switch embedding models, update the vector(N) dimension AND
-- re-ingest, since dimensions must match.

CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS rule_chunks (
    chunk_id        TEXT PRIMARY KEY,
    document_type   TEXT NOT NULL,          -- official_rule | penalty | exception | comment | definition
    season          TEXT,
    rule_number     TEXT,
    rule_title      TEXT,
    section         TEXT,
    subsection      TEXT,
    rule_text       TEXT NOT NULL,
    penalty         TEXT,
    source_url      TEXT,
    breadcrumb      TEXT,
    keywords        TEXT[],                 -- for keyword filtering
    embedding       vector(1536),
    embedding_model TEXT,
    -- Generated full-text search vector over the authoritative text.
    fts             tsvector GENERATED ALWAYS AS (
                        to_tsvector('english',
                            coalesce(rule_title,'') || ' ' ||
                            coalesce(subsection,'') || ' ' ||
                            coalesce(rule_text,''))
                    ) STORED
);

-- Vector similarity index (cosine). ivfflat requires ANALYZE + list tuning;
-- hnsw (pgvector >= 0.5) is a good default for read-heavy RAG.
CREATE INDEX IF NOT EXISTS idx_rule_chunks_embedding
    ON rule_chunks USING hnsw (embedding vector_cosine_ops);

-- Full-text search index.
CREATE INDEX IF NOT EXISTS idx_rule_chunks_fts
    ON rule_chunks USING gin (fts);

-- Metadata filters.
CREATE INDEX IF NOT EXISTS idx_rule_chunks_rule ON rule_chunks (rule_number);
CREATE INDEX IF NOT EXISTS idx_rule_chunks_doctype ON rule_chunks (document_type);
CREATE INDEX IF NOT EXISTS idx_rule_chunks_keywords ON rule_chunks USING gin (keywords);
