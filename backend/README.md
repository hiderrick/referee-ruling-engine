# Scott Foster NBA Rule RAG - Backend

Phase 1 of the MVP: **Rulebook Ingestion**. Turns the official NBA rulebook
into clean, structured, embedded, queryable rule chunks.

Source of truth: <https://official.nba.com/rulebook/>

## What Phase 1 does

```
fetch -> parse hierarchy -> clean text -> chunk (structure-preserving) -> embed -> store
```

Every checklist item from `MVP.md` Phase 1 is covered:

| MVP.md Phase 1 task            | Where                              |
|--------------------------------|------------------------------------|
| Collect the official rulebook  | `ingest/fetcher.py`                |
| Parse its rule hierarchy       | `ingest/parser.py`                 |
| Clean the text                 | `ingest/cleaner.py`                |
| Preserve source URLs           | `parser.py` (deep-link anchors)    |
| Store structured rule chunks   | `ingest/storage.py`, `sql/`        |
| Generate embeddings            | `ingest/embeddings.py`             |

Each stored chunk carries the full `MVP.md` metadata schema: `season`,
`rule_number`, `rule_title`, `section`, `subsection`, `rule_text`, `penalty`,
`source_url`, `document_type`, plus `breadcrumb`, `keywords`, and the
`embedding` (+ `embedding_model`). Chunk boundaries follow the rulebook's own
structure (rules, sections, definitions, penalties, exceptions, comments) --
never arbitrary fixed-size windows.

## Offline-first, production-ready

The pipeline runs with **only the Python standard library** so it works with
zero network and zero installs. It transparently upgrades to the production
stack when configured -- no code changes:

| Concern      | Offline default (now)             | Production (set env var)            |
|--------------|-----------------------------------|-------------------------------------|
| Fetch        | local file / cache (`urllib`)     | live HTTP GET of the rulebook       |
| HTML parse   | stdlib `html.parser`              | `beautifulsoup4` (auto-detected)    |
| Embeddings   | deterministic `dev-hash-<dim>`    | OpenAI (`OPENAI_API_KEY`)           |
| Storage      | SQLite + JSONL                    | Postgres + pgvector (`DATABASE_URL`)|

> The `dev-hash` embedding is deterministic and dependency-free so the whole
> pipeline is testable offline. It is **not** semantically meaningful and is
> clearly tagged (`embedding_model = "dev-hash-256"`) so it can never be
> mistaken for production vectors.

## Quickstart (offline, no installs)

```bash
cd backend

# Run against the bundled structural fixture:
python3 -m ingest.pipeline run --source fixtures/sample_rulebook.html

# Summarise what was ingested:
python3 -m ingest.pipeline stats

# Tests:
python3 -m unittest tests.test_pipeline -v
```

Artifacts land in `backend/data/` (gitignored): `rules.sqlite3` +
`rule_chunks.jsonl`.

## Ingesting the real rulebook

This requires outbound network access to `official.nba.com`.

```bash
# Option A: fetch live
python3 -m ingest.pipeline run

# Option B: save the page yourself, then parse the local file
python3 -m ingest.pipeline run --source /path/to/rulebook.html
```

> NOTE: The environment this was built in had **no outbound network** (DNS
> failed for all hosts, including pypi), so the live NBA fetch could not be
> executed here. The fetcher + parser are ready; run one of the commands above
> from a networked machine to ingest the authoritative text. The bundled
> `fixtures/sample_rulebook.html` mirrors the real rulebook's structure (real
> rule numbers/titles, sample body text) purely to validate the pipeline.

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

## Layout

```
backend/
  ingest/
    config.py      env-driven config + backend selection
    models.py      RuleChunk dataclass (mirrors MVP.md schema)
    fetcher.py     download / cache / local-file source
    parser.py      HTML -> rule hierarchy (bs4 or stdlib)
    cleaner.py     text normalisation + keyword extraction
    chunker.py     structure-preserving refinement
    embeddings.py  OpenAI + deterministic dev fallback
    storage.py     Postgres/pgvector + SQLite/JSONL
    pipeline.py    orchestrator + CLI (run/fetch/stats)
  sql/001_schema.sql
  fixtures/sample_rulebook.html
  tests/test_pipeline.py
```

## Next (Phase 2)

Hybrid retrieval: pgvector similarity + Postgres full-text search, combined
and reranked, returning source metadata per hit. The `fts` column and
`keywords[]` are already in the schema for this.
