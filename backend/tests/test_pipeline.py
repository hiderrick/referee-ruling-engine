"""End-to-end Phase 1 ingestion tests (stdlib unittest, zero third-party deps).

Runs the full pipeline against the structural fixture and asserts the
hierarchy, cleaning, chunking, embeddings, and storage all behave.
"""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

# Make the backend package importable when run directly.
BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from ingest.chunker import refine_chunks  # noqa: E402
from ingest.cleaner import clean_text, extract_keywords  # noqa: E402
from ingest.config import Config  # noqa: E402
from ingest.embeddings import embed_chunks  # noqa: E402
from ingest.fetcher import fetch_rulebook_html  # noqa: E402
from ingest.parser import parse_rulebook  # noqa: E402
from ingest.storage import store_chunks  # noqa: E402

FIXTURE = BACKEND / "fixtures" / "sample_rulebook.html"


def _cfg(tmp: Path) -> Config:
    cfg = Config()
    cfg.source_file = str(FIXTURE)
    cfg.data_dir = tmp
    cfg.dev_embedding_dim = 64
    cfg.ensure_dirs()
    return cfg


class TestCleaner(unittest.TestCase):
    def test_clean_collapses_ws_and_unicode(self):
        self.assertEqual(clean_text("  the\u2019 ball   \n\n\n rolls "), "the' ball\n\nrolls")

    def test_keywords_exclude_stopwords(self):
        kws = extract_keywords("The player commits a traveling violation")
        self.assertIn("traveling", kws)
        self.assertNotIn("the", kws)


class TestPipeline(unittest.TestCase):
    def setUp(self):
        import tempfile
        self._tmp = tempfile.TemporaryDirectory()
        self.cfg = _cfg(Path(self._tmp.name))

    def tearDown(self):
        self._tmp.cleanup()

    def test_fetch_from_local_file(self):
        html = fetch_rulebook_html(self.cfg)
        self.assertIn("Rule 10", html)

    def test_parse_hierarchy(self):
        chunks = parse_rulebook(fetch_rulebook_html(self.cfg), self.cfg)
        rules = {c.rule_number for c in chunks if c.rule_number}
        # Fixture covers rules 4, 10, 11, 12, 14.
        for r in ("4", "10", "11", "12", "14"):
            self.assertIn(r, rules)

        # Rule 10 traveling section should be captured with its title.
        r10 = [c for c in chunks if c.rule_number == "10"]
        self.assertTrue(any(c.rule_title and "Violations" in c.rule_title for c in r10))
        self.assertTrue(any(c.section == "XIII" for c in r10))

    def test_document_types_detected(self):
        chunks = parse_rulebook(fetch_rulebook_html(self.cfg), self.cfg)
        types = {c.document_type for c in chunks}
        for t in ("official_rule", "penalty", "exception", "comment"):
            self.assertIn(t, types)

    def test_penalty_has_penalty_field(self):
        chunks = parse_rulebook(fetch_rulebook_html(self.cfg), self.cfg)
        pens = [c for c in chunks if c.document_type == "penalty"]
        self.assertTrue(pens)
        self.assertTrue(all(c.penalty for c in pens))

    def test_source_urls_preserved(self):
        chunks = parse_rulebook(fetch_rulebook_html(self.cfg), self.cfg)
        # Deep-link anchors from element ids (e.g. rule-10).
        self.assertTrue(any(c.source_url.endswith("#rule-10") for c in chunks))

    def test_embeddings_attached_and_normalised(self):
        chunks = refine_chunks(parse_rulebook(fetch_rulebook_html(self.cfg), self.cfg))
        embed_chunks(chunks, self.cfg)
        self.assertTrue(all(c.embedding for c in chunks))
        self.assertTrue(all(len(c.embedding) == 64 for c in chunks))
        norm = sum(v * v for v in chunks[0].embedding) ** 0.5
        self.assertAlmostEqual(norm, 1.0, places=5)

    def test_full_pipeline_stores_sqlite_and_jsonl(self):
        chunks = refine_chunks(parse_rulebook(fetch_rulebook_html(self.cfg), self.cfg))
        embed_chunks(chunks, self.cfg)
        result = store_chunks(chunks, self.cfg)
        self.assertEqual(result["backend"], "sqlite")
        self.assertEqual(result["stored"], len(chunks))

        # JSONL round-trips.
        lines = self.cfg.jsonl_path.read_text().splitlines()
        self.assertEqual(len(lines), len(chunks))
        first = json.loads(lines[0])
        self.assertIn("chunk_id", first)
        self.assertIn("rule_text", first)

        # SQLite is populated + idempotent (re-store => same count).
        import sqlite3
        conn = sqlite3.connect(self.cfg.sqlite_path)
        n = conn.execute("SELECT COUNT(*) FROM rule_chunks").fetchone()[0]
        conn.close()
        self.assertEqual(n, len(chunks))

        store_chunks(chunks, self.cfg)  # re-run
        conn = sqlite3.connect(self.cfg.sqlite_path)
        n2 = conn.execute("SELECT COUNT(*) FROM rule_chunks").fetchone()[0]
        conn.close()
        self.assertEqual(n2, len(chunks))  # upsert, no duplicates


if __name__ == "__main__":
    unittest.main(verbosity=2)
