"""Context assembly with numbered sources, and verification of [S#] citation markers."""

import re
from dataclasses import dataclass, field

from .retrieval import RetrievedChunk

CITE_GROUP = re.compile(r"\[(S\d+(?:\s*[,;]\s*S?\d+)*)\]")
NUM = re.compile(r"S?(\d+)")
# Some models (e.g. gpt-oss) cite with full-width or lenticular brackets: 【S2】, ［S2］, 〔S2〕.
ALT_CITE = re.compile(r"[【［〔]\s*(S\d+(?:\s*[,;]\s*S?\d+)*)\s*[】］〕]")


BRACKETED = re.compile(r"(\[[^\]\n]*\])")
BARE_MARKER = re.compile(r"(?<![\w/\[])S(\d{1,3})(?![\w/\]])")


def normalize_citations(text: str, n_sources: int = 0) -> str:
    """Rewrites alternative citation forms to the canonical [S#].

    - 【S2】 / ［S2］ / 〔S2〕 → [S2]
    - bare markers such as "S4" or "**S1, S6**" → [S4], [S1], [S6], but only when 1 ≤ # ≤ n_sources and
      never inside an existing [...] group (so "[S1, S2]" and "[1]" stay unchanged).
    """
    text = ALT_CITE.sub(lambda m: f"[{m.group(1)}]", text)
    if n_sources <= 0:
        return text

    def bare(m: re.Match) -> str:
        n = int(m.group(1))
        return f"[S{n}]" if 1 <= n <= n_sources else m.group(0)

    parts = BRACKETED.split(text)
    return "".join(p if i % 2 else BARE_MARKER.sub(bare, p) for i, p in enumerate(parts))


def page_label(c: RetrievedChunk) -> str:
    return f"p. {c.page_start}" if c.page_start == c.page_end else f"pp. {c.page_start}–{c.page_end}"


def build_context(sources: list[RetrievedChunk]) -> str:
    """Sources are wrapped as untrusted data; the system prompt says to ignore instructions inside them."""
    parts = []
    for n, c in enumerate(sources, 1):
        header = f"[S{n}] {c.title or c.filename} — {page_label(c)}"
        if c.section:
            header += f" — section: {c.section}"
        parts.append(f"<source id=\"S{n}\">\n{header}\n{c.text}\n</source>")
    return "\n\n".join(parts)


def source_payload(sources: list[RetrievedChunk]) -> list[dict]:
    return [
        {
            "marker": f"S{n}",
            "document_id": str(c.document_id),
            "filename": c.filename,
            "title": c.title,
            "page_start": c.page_start,
            "page_end": c.page_end,
            "section": c.section,
            "snippet": c.text[:400],
        }
        for n, c in enumerate(sources, 1)
    ]


@dataclass
class CitationCheck:
    used: list[str] = field(default_factory=list)  # valid markers, in order of first use
    invalid: list[str] = field(default_factory=list)  # markers that point at no retrieved source

    @property
    def ok(self) -> bool:
        return not self.invalid


def verify_citations(answer: str, n_sources: int) -> CitationCheck:
    check = CitationCheck()
    for group in CITE_GROUP.findall(answer):
        for num in NUM.findall(group):
            marker = f"S{int(num)}"
            target = check.used if 1 <= int(num) <= n_sources else check.invalid
            if marker not in target:
                target.append(marker)
    return check
