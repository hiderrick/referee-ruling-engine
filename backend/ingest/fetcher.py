from __future__ import annotations

import urllib.error
import urllib.request
from pathlib import Path
from typing import List

from .config import Config
from .models import RulebookSource


class FetchError(RuntimeError):
    """Raised when the rulebook HTML cannot be obtained."""

def _http_get(cfg: Config) -> str:
    req = urllib.request.Request(
        cfg.rulebook_url,
        headers={"User-Agent": cfg.user_agent, "Accept": "text/html"},
    )
    try:
        with urllib.request.urlopen(req, timeout=cfg.request_timeout) as resp:
            charset = resp.headers.get_content_charset() or "utf-8"
            return resp.read().decode(charset, errors="replace")
    except (urllib.error.URLError, urllib.error.HTTPError, OSError) as exc:
        raise FetchError(
            f"Could not download {cfg.rulebook_url!r}: {exc}. "
            "This environment may be offline. Provide a local copy via "
            "NBA_SOURCE_FILE=/path/to/rulebook.html or "
            "NBA_RULEBOOK_DIR=/path/to/rulebook-md and re-run."
        ) from exc


def _source_type(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix in {".md", ".markdown"}:
        return "markdown"
    if suffix in {".html", ".htm"}:
        return "html"
    raise FetchError(f"Unsupported source type for {path}; expected .md or .html")


def _rule_sort_key(path: Path) -> tuple[int, int, str]:
    import re

    if path.name.lower().startswith("comments"):
        return (2, 999, path.name.lower())
    m = re.search(r"rule\s*([0-9]+)", path.stem, re.IGNORECASE)
    if m:
        return (1, int(m.group(1)), path.name.lower())
    return (3, 999, path.name.lower())


def fetch_rulebook_sources(cfg: Config) -> List[RulebookSource]:
    """Return raw source documents for parsing."""
    if cfg.source_file:
        p = Path(cfg.source_file)
        if not p.exists():
            raise FetchError(f"NBA_SOURCE_FILE does not exist: {p}")
        return [
            RulebookSource(
                name=p.name,
                text=p.read_text(encoding="utf-8", errors="replace"),
                source_url=str(p),
                source_type=_source_type(p),
            )
        ]

    if cfg.source_dir:
        d = Path(cfg.source_dir)
        if d.exists() and d.is_dir():
            paths = sorted(
                [p for p in d.iterdir() if p.is_file() and p.suffix.lower() in {".md", ".markdown", ".html", ".htm"}],
                key=_rule_sort_key,
            )
            if paths:
                return [
                    RulebookSource(
                        name=p.name,
                        text=p.read_text(encoding="utf-8", errors="replace"),
                        source_url=str(p),
                        source_type=_source_type(p),
                    )
                    for p in paths
                ]

    html = fetch_rulebook_html(cfg)
    return [
        RulebookSource(
            name="rulebook_cache.html" if cfg.cache_path.exists() else cfg.rulebook_url,
            text=html,
            source_url=cfg.rulebook_url,
            source_type="html",
        )
    ]


def fetch_rulebook_html(cfg: Config) -> str:
    """Return the raw rulebook HTML, honouring source-file / cache / network."""
    # 1) Explicit local file wins (offline-friendly).
    if cfg.source_file:
        p = Path(cfg.source_file)
        if not p.exists():
            raise FetchError(f"NBA_SOURCE_FILE does not exist: {p}")
        return p.read_text(encoding="utf-8", errors="replace")

    # 2) Cache.
    if cfg.cache and cfg.cache_path.exists():
        return cfg.cache_path.read_text(encoding="utf-8", errors="replace")

    # 3) Network.
    html = _http_get(cfg)
    if cfg.cache:
        cfg.cache_path.write_text(html, encoding="utf-8")
    return html
