"""Structure-preserving chunk refinement.

The parser already emits chunks at the rulebook's own structural boundaries.
This module only performs *secondary* refinement:

  * Very long chunks are split at paragraph boundaries (never mid-sentence),
    carrying all metadata forward and tagging a ``part`` in the subsection so
    citations stay precise.
  * Empty / trivially short fragments are dropped.

No fixed-size windowing is applied to reasonably-sized structural units.
"""
from __future__ import annotations

from typing import List

from .models import RuleChunk

# Soft ceiling (characters). Chunks larger than this are split at paragraphs.
MAX_CHARS = 1800
MIN_CHARS = 3


def _split_paragraphs(text: str) -> List[str]:
    paras = [p.strip() for p in text.split("\n\n")]
    return [p for p in paras if p]


def _pack(paras: List[str], limit: int) -> List[str]:
    """Greedily pack paragraphs into <= limit-sized groups (no para split)."""
    groups: List[str] = []
    cur: List[str] = []
    size = 0
    for p in paras:
        plen = len(p) + 2
        if cur and size + plen > limit:
            groups.append("\n\n".join(cur))
            cur, size = [], 0
        cur.append(p)
        size += plen
    if cur:
        groups.append("\n\n".join(cur))
    return groups


def refine_chunks(chunks: List[RuleChunk]) -> List[RuleChunk]:
    out: List[RuleChunk] = []
    for c in chunks:
        text = (c.rule_text or "").strip()
        if len(text) < MIN_CHARS:
            continue
        if len(text) <= MAX_CHARS:
            out.append(c)
            continue

        parts = _pack(_split_paragraphs(text), MAX_CHARS)
        if len(parts) <= 1:
            out.append(c)
            continue

        for i, part in enumerate(parts, start=1):
            sub = c.subsection
            sub_label = f"{sub} (part {i})" if sub else f"part {i}"
            out.append(
                RuleChunk(
                    chunk_id=RuleChunk.make_id(
                        c.rule_number or "", c.section or "",
                        sub_label, c.document_type, part[:80]
                    ),
                    document_type=c.document_type,
                    season=c.season,
                    rule_number=c.rule_number,
                    rule_title=c.rule_title,
                    section=c.section,
                    subsection=sub_label,
                    rule_text=part,
                    penalty=c.penalty if c.document_type == "penalty" else None,
                    source_url=c.source_url,
                    breadcrumb=c.breadcrumb,
                    keywords=c.keywords,
                )
            )
    return out
