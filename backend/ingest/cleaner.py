"""Text cleaning / normalisation utilities.

Pure stdlib. Keeps the authoritative rule wording intact while removing
markup noise, collapsing whitespace, and normalising unicode punctuation so
downstream embedding + full-text search behave consistently.
"""
from __future__ import annotations

import re
import unicodedata
from typing import List

# Common "stopword-ish" tokens we do NOT want as keywords.
_KW_STOP = {
    "the", "a", "an", "of", "to", "in", "on", "or", "and", "is", "are", "be",
    "by", "as", "at", "it", "if", "for", "any", "may", "not", "with", "that",
    "this", "which", "when", "shall", "who", "his", "her", "their", "from",
}

# Basketball terms worth boosting into the keyword set when present.
_DOMAIN_TERMS = {
    "traveling", "travel", "dribble", "double-dribble", "pivot", "gather",
    "goaltending", "basket", "interference", "charge", "charging", "block",
    "blocking", "foul", "flagrant", "technical", "backcourt", "out-of-bounds",
    "shot", "clock", "restricted", "area", "three-second", "guarding",
    "possession", "violation", "penalty", "rebound", "screen", "free", "throw",
}

_WS_RE = re.compile(r"[ \t\x0b\x0c\r]+")
_MULTINL_RE = re.compile(r"\n{3,}")
_WORD_RE = re.compile(r"[A-Za-z][A-Za-z\-']+")


def normalize_unicode(text: str) -> str:
    """Normalise unicode and replace fancy punctuation with ASCII."""
    text = unicodedata.normalize("NFKC", text)
    replacements = {
        "\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"',
        "\u2013": "-", "\u2014": "-", "\u2026": "...", "\u00a0": " ",
        "\u2022": "-",
    }
    for bad, good in replacements.items():
        text = text.replace(bad, good)
    return text


def clean_text(text: str) -> str:
    """Collapse whitespace and tidy a rule text block without losing content."""
    if not text:
        return ""
    text = normalize_unicode(text)
    # Normalise each line but KEEP blank lines so paragraph breaks survive.
    lines = [_WS_RE.sub(" ", ln).strip() for ln in text.splitlines()]
    text = "\n".join(lines)
    text = _MULTINL_RE.sub("\n\n", text)  # collapse 3+ newlines to a break
    return text.strip()


def extract_keywords(text: str, limit: int = 20) -> List[str]:
    """Extract a small, deterministic keyword set for hybrid retrieval."""
    if not text:
        return []
    seen: dict = {}
    for m in _WORD_RE.finditer(text.lower()):
        w = m.group(0)
        if len(w) < 3 or w in _KW_STOP:
            continue
        # Domain terms get counted with extra weight.
        seen[w] = seen.get(w, 0) + (2 if w in _DOMAIN_TERMS else 1)
    ranked = sorted(seen.items(), key=lambda kv: (-kv[1], kv[0]))
    return [w for w, _ in ranked[:limit]]
