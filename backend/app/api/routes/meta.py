from fastapi import APIRouter, Depends
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import get_settings, llm_label
from app.db.session import get_db
from app.domains import TAXONOMY, USER_TYPES
from app.models import Conversation, Document, Project, SavedCalculation, User
from app.schemas import ConversationOut, DocumentOut, ProjectOut, SavedCalcOut
from app.services.embeddings import build_embedder

router = APIRouter(tags=["meta"])


@router.get("/health")
def health(db: Session = Depends(get_db)):
    db_ok = True
    try:
        db.execute(text("SELECT 1"))
    except Exception:  # noqa: BLE001
        db_ok = False
    return {"status": "ok" if db_ok else "degraded", "database": "ok" if db_ok else "unavailable", "version": "0.1.0"}


@router.get("/config")
def public_config():
    """Non-secret capability flags for the UI."""
    s = get_settings()
    emb = build_embedder(s)
    return {
        "llm": llm_label(s),
        "embedding": {"provider": s.embedding_provider, "model": emb.model_id, "semantic": s.embedding_provider != "hash"},
        "max_upload_mb": s.max_upload_mb,
        "environment": s.environment,
    }


@router.get("/domains")
def domains():
    return {"domains": TAXONOMY, "user_types": [{"key": k, "label": v} for k, v in USER_TYPES]}


@router.get("/dashboard")
def dashboard(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    def recent(model, order_col, limit=5):
        return list(db.scalars(select(model).where(model.owner_id == user.id).order_by(order_col.desc()).limit(limit)))

    def count(model):
        return db.scalar(select(func.count()).select_from(model).where(model.owner_id == user.id)) or 0

    return {
        "counts": {
            "conversations": count(Conversation),
            "documents": count(Document),
            "projects": count(Project),
            "calculations": count(SavedCalculation),
        },
        "recent_conversations": [ConversationOut.model_validate(c) for c in recent(Conversation, Conversation.updated_at)],
        "recent_documents": [DocumentOut.model_validate(d) for d in recent(Document, Document.created_at)],
        "recent_projects": [ProjectOut.model_validate(p) for p in recent(Project, Project.updated_at)],
        "recent_calculations": [SavedCalcOut.model_validate(c) for c in recent(SavedCalculation, SavedCalculation.created_at)],
    }
