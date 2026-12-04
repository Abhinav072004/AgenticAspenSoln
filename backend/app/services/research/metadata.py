"""DOI metadata enrichment from Crossref's public REST API (free, authorized use, no scraping).

Only the DOI is sent — never document text. Values come from Crossref's record; nothing is guessed.
If the lookup fails or the DOI is unknown, the PDF-parsed metadata is kept unchanged.
"""

import logging
import re
from urllib.parse import quote

import httpx

from app.core.config import get_settings

log = logging.getLogger(__name__)

DOI_RE = re.compile(r"^10\.\d{4,9}/\S+$")
USER_AGENT = "ASPEN.AI/0.1 (research metadata enrichment)"


def _strip_tags(s: str) -> str:
    return re.sub(r"<[^>]+>", "", s or "").strip()


def parse_crossref(message: dict) -> dict:
    """Maps a Crossref `message` object to our document fields (only those present)."""
    out: dict = {}
    title = _strip_tags(" ".join(message.get("title") or []))
    if title:
        out["title"] = title[:1000]
    authors = []
    for a in message.get("author") or []:
        name = " ".join(x for x in (a.get("given"), a.get("family")) if x) or a.get("name") or ""
        if name:
            authors.append(name.strip())
    if authors:
        out["authors"] = authors[:50]
    for key in ("published-print", "published-online", "issued", "created"):
        parts = (message.get(key) or {}).get("date-parts") or []
        if parts and parts[0] and parts[0][0]:
            out["year"] = int(parts[0][0])
            break
    venue = _strip_tags(" ".join(message.get("container-title") or []))
    if venue:
        out["venue"] = venue[:500]
    abstract = _strip_tags(message.get("abstract") or "")
    if abstract:
        out["abstract"] = abstract[:5000]
    return out


def _url(doi: str) -> str | None:
    doi = (doi or "").strip().rstrip(".")
    if not DOI_RE.match(doi):
        return None
    return f"{get_settings().crossref_base_url.rstrip('/')}/works/{quote(doi, safe='/')}"


def _parse_response(r: httpx.Response, doi: str) -> dict | None:
    if r.status_code != 200:
        return None
    msg = (r.json() or {}).get("message") or {}
    if (msg.get("DOI") or "").lower() != doi.strip().rstrip(".").lower():
        return None
    return parse_crossref(msg)


def lookup_doi(doi: str) -> dict | None:
    """Synchronous lookup (used by background ingestion). Returns None on any failure."""
    url = _url(doi)
    if not url:
        return None
    try:
        with httpx.Client(timeout=10.0, headers={"user-agent": USER_AGENT}) as client:
            return _parse_response(client.get(url), doi)
    except (httpx.HTTPError, ValueError) as exc:
        log.info("crossref lookup failed for %s: %r", doi, exc)
        return None


def apply_metadata(doc, meta: dict) -> bool:
    """Crossref values replace PDF-parsed title/authors/year/venue; the abstract only fills a gap."""
    if not meta:
        return False
    for k in ("title", "authors", "year", "venue"):
        if meta.get(k):
            setattr(doc, k, meta[k])
    if meta.get("abstract") and not doc.abstract:
        doc.abstract = meta["abstract"]
    doc.metadata_source = "crossref"
    return True
