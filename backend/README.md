# Scott Foster NBA Rule RAG - Backend

Backend for the text-only NBA Rule RAG MVP. It ingests the official NBA
rulebook, retrieves relevant rule chunks with hybrid search, and returns a
structured citation-backed ruling.

Source of truth: the official NBA rulebook text captured in repo-level
`rulebook/*.md`, with official NBA source URLs preserved in chunk metadata.

## What the backend does

```
load sources -> parse hierarchy -> clean text -> chunk -> embed -> store
question -> embed -> hybrid retrieve -> grounded ruling -> structured response
```

MVP backend coverage:

| MVP task                  | Where                              |
|---------------------------|------------------------------------|
| Rulebook ingestion        | `ingest/`                          |
| Structured storage        | `ingest/storage.py`, `sql/`        |
| Hybrid retrieval          | `app/retrieval.py`                 |
| Grounded ruling generation| `app/ruling.py`                    |
| API response schema       | `app/schemas.py`                   |
| FastAPI endpoints         | `app/main.py`                      |

Each stored chunk carries the full `MVP.md` metadata schema: `season`,
`rule_number`, `rule_title`, `section`, `subsection`, `rule_text`, `penalty`,
`source_url`, `document_type`, plus `breadcrumb`, `keywords`, and the
`embedding` (+ `embedding_model`). Chunk boundaries follow the rulebook's own
structure (rules, sections, definitions, penalties, exceptions, comments) --
never arbitrary fixed-size windows.

## Runtime stores: local vs Railway

The backend chooses its rule store from environment configuration:

- `DATABASE_URL` set: production path, reads Railway/Postgres + pgvector.
- `DATABASE_URL` absent: local/offline path, reads `backend/data/rules.sqlite3`
  or `backend/data/rule_chunks.jsonl`.

Railway production should provide `DATABASE_URL`, `OPENAI_API_KEY`,
`EMBEDDING_MODEL`, `EMBEDDING_DIMENSIONS`, and `RULING_API_INTERNAL_SECRET`.
The internal secret must exactly match the frontend service. If `DATABASE_URL` is present
without OpenAI config, `/health` reports the configuration error and ruling
requests return 503 instead of silently using local data.

The ingestion pipeline still runs offline with deterministic dev embeddings,
but production Postgres ingestion requires real OpenAI embeddings.

> The `dev-hash` embedding is deterministic and dependency-free so the whole
> pipeline is testable offline. It is **not** semantically meaningful and is
> clearly tagged (`embedding_model = "dev-hash-256"`) so it can never be
> mistaken for production vectors.

## Quickstart (offline, no installs)

```bash
cd backend

# Run against ../rulebook/*.md:
python3 -m ingest.pipeline run

# Summarise what was ingested:
python3 -m ingest.pipeline stats

# Tests:
python3 -m unittest tests.test_pipeline -v
```

Artifacts land in `backend/data/`: `rules.sqlite3` +
`rule_chunks.jsonl`.

## Source options

By default, the pipeline ingests repo-level `rulebook/*.md`:

```bash
cd backend
python3 -m ingest.pipeline run
```

You can point it at another local directory or a single local source file:

```bash
python3 -m ingest.pipeline run --source-dir /path/to/rulebook-md
python3 -m ingest.pipeline run --source /path/to/rule.md
python3 -m ingest.pipeline run --source /path/to/rulebook.html
```

If no local source directory is available, the loader can still fall back to
the configured `NBA_RULEBOOK_URL` HTML/cache path.

## Production install & config

```bash
uv venv
uv pip install -e . \
  --index-url https://pypi.ci.artifacts.walmart.com/artifactory/api/pypi/external-pypi/simple \
  --allow-insecure-host pypi.ci.artifacts.walmart.com

cp .env.example .env      # then set OPENAI_API_KEY and/or DATABASE_URL
```

Postgres schema (pgvector, HNSW cosine index, generated tsvector for
full-text search) lives in `sql/001_schema.sql` and is applied automatically
on the first Postgres run.

Local pgvector example:

```bash
docker run --name nba-rules-pgvector \
  -e POSTGRES_USER=admin \
  -e POSTGRES_PASSWORD=admin \
  -e POSTGRES_DB=nba_rules \
  -p 5433:5432 \
  -d pgvector/pgvector:pg16

DATABASE_URL=postgresql://admin:admin@localhost:5433/nba_rules \
OPENAI_API_KEY=sk-... \
EMBEDDING_MODEL=text-embedding-3-large \
EMBEDDING_DIMENSIONS=3072 \
python3 -m ingest.pipeline run
```

`text-embedding-3-large` at 3072 dimensions is supported for exact pgvector
similarity search. pgvector HNSW indexes support at most 2000 dimensions, so
the ingestion code skips the HNSW index for 3072-dimensional vectors. Use
1536 dimensions if you want an HNSW index for this MVP.

## API

```http
POST /api/v1/rulings
GET /api/v1/rules/{rule_id}
GET /health
```

`POST /api/v1/rulings` returns the MVP schema from `MVP.md`, including
`confidence` and official citations for supported rulings.

The request accepts `review_mode: "standard" | "enhanced"`. Enhanced mode uses
the same configured ruling model for a third, independent evidence-verification
pass. When `RULING_API_INTERNAL_SECRET` is configured, callers must send it in
the `x-ruling-api-key` header; production should always configure this so all
metered requests pass through the frontend quota gateway.

## Layout

```
backend/
  app/
    main.py        FastAPI app + endpoints
    retrieval.py   local/Postgres stores + hybrid retrieval
    ruling.py      grounded LLM generation + validation/fallback
    schemas.py     API models
  ingest/
    config.py      env-driven config + backend selection
    models.py      RuleChunk dataclass (mirrors MVP.md schema)
    fetcher.py     local Markdown/HTML directory, local file, cache, network fallback
    parser.py      Markdown/HTML -> rule hierarchy
    cleaner.py     text normalisation + keyword extraction
    chunker.py     structure-preserving refinement
    embeddings.py  OpenAI + deterministic dev fallback
    storage.py     Postgres/pgvector + SQLite/JSONL
    pipeline.py    orchestrator + CLI (run/fetch/stats)
  sql/001_schema.sql
  tests/test_pipeline.py
  tests/test_app_mvp.py
```
