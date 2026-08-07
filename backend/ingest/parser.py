from __future__ import annotations

import re
from dataclasses import dataclass
from html.parser import HTMLParser
from typing import List, Optional, Tuple

from .cleaner import clean_text, extract_keywords
from .config import Config
from .models import RuleChunk, RulebookSource

# ----------------------------------------------------------------------------
# Structure recognition patterns
# ----------------------------------------------------------------------------
RULE_RE = re.compile(r"^\s*rule\s+(?:no\.?\s*)?(\d+)\s*[:.\-\u2013]?\s*(.*)$", re.IGNORECASE)
SECTION_RE = re.compile(
    r"^\s*section\s+([ivxlcdm]+|\d+)\s*[:.\-\u2013\u2014]?\s*(.*)$", re.IGNORECASE
)
PENALTY_RE = re.compile(r"^\s*penalt(?:y|ies)\b\s*[:.\-\u2013]?\s*(.*)$", re.IGNORECASE)
EXCEPTION_RE = re.compile(r"^\s*exception\b\s*[:.\-\u2013]?\s*(.*)$", re.IGNORECASE)
COMMENT_RE = re.compile(r"^\s*(?:official\s+)?comment\b\s*[:.\-\u2013]?\s*(.*)$", re.IGNORECASE)
NOTE_RE = re.compile(r"^\s*note\b\s*[:.\-\u2013]?\s*(.*)$", re.IGNORECASE)
CATEGORY_RE = re.compile(r"^\s*([A-Z])[\).]\s+(.+)$")
RULE_ITEM_RE = re.compile(r"^\s*(?:[a-z]|\d+|[ivxlcdm]+)[\).]\s+.+", re.IGNORECASE)
MARKER_RE = re.compile(
    r"\b(PENALT(?:Y|IES)|EXCEPTIONS?(?:\s*\([^)]+\))?|EXCEPTION\s+[^:]{1,80}|NOTE)\s*:",
    re.IGNORECASE,
)

RULE_TITLES = {
    "1": "Court Dimensions - Equipment",
    "2": "Duties of the Officials",
    "3": "Players, Substitutes and Coaches",
    "4": "Definitions",
    "5": "Scoring and Timing",
    "6": "Putting Ball in Play - Live/Dead Ball",
    "7": "24-Second Clock",
    "8": "Out-of-Bounds and Throw-In",
    "9": "Free Throws and Penalties",
    "10": "Violations and Penalties",
    "11": "Basket Interference - Goaltending",
    "12": "Fouls and Penalties",
    "13": "Instant Replay",
    "14": "Coach's Challenge",
}

