"""PDF validation, text extraction, cleaning, metadata and section-aware chunking.

PyMuPDF does not execute embedded JavaScript, so parsing is safe for untrusted PDFs.
Encrypted, oversized and malformed files are rejected before any text is used.
"""

import re
from collections import Counter
from dataclasses import dataclass, field

import pymupdf

DOI_RE = re.compile(r"\b(10\.\d{4,9}/[^\s\"<>,;]+[^\s\"<>,;.)\]])", re.I)
YEAR_RE = re.compile(r"\b(19[5-9]\d|20[0-4]\d)\b")
HEADING_RE = re.compile(
    r"^(?:(?:\d{1,2}(?:\.\d{1,2}){0,3})\.?\s+[A-Z][A-Za-z0-9 ,:;()\-/&]{2,80}|"
    r"(?:abstract|introduction|background|literature review|materials and methods|methods|methodology|"
    r"experimental(?: section| setup| procedure)?|model(?:ing|ling)?(?: approach)?|simulation|"
    r"results(?: and discussion)?|discussion|conclusions?|summary|nomenclature|acknowledge?ments?|"
    r"references|bibliography|appendix(?: [a-z])?)\s*)$",
    re.I,
)
STOP_SECTIONS = {"references", "bibliography", "acknowledgements", "acknowledgments"}


class PDFValidationError(ValueError):
    pass


@dataclass
class ParsedPage:
    number: int  # 1-based
    text: str


@dataclass
class ParsedDocument:
    pages: list[ParsedPage]
    title: str = ""
    authors: list[str] = field(default_factory=list)
    abstract: str = ""
    keywords: list[str] = field(default_factory=list)
    doi: str = ""
    year: int | None = None

    @property
    def page_count(self) -> int:
        return len(self.pages)


@dataclass
class Chunk:
    index: int
    text: str
    page_start: int
    page_end: int
    section: str


def validate_pdf_bytes(data: bytes, max_bytes: int) -> None:
    if len(data) == 0:
        raise PDFValidationError("The file is empty.")
    if len(data) > max_bytes:
        raise PDFValidationError(f"The file exceeds the {max_bytes // (1024 * 1024)} MB limit.")
    if not data[:1024].lstrip().startswith(b"%PDF-"):
        raise PDFValidationError("The file is not a valid PDF.")


