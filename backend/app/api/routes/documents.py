import hashlib
import json
import logging
import re
import uuid

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Request, Response, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.api.deps import audit, get_current_user
from app.api.routes.projects import owned_project
from app.core.config import get_settings
from app.core.plans import enforce
from app.core.ratelimit import limiter
from app.db.session import get_db
from app.models import Document, DocumentChunk, UsageRecord, User
from app.schemas import ChunkOut, DocumentOut, DocumentUpdate, SearchIn
from app.services.documents.ingest import ingest_pdf
from app.services.documents.parsing import PDFValidationError, validate_pdf_bytes
from app.services.embeddings import build_embedder
from app.services.llm import ChatMessage, LLMError, LLMProvider, get_llm
from app.services.prompts import SUMMARY_PROMPT
from app.services.rag.citations import build_context, page_label
from app.services.rag.retrieval import RetrievedChunk, retrieve
from app.services.storage import get_storage, new_key

router = APIRouter(prefix="/documents", tags=["research"])
log = logging.getLogger(__name__)


def owned_document(db: Session, user: User, did: uuid.UUID) -> Document:
    d = db.get(Document, did)
    if d is None or d.owner_id != user.id:
        raise HTTPException(404, "Document not found")
    return d


def _safe_filename(name: str) -> str:
    name = name.replace("\\", "/").split("/")[-1]
    name = re.sub(r"[^A-Za-z0-9._\- ()]+", "_", name).strip() or "document.pdf"
    return name[:200]


async def _read_limited(file: UploadFile, max_bytes: int) -> bytes:
    data = await file.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise HTTPException(413, f"The file exceeds the {max_bytes // (1024 * 1024)} MB limit.")
    return data


