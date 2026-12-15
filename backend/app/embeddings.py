from __future__ import annotations

import hashlib
import math

# Per attempt. The SDK waits 10 minutes by default, so stalled calls could use up every worker thread.
OPENAI_TIMEOUT_SECONDS = 20


def dev_embed(text: str, dim: int) -> list[float]:
    """Deterministic offline embedding compatible with ingest.embeddings."""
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


def openai_embed(text: str, *, api_key: str, model: str, dimensions: int) -> list[float]:
    from openai import OpenAI  # type: ignore

    client = OpenAI(api_key=api_key)
    resp = client.embeddings.create(
        model=model,
        input=[text],
        dimensions=dimensions,
        timeout=OPENAI_TIMEOUT_SECONDS,
    )
    return resp.data[0].embedding


def cosine_similarity(left: list[float], right: list[float]) -> float:
    if not left or not right or len(left) != len(right):
        return 0.0
    denom = math.sqrt(sum(v * v for v in left)) * math.sqrt(sum(v * v for v in right))
    if denom == 0:
        return 0.0
    return sum(a * b for a, b in zip(left, right)) / denom
