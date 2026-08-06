"""Rulebook HTML -> structured RuleChunk hierarchy.

Strategy (robust to markup changes):

  1. Flatten the HTML into an ordered list of block-level text fragments,
     each tagged with the source element (h1..h4, p, li, strong, ...).
     BeautifulSoup is used when installed; otherwise a stdlib html.parser
     fallback produces the same block list.
  2. Walk the blocks with a small state machine that recognises rulebook
     structure by TEXT PATTERN (Rule N, Section X, PENALTY, EXCEPTION,
     Comment, definitions) rather than by fragile CSS selectors.
  3. Emit one RuleChunk per meaningful unit, preserving the hierarchy path
     and a deep-link source URL when an element id/anchor is available.

This deliberately does NOT split into fixed-size windows -- boundaries are
the rulebook's own structure, per MVP.md.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from html.parser import HTMLParser
from typing import List, Optional, Tuple

from .cleaner import clean_text, extract_keywords
from .config import Config
from .models import RuleChunk

# ----------------------------------------------------------------------------
# Structure recognition patterns
# ----------------------------------------------------------------------------
RULE_RE = re.compile(r"^\s*rule\s+(\d+)\s*[:.\-\u2013]?\s*(.*)$", re.IGNORECASE)
SECTION_RE = re.compile(
    r"^\s*section\s+([ivxlcdm]+|\d+)\s*[:.\-\u2013]?\s*(.*)$", re.IGNORECASE
)
PENALTY_RE = re.compile(r"^\s*penalt(?:y|ies)\b\s*[:.\-\u2013]?\s*(.*)$", re.IGNORECASE)
EXCEPTION_RE = re.compile(r"^\s*exception\b\s*[:.\-\u2013]?\s*(.*)$", re.IGNORECASE)
COMMENT_RE = re.compile(r"^\s*(?:official\s+)?comment\b\s*[:.\-\u2013]?\s*(.*)$", re.IGNORECASE)

_HEADING_TAGS = {"h1", "h2", "h3", "h4", "h5", "h6"}
_BLOCK_TAGS = _HEADING_TAGS | {"p", "li", "div", "td", "strong", "b"}
_SKIP_TAGS = {"script", "style", "nav", "header", "footer", "svg", "noscript", "head", "title"}


@dataclass
class Block:
    tag: str
    text: str
    anchor: Optional[str] = None  # element id, for deep links


# ----------------------------------------------------------------------------
# HTML -> Block list
# ----------------------------------------------------------------------------
class _BlockCollector(HTMLParser):
    """Stdlib fallback: collects block-level text fragments in document order."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.blocks: List[Block] = []
        self._stack: List[Tuple[str, Optional[str]]] = []
        self._buf: List[str] = []
        self._skip_depth = 0

    def handle_starttag(self, tag, attrs):
        if tag in _SKIP_TAGS:
            self._skip_depth += 1
            return
        if self._skip_depth:
            return
        if tag in _BLOCK_TAGS:
            self._flush()
            anchor = dict(attrs).get("id")
            self._stack.append((tag, anchor))

    def handle_endtag(self, tag):
        if tag in _SKIP_TAGS and self._skip_depth:
            self._skip_depth -= 1
            return
        if self._skip_depth:
            return
        if tag in _BLOCK_TAGS:
            self._flush()
            # Pop the most recent matching block tag.
            for i in range(len(self._stack) - 1, -1, -1):
                if self._stack[i][0] == tag:
                    del self._stack[i]
                    break

    def handle_data(self, data):
        if self._skip_depth:
            return
        if data and data.strip():
            self._buf.append(data)

    def _flush(self):
        if not self._buf:
            return
        text = clean_text("".join(self._buf))
        self._buf = []
        if not text:
            return
        if self._stack:
            tag, anchor = self._stack[-1]
        else:
            tag, anchor = "p", None
        self.blocks.append(Block(tag=tag, text=text, anchor=anchor))

    def close(self):  # type: ignore[override]
        super().close()
        self._flush()


def html_to_blocks(html: str) -> List[Block]:
    """Flatten HTML into ordered block fragments (BeautifulSoup if available)."""
    try:
        from bs4 import BeautifulSoup  # type: ignore

        soup = BeautifulSoup(html, "html.parser")
        for bad in soup(list(_SKIP_TAGS)):
            bad.decompose()
        blocks: List[Block] = []
        for el in soup.find_all(list(_BLOCK_TAGS)):
            # Only take the element's direct text if it has no block children,
            # to avoid duplicating nested content.
            if el.find(list(_BLOCK_TAGS)):
                continue
            text = clean_text(el.get_text(" ", strip=True))
            if text:
                blocks.append(Block(tag=el.name, text=text, anchor=el.get("id")))
        return blocks
    except Exception:
        parser = _BlockCollector()
        parser.feed(html)
        parser.close()
        return parser.blocks


