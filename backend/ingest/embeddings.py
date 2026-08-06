"""Embedding generation.

Two backends, selected automatically:

  * OpenAI  -- used when ``OPENAI_API_KEY`` is set and the ``openai`` package
    is importable. Produces real ``text-embedding-3-*`` vectors.
  * Dev fallback -- a deterministic, dependency-free hashed bag-of-words
    embedding. NOT semantically meaningful, but stable and good enough to
    exercise the full pipeline (chunk -> vector -> store) offline. Clearly
    flagged via ``embedding_model = "dev-hash-<dim>"`` so it is never mistaken
    for production data.

The fallback lets Phase 1 run and be tested with zero network / zero deps,
while the exact same call site upgrades to OpenAI in production.
"""
from __future__ import annotations

import hashlib
import math
from typing import List

from .config import Config
from .models import RuleChunk


# ----------------------------------------------------------------------------
# Deterministic offline embedding
# ----------------------------------------------------------------------------
def _dev_embed(text: str, dim: int) -> List[float]:
    """Hashed bag-of-words -> L2-normalised vector. Deterministic, stdlib-only."""
    vec = [0.0] * dim
    for token in text.lower().split():
        h = hashlib.md5(token.encode("utf-8")).digest()
        idx = int.from_bytes(h[:4], "big") % dim
        sign = 1.0 if h[4] & 1 else -1.0
        vec[idx] += sign
    norm = math.sqrt(sum(v * v for v in vec))
    if norm > 0:
        vec = [v / norm for v in vec]
    return vec


# ----------------------------------------------------------------------------
# OpenAI embedding
# ----------------------------------------------------------------------------
def _openai_embed_batch(texts: List[str], cfg: Config) -> List[List[float]]:
    from openai import OpenAI  # type: ignore

    client = OpenAI(api_key=cfg.openai_api_key)
    resp = client.embeddings.create(model=cfg.embedding_model, input=texts)
    # Preserve request order.
    return [d.embedding for d in sorted(resp.data, key=lambda d: d.index)]


# ----------------------------------------------------------------------------
# Public API
# ----------------------------------------------------------------------------
def embed_chunks(chunks: List[RuleChunk], cfg: Config, batch_size: int = 64) -> List[RuleChunk]:
    """Attach an embedding to every chunk, in place. Returns the same list."""
    if not chunks:
        return chunks

    if cfg.use_openai:
        model_tag = cfg.embedding_model
        texts = [_embedding_input(c) for c in chunks]
        vectors: List[List[float]] = []
        for i in range(0, len(texts), batch_size):
            vectors.extend(_openai_embed_batch(texts[i:i + batch_size], cfg))
    else:
        model_tag = f"dev-hash-{cfg.dev_embedding_dim}"
        vectors = [_dev_embed(_embedding_input(c), cfg.dev_embedding_dim) for c in chunks]

    for c, v in zip(chunks, vectors):
        c.embedding = v
        c.embedding_model = model_tag
    return chunks


def _embedding_input(chunk: RuleChunk) -> str:
    """Prefix the hierarchy so embeddings capture rule/section context."""
    header = chunk.breadcrumb or ""
    return f"{header}\n{chunk.rule_text}".strip()
