"""Rulebook fetcher.

Downloads the official NBA rulebook HTML using only the standard library so
it runs anywhere. Behaviour:

  * If ``config.source_file`` is set -> read that local HTML file (offline path).
  * Else if a cache exists and caching is on -> use the cache.
  * Else -> HTTP GET the rulebook URL and cache the result.

Network failures raise ``FetchError`` with an actionable message instead of a
raw traceback, so the pipeline can degrade cleanly.
"""
from __future__ import annotations

import urllib.error
import urllib.request
from pathlib import Path

from .config import Config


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
            "NBA_SOURCE_FILE=/path/to/rulebook.html and re-run."
        ) from exc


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