@router.get("", response_model=list[DocumentOut])
def list_documents(q: str | None = None, project_id: uuid.UUID | None = None, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    stmt = select(Document).where(Document.owner_id == user.id)
    if project_id:
        stmt = stmt.where(Document.project_id == project_id)
    if q:
        like = f"%{q[:100]}%"
        stmt = stmt.where(Document.title.ilike(like) | Document.filename.ilike(like) | Document.abstract.ilike(like))
    return db.scalars(stmt.order_by(Document.created_at.desc())).all()


@router.post("", response_model=DocumentOut, status_code=201)
async def upload_document(
    request: Request,
    background: BackgroundTasks,
    file: UploadFile = File(...),
    project_id: str | None = Form(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    s = get_settings()
    limiter.check(f"upload:{user.id}", s.rate_limit_upload_per_min)
    enforce(db, user, "upload")
    filename = _safe_filename(file.filename or "document.pdf")
    if not filename.lower().endswith(".pdf"):
        raise HTTPException(415, "Only PDF files are supported for research documents.")
    pid = uuid.UUID(project_id) if project_id else None
    owned_project(db, user, pid)
    data = await _read_limited(file, s.max_upload_mb * 1024 * 1024)
    try:
        validate_pdf_bytes(data, s.max_upload_mb * 1024 * 1024)
    except PDFValidationError as exc:
        raise HTTPException(422, str(exc)) from exc

    sha = hashlib.sha256(data).hexdigest()
    existing = db.scalar(select(Document).where(Document.owner_id == user.id, Document.sha256 == sha, Document.status != "failed"))
    if existing:
        return existing

    key = new_key(user.id, "pdf")
    try:
        await run_in_threadpool(get_storage().put, key, data, "application/pdf")
    except Exception:  # noqa: BLE001 - storage is optional for RAG (text lives in the DB)
        log.exception("storage put failed")
        key = ""
    doc = Document(owner_id=user.id, project_id=pid, filename=filename, size_bytes=len(data), sha256=sha, storage_key=key, status="processing", title=filename.rsplit(".", 1)[0])
    db.add(doc)
    db.flush()
    audit(db, request, user.id, "document_upload", "document", str(doc.id), size=len(data))
    db.commit()
    background.add_task(ingest_pdf, doc.id, data)
    return doc


@router.get("/{did}", response_model=DocumentOut)
def get_document(did: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return owned_document(db, user, did)


@router.patch("/{did}", response_model=DocumentOut)
def update_document(did: uuid.UUID, body: DocumentUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    d = owned_document(db, user, did)
    data = body.model_dump(exclude_unset=True)
    if "project_id" in data:
        owned_project(db, user, data["project_id"])
    for k, v in data.items():
        setattr(d, k, v)
    db.commit()
    return d


@router.delete("/{did}", status_code=204)
def delete_document(did: uuid.UUID, request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    d = owned_document(db, user, did)
    key = d.storage_key
    db.delete(d)
    audit(db, request, user.id, "document_delete", "document", str(did))
    db.commit()
    if key:
        try:
            get_storage().delete(key)
        except Exception:  # noqa: BLE001
            log.warning("could not delete stored file %s", key)
    return Response(status_code=204)


@router.get("/{did}/file")
def download_file(did: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    d = owned_document(db, user, did)
    if not d.storage_key:
        raise HTTPException(404, "The original file is not stored.")
    try:
        data = get_storage().get(d.storage_key)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(404, "The original file is not available.") from exc
    return Response(data, media_type="application/pdf", headers={"Content-Disposition": f'inline; filename="{d.filename}"', "X-Content-Type-Options": "nosniff"})


@router.get("/{did}/chunks", response_model=list[ChunkOut])
def list_chunks(did: uuid.UUID, page: int | None = None, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    d = owned_document(db, user, did)
    stmt = select(DocumentChunk).where(DocumentChunk.document_id == d.id, DocumentChunk.owner_id == user.id)
    if page:
        stmt = stmt.where(DocumentChunk.page_start <= page, DocumentChunk.page_end >= page)
    return db.scalars(stmt.order_by(DocumentChunk.chunk_index).limit(500)).all()


@router.post("/search")
def search(body: SearchIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    ids = body.document_ids
    if ids:
        for did in ids:
            owned_document(db, user, did)
    hits = retrieve(db, owner_id=user.id, query=body.query, document_ids=ids, embedder=build_embedder(), top_k=body.top_k)
    return {
        "results": [
            {"document_id": str(h.document_id), "filename": h.filename, "title": h.title, "pages": page_label(h), "page_start": h.page_start, "section": h.section, "text": h.text, "score": h.score}
            for h in hits
        ]
    }


@router.post("/{did}/summary", response_model=DocumentOut)
async def summarize(did: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db), llm: LLMProvider = Depends(get_llm)):
    limiter.check(f"chat:{user.id}", get_settings().rate_limit_chat_per_min)
    enforce(db, user, "ai")
    d = owned_document(db, user, did)
    if d.status != "ready":
        raise HTTPException(409, "The document is still processing or failed.")
    query = "objective methodology experimental conditions temperature pressure ratio parameters results yield conclusions limitations future work"
    hits = retrieve(db, owner_id=user.id, query=query, document_ids=[d.id], embedder=build_embedder(), top_k=12)
    first = db.scalars(select(DocumentChunk).where(DocumentChunk.document_id == d.id).order_by(DocumentChunk.chunk_index).limit(3)).all()
    seen = {h.chunk_id for h in hits}
    ordered = [RetrievedChunk(c.id, d.id, d.filename, d.title, c.page_start, c.page_end, c.section, c.text, 0.0) for c in first if c.id not in seen] + hits
    ordered.sort(key=lambda h: (h.page_start, h.chunk_id.hex))
    try:
        res = await llm.complete(SUMMARY_PROMPT, [ChatMessage("user", build_context(ordered[:14]))], max_tokens=1500, temperature=0.1)
    except LLMError as exc:
        raise HTTPException(502, exc.public_message) from exc
    m = re.search(r"\{.*\}", res.text, re.S)
    try:
        summary = json.loads(m.group(0)) if m else {}
        summary = {str(k): str(v) for k, v in summary.items()}
    except (json.JSONDecodeError, AttributeError):
        summary = {}
    if not summary:
        raise HTTPException(502, "The AI model did not return a valid structured summary. Please retry.")
    summary["_model"] = res.model
    d.summary = summary
    db.add(UsageRecord(user_id=user.id, kind="summary", provider=res.provider, model=res.model, tokens_in=res.tokens_in, tokens_out=res.tokens_out))
    db.commit()
    return d
