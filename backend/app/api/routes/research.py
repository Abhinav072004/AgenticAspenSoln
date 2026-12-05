"""Research Intelligence: parameter extraction, multi-paper comparison, export, metadata enrichment."""

import uuid

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.api.deps import audit, get_current_user
from app.api.routes.documents import owned_document
from app.core.config import get_settings
from app.core.plans import enforce
from app.core.ratelimit import limiter
from app.db.session import get_db
from app.models import Document, Extraction, User
from app.schemas import CompareExportIn, CompareIn, DocumentOut, ExtractIn, ExtractionOut
from app.services.llm import LLMProvider, get_llm
from app.services.research.compare import build_table, effective_status, to_csv, to_markdown
from app.services.research.extraction import run_extractions
from app.services.research.metadata import apply_metadata, lookup_doi
from app.services.research.templates import TEMPLATES, Template

router = APIRouter(prefix="/research", tags=["research"])


def _template(tid: str) -> Template:
    t = TEMPLATES.get(tid)
    if t is None:
        raise HTTPException(404, "Unknown extraction template")
    return t


def _owned_docs(db: Session, user: User, ids: list[uuid.UUID]) -> list[Document]:
    seen: list[uuid.UUID] = []
    for i in ids:
        if i not in seen:
            seen.append(i)
    return [owned_document(db, user, i) for i in seen]


def _extractions(db: Session, user: User, doc_ids: list[uuid.UUID], template: str) -> dict[uuid.UUID, Extraction]:
    rows = db.scalars(
        select(Extraction).where(Extraction.owner_id == user.id, Extraction.template == template, Extraction.document_id.in_(doc_ids))
    ).all()
    return {e.document_id: e for e in rows}


def _out(ex: Extraction) -> ExtractionOut:
    o = ExtractionOut.model_validate(ex)
    o.status = effective_status(ex)
    return o


@router.get("/templates")
def templates():
    return [t.public() for t in TEMPLATES.values()]


@router.post("/extractions", response_model=list[ExtractionOut], status_code=202)
def start_extractions(
    body: ExtractIn,
    request: Request,
    background: BackgroundTasks,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    llm: LLMProvider = Depends(get_llm),
):
    """Queues extraction for each ready document (skips ones already done unless ``force``)."""
    limiter.check(f"chat:{user.id}", get_settings().rate_limit_chat_per_min)
    enforce(db, user, "ai")
    _template(body.template)
    docs = _owned_docs(db, user, body.document_ids)
    existing = _extractions(db, user, [d.id for d in docs], body.template)
    queued: list[uuid.UUID] = []
    out: list[Extraction] = []
    for d in docs:
        ex = existing.get(d.id)
        if d.status != "ready":
            continue
        status = effective_status(ex)
        if ex is not None and (status in ("queued", "processing") or (status == "ready" and not body.force)):
            out.append(ex)
            continue
        if ex is None:
            ex = Extraction(owner_id=user.id, document_id=d.id, template=body.template)
            db.add(ex)
        ex.status, ex.error = "queued", ""
        db.flush()
        queued.append(ex.id)
        out.append(ex)
    audit(db, request, user.id, "research_extract", "template", body.template, documents=len(queued))
    db.commit()
    if queued:
        background.add_task(run_extractions, queued, llm)
    return [_out(e) for e in out]


@router.get("/extractions", response_model=list[ExtractionOut])
def list_extractions(template: str, document_ids: str = "", user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _template(template)
    q = select(Extraction).where(Extraction.owner_id == user.id, Extraction.template == template)
    if document_ids:
        try:
            ids = [uuid.UUID(x) for x in document_ids.split(",") if x.strip()]
        except ValueError as exc:
            raise HTTPException(422, "Invalid document id") from exc
        q = q.where(Extraction.document_id.in_(ids))
    return [_out(e) for e in db.scalars(q).all()]


@router.post("/compare")
def compare(body: CompareIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    t = _template(body.template)
    docs = _owned_docs(db, user, body.document_ids)
    return build_table(t, docs, _extractions(db, user, [d.id for d in docs], t.id), body.include_unverified)


@router.post("/compare/export")
def export_compare(body: CompareExportIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    t = _template(body.template)
    docs = _owned_docs(db, user, body.document_ids)
    table = build_table(t, docs, _extractions(db, user, [d.id for d in docs], t.id), body.include_unverified)
    if body.format == "csv":
        return Response(to_csv(table), media_type="text/csv; charset=utf-8", headers={"content-disposition": f'attachment; filename="comparison-{t.id}.csv"'})
    return Response(to_markdown(table), media_type="text/markdown; charset=utf-8", headers={"content-disposition": f'attachment; filename="comparison-{t.id}.md"'})


@router.post("/documents/{did}/enrich", response_model=DocumentOut)
async def enrich(did: uuid.UUID, request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Looks up the document's DOI on Crossref and updates title/authors/year/venue."""
    d = owned_document(db, user, did)
    if not d.doi:
        raise HTTPException(409, "No DOI was found in this document, so metadata cannot be looked up.")
    meta = await run_in_threadpool(lookup_doi, d.doi)
    if not meta:
        raise HTTPException(502, "Crossref has no record for this DOI, or the lookup failed. The metadata from the PDF was kept.")
    apply_metadata(d, meta)
    audit(db, request, user.id, "document_enrich", "document", d.id)
    db.commit()
    db.refresh(d)
    return d