def _clean(text: str) -> str:
    text = text.replace("­", "").replace("ﬁ", "fi").replace("ﬂ", "fl")
    text = re.sub(r"(\w)-\n(\w)", r"\1\2", text)  # de-hyphenate line breaks
    text = re.sub(r"[ \t ]+", " ", text)
    text = re.sub(r" *\n *", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _strip_running_lines(pages: list[str]) -> list[str]:
    """Remove header/footer lines that repeat on most pages (journal names, page furniture)."""
    if len(pages) < 4:
        return pages
    counts: Counter[str] = Counter()
    for p in pages:
        lines = [ln.strip() for ln in p.split("\n") if ln.strip()]
        counts.update(set(lines[:3] + lines[-3:]))
    threshold = max(3, int(0.5 * len(pages)))
    running = {ln for ln, c in counts.items() if c >= threshold and len(ln) < 120}
    return ["\n".join(ln for ln in p.split("\n") if ln.strip() not in running) for p in pages]


def _guess_title(doc: pymupdf.Document) -> str:
    try:
        page = doc[0]
        spans = []
        for block in page.get_text("dict")["blocks"]:
            for line in block.get("lines", []):
                for span in line.get("spans", []):
                    t = span["text"].strip()
                    if len(t) > 3:
                        spans.append((round(span["size"], 1), span["bbox"][1], t))
        if not spans:
            return ""
        top = max(s[0] for s in spans)
        title_parts = [t for size, _y, t in sorted(spans, key=lambda s: s[1]) if size == top]
        title = " ".join(title_parts)
        return title[:300] if 10 <= len(title) else ""
    except Exception:  # noqa: BLE001
        return ""


def _extract_abstract(text: str) -> str:
    m = re.search(
        r"\babstract\b[:.\s]*(.{100,3000}?)(?:\n\s*(?:keywords?|key words|index terms|1\.?\s+introduction|introduction)\b)",
        text,
        re.I | re.S,
    )
    return re.sub(r"\s+", " ", m.group(1)).strip() if m else ""


def _extract_keywords(text: str) -> list[str]:
    m = re.search(r"\b(?:keywords?|key words|index terms)\s*[:\-—]?\s*(.{5,400}?)(?:\n\n|\n\s*\d?\.?\s*introduction)", text, re.I | re.S)
    if not m:
        return []
    raw = re.split(r"[;,·•]|\n", m.group(1))
    return [k.strip(" .") for k in raw if 2 < len(k.strip()) < 60][:12]


def parse_pdf(data: bytes, *, max_pages: int) -> ParsedDocument:
    try:
        doc = pymupdf.open(stream=data, filetype="pdf")
    except Exception as exc:  # noqa: BLE001
        raise PDFValidationError("The PDF could not be opened (it may be corrupted).") from exc
    with doc:
        if doc.needs_pass or doc.is_encrypted:
            raise PDFValidationError("Password-protected PDFs are not supported.")
        if doc.page_count == 0:
            raise PDFValidationError("The PDF has no pages.")
        if doc.page_count > max_pages:
            raise PDFValidationError(f"The PDF has {doc.page_count} pages; the limit is {max_pages}.")

        raw_pages = [page.get_text("text") for page in doc]
        meta = doc.metadata or {}
        guessed_title = _guess_title(doc)

    cleaned = [_clean(p) for p in _strip_running_lines(raw_pages)]
    pages = [ParsedPage(i + 1, t) for i, t in enumerate(cleaned)]
    if sum(len(p.text) for p in pages) < 50:
        raise PDFValidationError(
            "No extractable text was found. Scanned PDFs need OCR, which is not enabled yet."
        )

    head = "\n".join(p.text for p in pages[:2])
    meta_title = (meta.get("title") or "").strip()
    title = meta_title if len(meta_title) > 8 and not meta_title.lower().endswith((".doc", ".docx", ".pdf")) else guessed_title
    authors = [a.strip() for a in re.split(r";|,| and ", meta.get("author") or "") if len(a.strip()) > 2][:20]
    kw_meta = [k.strip() for k in re.split(r"[;,]", meta.get("keywords") or "") if k.strip()]
    doi_m = DOI_RE.search(head) or DOI_RE.search(meta.get("subject") or "")
    year = None
    for src in (meta.get("creationDate") or "", head):
        ym = YEAR_RE.search(src)
        if ym:
            year = int(ym.group(1))
            break
    return ParsedDocument(
        pages=pages,
        title=title,
        authors=authors,
        abstract=_extract_abstract(head),
        keywords=kw_meta or _extract_keywords(head),
        doi=doi_m.group(1) if doi_m else "",
        year=year,
    )


def _is_heading(line: str) -> bool:
    if not (3 <= len(line) < 90) or line.endswith((".", ",", ";")) or len(line.split()) > 10:
        return False
    return bool(HEADING_RE.match(line))


def chunk_document(parsed: ParsedDocument, *, size: int = 1400, overlap: int = 200) -> list[Chunk]:
    """Section-aware chunking. Lines are packed up to ``size`` characters; chunks may span
    pages and record page_start/page_end. Consecutive chunks share ~``overlap`` characters.
    Text after a References/Acknowledgements heading is dropped."""
    chunks: list[Chunk] = []
    section = ""
    buf: list[tuple[str, int]] = []
    carry: list[tuple[str, int]] = []

    def flush(keep_overlap: bool = True) -> None:
        nonlocal buf, carry
        if buf:
            parts = carry + buf
            text = " ".join(t for t, _ in parts).strip()
            if len(text) >= 40:
                chunks.append(Chunk(len(chunks), text, parts[0][1], parts[-1][1], section))
            tail = text[-overlap:] if keep_overlap and overlap > 0 else ""
            if tail and " " in tail:
                tail = tail[tail.index(" ") + 1 :]
            carry = [(tail, parts[-1][1])] if tail else []
        buf = []

    for page in parsed.pages:
        for raw in page.text.split("\n"):
            line = raw.strip()
            if not line:
                continue
            if _is_heading(line):
                name = re.sub(r"^[\d.]+\s*", "", line).strip()
                flush(keep_overlap=False)
                carry = []
                if name.lower() in STOP_SECTIONS:
                    return chunks
                section = name[:300]
            while len(line) > size:  # pathological long line
                buf.append((line[:size], page.number))
                flush()
                line = line[size:]
            if sum(len(t) + 1 for t, _ in buf) + len(line) > size:
                flush()
            buf.append((line, page.number))
    flush()
    return chunks
