from __future__ import annotations

import hashlib
import math
from typing import List

from .config import Config
from .models import RuleChunk


# Deterministic offline embedding
def _dev_embed(text: str, dim: int) -> List[float]:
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


def _openai_embed_batch(texts: List[str], cfg: Config) -> List[List[float]]:
    from openai import OpenAI  # type: ignore

    client = OpenAI(api_key=cfg.openai_api_key)
    resp = client.embeddings.create(
        model=cfg.embedding_model,
        input=texts,
        dimensions=cfg.embedding_dimensions,
    )
    return [d.embedding for d in sorted(resp.data, key=lambda d: d.index)]

def embed_chunks(chunks: List[RuleChunk], cfg: Config, batch_size: int = 64) -> List[RuleChunk]:
    """Attach an embedding to every chunk, in place. Returns the same list."""
    if not chunks:
        return chunks

    if cfg.use_openai:
        model_tag = f"{cfg.embedding_model}:{cfg.embedding_dimensions}"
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
    header = chunk.breadcrumb or ""
    return f"{header}\n{chunk.rule_text}".strip()
