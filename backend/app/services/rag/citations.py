"""Context assembly with numbered sources, and verification of [S#] citation markers."""

import re
from dataclasses import dataclass, field

from .retrieval import RetrievedChunk

CITE_GROUP = re.compile(r"\[(S\d+(?:\s*[,;]\s*S?\d+)*)\]")
NUM = re.compile(r"S?(\d+)")
# Some models (e.g. gpt-oss) cite with full-width or lenticular brackets: 【S2】, ［S2］, 〔S2〕.
ALT_CITE = re.compile(r"[【［〔]\s*(S\d+(?:\s*[,;]\s*S?\d+)*)\s*[】］〕]")


def normalize_citations(text: str) -> str:
    """Rewrites alternative citation brackets to the canonical [S#] form."""
    return ALT_CITE.sub(lambda m: f"[{m.group(1)}]", text)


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