# ----------------------------------------------------------------------------
# Block stream -> RuleChunk hierarchy
# ----------------------------------------------------------------------------
class _State:
    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.rule_number: Optional[str] = None
        self.rule_title: Optional[str] = None
        self.rule_anchor: Optional[str] = None
        self.section: Optional[str] = None
        self.subsection: Optional[str] = None
        self.body: List[str] = []
        self.doc_type: str = "official_rule"
        self.chunks: List[RuleChunk] = []

    # --- helpers ---
    def breadcrumb(self) -> str:
        parts = []
        if self.rule_number:
            parts.append(f"Rule {self.rule_number}" + (f": {self.rule_title}" if self.rule_title else ""))
        if self.section:
            parts.append(f"Section {self.section}" + (f": {self.subsection}" if self.subsection else ""))
        elif self.subsection:
            parts.append(self.subsection)
        return " > ".join(parts)

    def source_url(self) -> str:
        base = self.cfg.rulebook_url
        if self.rule_anchor:
            return f"{base}#{self.rule_anchor}"
        if self.rule_number:
            return f"{base}#rule-{self.rule_number}"
        return base

    def flush(self, doc_type: Optional[str] = None) -> None:
        text = clean_text("\n\n".join(self.body))
        self.body = []
        if not text:
            return
        dt = doc_type or self.doc_type
        penalty = text if dt == "penalty" else None
        chunk = RuleChunk(
            chunk_id=RuleChunk.make_id(
                self.rule_number or "", self.section or "",
                self.subsection or "", dt, text[:80]
            ),
            document_type=dt,
            season=self.cfg.season,
            rule_number=self.rule_number,
            rule_title=self.rule_title,
            section=self.section,
            subsection=self.subsection,
            rule_text=text,
            penalty=penalty,
            source_url=self.source_url(),
            breadcrumb=self.breadcrumb(),
            keywords=extract_keywords(text),
        )
        self.chunks.append(chunk)


def parse_rulebook(html: str, cfg: Config) -> List[RuleChunk]:
    """Parse raw rulebook HTML into an ordered list of RuleChunks."""
    blocks = html_to_blocks(html)
    st = _State(cfg)

    for block in blocks:
        text = block.text
        is_heading = block.tag in _HEADING_TAGS or block.tag in {"strong", "b"}

        m_rule = RULE_RE.match(text)
        m_section = SECTION_RE.match(text)
        m_pen = PENALTY_RE.match(text)
        m_exc = EXCEPTION_RE.match(text)
        m_com = COMMENT_RE.match(text)

        if m_rule and is_heading:
            st.flush()
            st.rule_number = m_rule.group(1)
            st.rule_title = clean_text(m_rule.group(2)) or None
            st.rule_anchor = block.anchor
            st.section = None
            st.subsection = None
            st.doc_type = "official_rule"
        elif m_section and is_heading:
            st.flush()
            st.section = m_section.group(1).upper()
            st.subsection = clean_text(m_section.group(2)) or None
            st.doc_type = "official_rule"
        elif m_pen:
            st.flush()
            st.doc_type = "penalty"
            body = clean_text(m_pen.group(1))
            if body:
                st.body.append(body)
        elif m_exc:
            st.flush()
            st.doc_type = "exception"
            body = clean_text(m_exc.group(1))
            if body:
                st.body.append(body)
        elif m_com:
            st.flush()
            st.doc_type = "comment"
            body = clean_text(m_com.group(1))
            if body:
                st.body.append(body)
        elif is_heading and st.rule_number and len(text) < 80:
            # A short heading inside a rule -> treat as a subsection label.
            st.flush()
            st.subsection = text
            st.doc_type = "official_rule"
        else:
            st.body.append(text)

    st.flush()
    return _dedupe(st.chunks)


def _dedupe(chunks: List[RuleChunk]) -> List[RuleChunk]:
    seen = set()
    out: List[RuleChunk] = []
    for c in chunks:
        if c.chunk_id in seen:
            continue
        seen.add(c.chunk_id)
        out.append(c)
    return out
