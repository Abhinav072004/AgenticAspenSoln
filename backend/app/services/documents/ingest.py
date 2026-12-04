"""Background ingestion: parse → chunk → embed → store. Runs outside the request cycle."""

import logging
import uuid

from sqlalchemy import delete

from app.core.config import get_settings
from app.db.session import SessionLocal
from app.models import Document, DocumentChunk
from app.services.embeddings import build_embedder
from app.services.research.metadata import apply_metadata, lookup_doi

from .parsing import PDFValidationError, chunk_document, parse_pdf

log = logging.getLogger(__name__)


def ingest_pdf(document_id: uuid.UUID, data: bytes) -> None:
    settings = get_settings()
    db = SessionLocal()
    try:
        doc = db.get(Document, document_id)
        if doc is None:
            return
        try:
            parsed = parse_pdf(data, max_pages=settings.max_pdf_pages)
            chunks = chunk_document(parsed, size=settings.chunk_size_chars, overlap=settings.chunk_overlap_chars)
            if not chunks:
                raise PDFValidationError("No usable text sections were found in the document.")
            embedder = build_embedder(settings)
            vectors = embedder.embed([f"{c.section}\n{c.text}" if c.section else c.text for c in chunks])
        except PDFValidationError as exc:
            doc.status, doc.error = "failed", str(exc)
            db.commit()
            return
        except Exception as exc:  # noqa: BLE001
            log.exception("ingestion failed for %s", document_id)
            doc.status, doc.error = "failed", f"Processing failed: {type(exc).__name__}"
            db.commit()
            return

        db.execute(delete(DocumentChunk).where(DocumentChunk.document_id == doc.id))
        for c, vec in zip(chunks, vectors, strict=True):
            db.add(
                DocumentChunk(
                    document_id=doc.id,
                    owner_id=doc.owner_id,
                    chunk_index=c.index,
                    page_start=c.page_start,
                    page_end=c.page_end,
                    section=c.section,
                    text=c.text,
                    token_count=max(1, len(c.text) // 4),
                    embedding=vec,
                    embedding_model=embedder.model_id,
                )
            )
        doc.title = parsed.title or doc.title
        doc.authors = parsed.authors
        doc.abstract = parsed.abstract
        doc.keywords = parsed.keywords
        doc.doi = parsed.doi
        doc.year = parsed.year
        doc.page_count = parsed.page_count
        if settings.metadata_enrichment and doc.doi:
            apply_metadata(doc, lookup_doi(doc.doi) or {})
        doc.status, doc.error = "ready", ""
        db.commit()
        log.info("ingested document %s: %d pages, %d chunks", doc.id, parsed.page_count, len(chunks))
    finally:
        db.close()
