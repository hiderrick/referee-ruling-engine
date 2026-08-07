from __future__ import annotations

import argparse
import sys
from collections import Counter
from typing import List

from .chunker import refine_chunks
from .config import Config, load_config
from .embeddings import embed_chunks
from .fetcher import FetchError, fetch_rulebook_sources
from .models import RuleChunk
from .parser import parse_rulebook_sources


def _log(msg: str) -> None:
    print(msg, flush=True)


def ingest(cfg: Config) -> List[RuleChunk]:
    """Run the full ingestion pipeline and return the stored chunks."""
    if cfg.source_file:
        source_label = "file:" + cfg.source_file
    elif cfg.source_dir:
        source_label = "dir:" + cfg.source_dir
    else:
        source_label = cfg.rulebook_url
    _log(f"[1/6] Loading rulebook sources  (source={source_label})")
    sources = fetch_rulebook_sources(cfg)
    total_bytes = sum(len(s.text.encode("utf-8")) for s in sources)
    source_types = sorted({s.source_type for s in sources})
    _log(f"      got {len(sources)} document(s), {total_bytes:,} bytes, types={source_types}")

    _log("[2/6] Parsing rule hierarchy + [3/6] cleaning text")
    chunks = parse_rulebook_sources(sources, cfg)
    _log(f"      parsed {len(chunks)} structural chunks")

    _log("[4/6] Refining chunks (structure-preserving)")
    chunks = refine_chunks(chunks)
    _log(f"      {len(chunks)} chunks after refinement")

    backend = "OpenAI" if cfg.use_openai else f"dev-hash-{cfg.dev_embedding_dim}"
    _log(f"[5/6] Generating embeddings via {backend}")
    chunks = embed_chunks(chunks, cfg)

    from .storage import store_chunks  # local import keeps optional deps lazy
    _log("[6/6] Storing chunks")
    result = store_chunks(chunks, cfg)
    _log(f"      stored {result['stored']} chunks -> {result['backend']} ({result['location']})")
    _log(f"      JSONL export -> {result['jsonl']}")
    return chunks


def _cmd_run(args: argparse.Namespace) -> int:
    cfg = load_config()
    if args.source:
        cfg.source_file = args.source
    if args.source_dir:
        cfg.source_dir = args.source_dir
    try:
        chunks = ingest(cfg)
    except FetchError as exc:
        _log(f"\nFETCH FAILED: {exc}")
        return 2
    _summary(chunks)
    return 0


def _cmd_fetch(args: argparse.Namespace) -> int:
    cfg = load_config()
    if args.source:
        cfg.source_file = args.source
    if args.source_dir:
        cfg.source_dir = args.source_dir
    try:
        sources = fetch_rulebook_sources(cfg)
    except FetchError as exc:
        _log(f"FETCH FAILED: {exc}")
        return 2
    total_bytes = sum(len(s.text.encode("utf-8")) for s in sources)
    _log(f"Read {len(sources)} source document(s), {total_bytes:,} bytes")
    for source in sources[:20]:
        _log(f"  {source.source_type:8s} {source.name}")
    if len(sources) > 20:
        _log(f"  ... {len(sources) - 20} more")
    return 0


def _cmd_stats(_args: argparse.Namespace) -> int:
    cfg = load_config()
    if not cfg.jsonl_path.exists():
        _log("No ingested data found. Run: python -m ingest.pipeline run")
        return 1
    chunks = [RuleChunk.from_dict(__import__("json").loads(l)) for l in cfg.jsonl_path.read_text().splitlines() if l.strip()]
    _summary(chunks)
    return 0


def _summary(chunks: List[RuleChunk]) -> None:
    by_type = Counter(c.document_type for c in chunks)
    by_rule = Counter(c.rule_number for c in chunks if c.rule_number)
    embedded = sum(1 for c in chunks if c.embedding)
    _log("\n===== INGESTION SUMMARY =====")
    _log(f"total chunks     : {len(chunks)}")
    _log(f"with embeddings  : {embedded}")
    _log(f"by document_type : {dict(by_type)}")
    _log(f"rules covered    : {sorted(by_rule, key=lambda r: int(r) if r.isdigit() else 999)}")
    if chunks:
        c = chunks[0]
        _log("\nsample chunk:")
        _log(f"  id        : {c.chunk_id}")
        _log(f"  breadcrumb: {c.breadcrumb}")
        _log(f"  type      : {c.document_type}")
        _log(f"  source    : {c.source_url}")
        _log(f"  dims      : {len(c.embedding) if c.embedding else 0} ({c.embedding_model})")
        _log(f"  text      : {c.rule_text[:140]}...")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="nba-ingest", description="NBA rulebook Phase 1 ingestion")
    sub = p.add_subparsers(dest="cmd", required=True)

    pr = sub.add_parser("run", help="run the full ingestion pipeline")
    pr.add_argument("--source", help="local .md/.html file to parse instead of the default source dir")
    pr.add_argument("--source-dir", help="directory of local .md/.html source files")
    pr.set_defaults(func=_cmd_run)

    pf = sub.add_parser("fetch", help="download + cache the rulebook HTML only")
    pf.add_argument("--source", help="local .md/.html file (validated + read)")
    pf.add_argument("--source-dir", help="directory of local .md/.html source files")
    pf.set_defaults(func=_cmd_fetch)

    ps = sub.add_parser("stats", help="summarise previously ingested chunks")
    ps.set_defaults(func=_cmd_stats)
    return p


def main(argv: List[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