RULE_URLS = {
    "1": "https://official.nba.com/rule-no-1-court-dimensions-equipment/",
    "2": "https://official.nba.com/rule-no-2-duties-of-the-officials/",
    "3": "https://official.nba.com/rule-no-3-players-substitutes-and-coaches/",
    "4": "https://official.nba.com/rule-no-4-definitions/",
    "5": "https://official.nba.com/rule-no-5-scoring-and-timing/",
    "6": "https://official.nba.com/rule-no-6-putting-ball-in-play-live-dead-ball/",
    "7": "https://official.nba.com/rule-no-7-24-second-clock/",
    "8": "https://official.nba.com/rule-no-8-out-of-bounds-and-throw-in/",
    "9": "https://official.nba.com/rule-no-9-free-throws-and-penalties/",
    "10": "https://official.nba.com/rule-no-10-violations-and-penalties/",
    "11": "https://official.nba.com/rule-no-11-basket-interference-goaltending/",
    "12": "https://official.nba.com/rule-no-12-fouls-and-penalties/",
    "13": "https://official.nba.com/rule-no-13-instant-replay/",
    "14": "https://official.nba.com/rule-no-14-coachs-challenge/",
}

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
    def __init__(self, cfg: Config, page_url: Optional[str] = None):
        self.cfg = cfg
        self.page_url = page_url
        self.rule_number: Optional[str] = None
        self.rule_title: Optional[str] = None
        self.rule_anchor: Optional[str] = None
        self.section: Optional[str] = None
        self.subsection: Optional[str] = None
        self.category: Optional[str] = None
        self.body: List[str] = []
        self.doc_type: str = "official_rule"
        self.chunks: List[RuleChunk] = []

    # --- helpers ---
    def breadcrumb(self) -> str:
        parts = []
        if self.rule_number:
            parts.append(f"Rule {self.rule_number}" + (f": {self.rule_title}" if self.rule_title else ""))
        if self.category:
            parts.append(self.category)
        if self.section:
            parts.append(f"Section {self.section}" + (f": {self.subsection}" if self.subsection else ""))
        elif self.subsection:
            parts.append(self.subsection)
        return " > ".join(parts)

    def source_url(self) -> str:
        base = self.page_url or self.cfg.rulebook_url
        if self.rule_anchor:
            return f"{base}#{self.rule_anchor}"
        if self.rule_number:
            return base if self.page_url else f"{base}#rule-{self.rule_number}"
        return base

    def effective_subsection(self) -> Optional[str]:
        if self.category and self.subsection:
            return f"{self.category} / {self.subsection}"
        return self.subsection or self.category

    def flush(self, doc_type: Optional[str] = None) -> None:
        text = clean_text("\n\n".join(self.body))
        self.body = []
        if not text:
            return
        dt = doc_type or self.doc_type
        penalty = text if dt == "penalty" else None
        subsection = self.effective_subsection()
        chunk = RuleChunk(
            chunk_id=RuleChunk.make_id(
                self.rule_number or "", self.section or "",
                subsection or "", dt, text[:80]
            ),
            document_type=dt,
            season=self.cfg.season,
            rule_number=self.rule_number,
            rule_title=self.rule_title,
            section=self.section,
            subsection=subsection,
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


# ----------------------------------------------------------------------------
# Markdown source documents -> RuleChunk hierarchy
# ----------------------------------------------------------------------------
def parse_rulebook_sources(sources: List[RulebookSource], cfg: Config) -> List[RuleChunk]:
    chunks: List[RuleChunk] = []
    for source in sources:
        if source.source_type == "markdown":
            chunks.extend(parse_rulebook_markdown(source, cfg))
        elif source.source_type == "html":
            st = _State(cfg, page_url=source.source_url if source.source_url.startswith("http") else None)
            chunks.extend(_parse_blocks(html_to_blocks(source.text), st))
        else:
            raise ValueError(f"Unsupported source type: {source.source_type}")
    return _dedupe(chunks)


def parse_rulebook_markdown(source: RulebookSource, cfg: Config) -> List[RuleChunk]:
    rule_number, rule_title, page_url = _metadata_from_source(source)
    st = _State(cfg, page_url=page_url)
    st.rule_number = rule_number
    st.rule_title = rule_title
    st.doc_type = "comment" if not rule_number else "official_rule"

    for raw_line in source.text.splitlines():
        line = raw_line.strip()
        if not line or line == "---":
            continue

        level, text = _markdown_heading(line)
        if level is not None and not RULE_ITEM_RE.match(text):
            if _handle_structural_markdown_heading(st, text):
                continue

        paragraph = text if level is not None else line
        default_doc_type = _default_markdown_doc_type(st, level, text)
        for doc_type, body in _split_marker_segments(paragraph, default_doc_type):
            if doc_type == "official_rule" and not st.rule_number:
                doc_type = "comment"
            if doc_type != st.doc_type:
                st.flush()
                st.doc_type = doc_type
            if body:
                st.body.append(body)

    st.flush()
    return _dedupe(st.chunks)


def _parse_blocks(blocks: List[Block], st: _State) -> List[RuleChunk]:
    for block in blocks:
        text = block.text
        is_heading = block.tag in _HEADING_TAGS or block.tag in {"strong", "b"}

        m_rule = RULE_RE.match(text)
        m_section = SECTION_RE.match(text)
        m_pen = PENALTY_RE.match(text)
        m_exc = EXCEPTION_RE.match(text)
        m_com = COMMENT_RE.match(text)
        m_note = NOTE_RE.match(text)

        if m_rule and is_heading:
            st.flush()
            st.rule_number = m_rule.group(1)
            st.rule_title = clean_text(m_rule.group(2)) or RULE_TITLES.get(st.rule_number)
            st.rule_anchor = block.anchor
            st.section = None
            st.subsection = None
            st.category = None
            st.doc_type = "official_rule"
        elif m_section and is_heading:
            st.flush()
            st.section = _normalise_section(m_section.group(1))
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
        elif m_com or m_note:
            st.flush()
            st.doc_type = "comment"
            marker = m_com or m_note
            body = clean_text(marker.group(1))
            if body:
                st.body.append(body)
        elif is_heading and st.rule_number and len(text) < 80:
            st.flush()
            st.subsection = text
            st.doc_type = "official_rule"
        else:
            st.body.append(text)

    st.flush()
    return st.chunks


def _metadata_from_source(source: RulebookSource) -> tuple[Optional[str], Optional[str], str]:
    name = source.name
    if name.lower().startswith("comments"):
        return None, "Comments on the Rules", "https://official.nba.com/comments-on-the-rules/"

    m = re.search(r"rule\s*([0-9]+)", name, re.IGNORECASE)
    if not m:
        return None, None, source.source_url

    rule_number = m.group(1)
    title = RULE_TITLES.get(rule_number) or _title_from_filename(name, rule_number)
    return rule_number, title, RULE_URLS.get(rule_number, source.source_url)


def _title_from_filename(name: str, rule_number: str) -> str:
    stem = re.sub(r"\.m(?:ark)?d$", "", name, flags=re.IGNORECASE)
    stem = re.sub(rf"^rule\s*{re.escape(rule_number)}[-_\s]*", "", stem, flags=re.IGNORECASE)
    return clean_text(stem.replace("-", " ").replace("_", " ")).title()


def _markdown_heading(line: str) -> tuple[Optional[int], str]:
    m = re.match(r"^(#{1,6})\s+(.+)$", line)
    if not m:
        return None, line
    return len(m.group(1)), clean_text(m.group(2))


def _handle_structural_markdown_heading(st: _State, text: str) -> bool:
    m_rule = RULE_RE.match(text)
    if m_rule:
        st.flush()
        st.rule_number = m_rule.group(1)
        st.rule_title = clean_text(m_rule.group(2)) or RULE_TITLES.get(st.rule_number)
        st.section = None
        st.subsection = None
        st.category = None
        st.doc_type = "official_rule"
        return True

    m_section = SECTION_RE.match(text)
    if m_section:
        st.flush()
        st.section = _normalise_section(m_section.group(1))
        st.subsection = clean_text(m_section.group(2)) or None
        st.doc_type = "official_rule" if st.rule_number else "comment"
        return True

    m_category = CATEGORY_RE.match(text)
    if m_category:
        st.flush()
        st.category = f"{m_category.group(1)}. {clean_text(m_category.group(2))}"
        st.subsection = None
        st.doc_type = "official_rule" if st.rule_number else "comment"
        return True

    if len(text) < 90:
        st.flush()
        st.subsection = text
        st.doc_type = "official_rule" if st.rule_number else "comment"
        return True

    return False


def _default_markdown_doc_type(st: _State, level: Optional[int], text: str) -> str:
    if not st.rule_number:
        return "comment"
    if level is not None and RULE_ITEM_RE.match(text):
        return "official_rule"
    if st.doc_type in {"penalty", "exception", "comment"}:
        return st.doc_type
    return "official_rule"


def _split_marker_segments(text: str, default_doc_type: str = "official_rule") -> List[tuple[str, str]]:
    text = clean_text(text)
    if not text:
        return []

    matches = list(MARKER_RE.finditer(text))
    if not matches:
        return [(default_doc_type, text)]

    segments: List[tuple[str, str]] = []
    if matches[0].start() > 0:
        segments.append((default_doc_type, text[: matches[0].start()].strip()))

    for i, match in enumerate(matches):
        start = match.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        marker = match.group(1).lower()
        if marker.startswith("penalt"):
            doc_type = "penalty"
        elif marker.startswith("exception"):
            doc_type = "exception"
        else:
            doc_type = "comment"
        body = text[start:end].strip()
        if marker.startswith("exception") and not marker.startswith("exception "):
            label = match.group(1).strip()
            if label.lower() != "exception":
                body = f"{label}: {body}"
        segments.append((doc_type, body))

    return [(doc_type, body) for doc_type, body in segments if body]


def _normalise_section(raw: str) -> str:
    raw = raw.strip()
    if raw.isdigit():
        return raw
    return raw.upper()


def _dedupe(chunks: List[RuleChunk]) -> List[RuleChunk]:
    seen = set()
    out: List[RuleChunk] = []
    for c in chunks:
        if c.chunk_id in seen:
            continue
        seen.add(c.chunk_id)
        out.append(c)
    return out
