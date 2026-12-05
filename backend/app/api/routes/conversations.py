import re
import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import PlainTextResponse, StreamingResponse
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.api.routes.projects import owned_project
from app.core.config import get_settings
from app.core.plans import enforce
from app.core.ratelimit import limiter
from app.db.session import get_db
from app.models import Conversation, ConversationDocument, Document, User
from app.schemas import ConversationDetail, ConversationIn, ConversationOut, ConversationUpdate, MessageIn
from app.services.chat import conversation_document_ids, stream_reply
from app.services.llm import LLMProvider, get_llm

router = APIRouter(prefix="/conversations", tags=["copilot"])


def owned_conversation(db: Session, user: User, cid: uuid.UUID) -> Conversation:
    c = db.get(Conversation, cid)
    if c is None or c.owner_id != user.id:
        raise HTTPException(404, "Conversation not found")
    return c


def validate_documents(db: Session, user: User, ids: list[uuid.UUID]) -> list[uuid.UUID]:
    ids = list(dict.fromkeys(ids))
    if not ids:
        return []
    found = set(db.scalars(select(Document.id).where(Document.owner_id == user.id, Document.id.in_(ids))))
    if len(found) != len(ids):
        raise HTTPException(404, "Document not found")
    return ids


def set_documents(db: Session, conv: Conversation, ids: list[uuid.UUID]) -> None:
    db.execute(delete(ConversationDocument).where(ConversationDocument.conversation_id == conv.id))
    for did in ids:
        db.add(ConversationDocument(conversation_id=conv.id, document_id=did))


@router.get("", response_model=list[ConversationOut])
def list_conversations(
    mode: str | None = None, q: str | None = None, limit: int = 100,
    user: User = Depends(get_current_user), db: Session = Depends(get_db),
):
    stmt = select(Conversation).where(Conversation.owner_id == user.id)
    if mode:
        stmt = stmt.where(Conversation.mode == mode)
    if q:
        stmt = stmt.where(Conversation.title.ilike(f"%{q[:100]}%"))
    return db.scalars(stmt.order_by(Conversation.updated_at.desc()).limit(min(max(limit, 1), 500))).all()


@router.post("", response_model=ConversationDetail, status_code=201)
def create_conversation(body: ConversationIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    owned_project(db, user, body.project_id)
    ids = validate_documents(db, user, body.document_ids)
    c = Conversation(owner_id=user.id, title=body.title or "New conversation", mode=body.mode, project_id=body.project_id)
    db.add(c)
    db.flush()
    set_documents(db, c, ids)
    db.commit()
    return ConversationDetail.model_validate({**ConversationOut.model_validate(c).model_dump(), "messages": [], "document_ids": ids})


@router.get("/{cid}", response_model=ConversationDetail)
def get_conversation(cid: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    c = owned_conversation(db, user, cid)
    detail = ConversationDetail.model_validate(c)
    detail.document_ids = conversation_document_ids(db, c.id)
    return detail


@router.patch("/{cid}", response_model=ConversationOut)
def update_conversation(cid: uuid.UUID, body: ConversationUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    c = owned_conversation(db, user, cid)
    data = body.model_dump(exclude_unset=True)
    if "project_id" in data:
        owned_project(db, user, data["project_id"])
    if "document_ids" in data:
        set_documents(db, c, validate_documents(db, user, data.pop("document_ids") or []))
    for k, v in data.items():
        setattr(c, k, v)
    db.commit()
    return c


@router.delete("/{cid}", status_code=204)
def delete_conversation(cid: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    db.delete(owned_conversation(db, user, cid))
    db.commit()
    return Response(status_code=204)


@router.get("/{cid}/export", response_class=PlainTextResponse)
def export_markdown(cid: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    c = owned_conversation(db, user, cid)
    lines = [f"# {c.title}", "", f"_Exported from ASPEN.AI · mode: {c.mode} · {c.created_at:%Y-%m-%d}_", ""]
    for m in c.messages:
        lines += [f"## {'You' if m.role == 'user' else 'ASPEN.AI'}", "", m.content, ""]
        srcs = (m.citations or {}).get("sources") or []
        if srcs:
            lines.append("**Sources**")
            lines += [f"- [{s['marker']}] {s.get('title') or s['filename']}, p. {s['page_start']}" for s in srcs]
            lines.append("")
    safe = re.sub(r"[^A-Za-z0-9_-]+", "_", c.title)[:60] or "conversation"
    return PlainTextResponse("\n".join(lines), headers={"Content-Disposition": f'attachment; filename="{safe}.md"'})


@router.post("/{cid}/messages")
async def send_message(
    cid: uuid.UUID,
    body: MessageIn,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    llm: LLMProvider = Depends(get_llm),
):
    limiter.check(f"chat:{user.id}", get_settings().rate_limit_chat_per_min)
    enforce(db, user, "ai")
    c = owned_conversation(db, user, cid)
    if c.mode == "agent":
        raise HTTPException(409, "This is an AI Agents run; continue it on the AI Agents page.")
    if body.document_ids is not None:
        set_documents(db, c, validate_documents(db, user, body.document_ids))
        db.commit()
    doc_ids = conversation_document_ids(db, c.id)
    gen = stream_reply(llm=llm, owner_id=user.id, conversation_id=c.id, user_text=body.content.strip(), doc_ids=doc_ids)
    return StreamingResponse(
        gen,
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"},
    )
