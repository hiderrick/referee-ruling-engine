"""Structured data models for rulebook chunks.

Uses stdlib dataclasses so the ingestion pipeline runs with zero third-party
dependencies. The field names deliberately mirror the metadata schema defined
in MVP.md so a Pydantic API layer (Phase 3) can adopt them 1:1.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field
from typing import List, Optional


@dataclass
class RuleChunk:
    """A single structure-preserving chunk of the NBA rulebook.

    A chunk is the smallest independently-retrievable unit: an individual
    rule, section, subsection, definition, penalty, exception, or official
    comment -- never an arbitrary fixed-size slice.
    """

    # --- Identity ---
    chunk_id: str                      # stable hash id (content-addressed)
    document_type: str                 # official_rule | definition | penalty | ...

    # --- Hierarchy / metadata (mirrors MVP.md schema) ---
    season: str
    rule_number: Optional[str]         # e.g. "10"
    rule_title: Optional[str]          # e.g. "Violations and Penalties"
    section: Optional[str]             # e.g. "Section XIII"
    subsection: Optional[str]          # e.g. "Traveling"

    # --- Content ---
    rule_text: str                     # cleaned authoritative text
    penalty: Optional[str] = None      # associated penalty, if any

    # --- Provenance ---
    source_url: str = ""
    breadcrumb: str = ""               # human-readable path, e.g. "Rule 10 > Section XIII"

    # --- Retrieval helpers ---
    keywords: List[str] = field(default_factory=list)
    embedding: Optional[List[float]] = None
    embedding_model: Optional[str] = None

    @staticmethod
    def make_id(*parts: str) -> str:
        """Content-addressed, stable id from the hierarchy + text."""
        joined = "\u241f".join(p or "" for p in parts)
        return hashlib.sha1(joined.encode("utf-8")).hexdigest()[:16]

    def to_dict(self) -> dict:
        return asdict(self)

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False)

    @classmethod
    def from_dict(cls, d: dict) -> "RuleChunk":
        return cls(**d)
