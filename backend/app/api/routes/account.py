"""Plan, usage and personal API keys (Phase 6)."""

import secrets
import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import API_KEY_PREFIX, audit, get_current_user, hash_api_key, require_session_user
from app.core.plans import plan_of, plan_summary, usage_today
from app.db.session import get_db
from app.models import ApiKey, User

router = APIRouter(prefix="/account", tags=["account"])


class ApiKeyIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)


def _out(k: ApiKey) -> dict:
    return {"id": str(k.id), "name": k.name, "prefix": k.prefix, "created_at": k.created_at, "last_used_at": k.last_used_at}


@router.get("/plan")
def get_plan(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return plan_summary(db, user)


@router.get("/api-keys")
def list_keys(user: User = Depends(require_session_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(ApiKey).where(ApiKey.owner_id == user.id, ApiKey.revoked_at.is_(None)).order_by(ApiKey.created_at.desc())).all()
    return [_out(k) for k in rows]


@router.post("/api-keys", status_code=201)
def create_key(body: ApiKeyIn, request: Request, user: User = Depends(require_session_user), db: Session = Depends(get_db)):
    limit = plan_of(user).api_keys
    if usage_today(db, user)["api_keys"] >= limit:
        raise HTTPException(409, f"Your plan allows {limit} active API keys. Revoke one first.")
    key = API_KEY_PREFIX + secrets.token_urlsafe(32)
    row = ApiKey(owner_id=user.id, name=body.name.strip(), prefix=key[:10], key_hash=hash_api_key(key))
    db.add(row)
    db.flush()
    audit(db, request, user.id, "api_key.create", "api_key", str(row.id), name=row.name)
    db.commit()
    return {**_out(row), "key": key}  # shown once


@router.delete("/api-keys/{key_id}", status_code=204)
def revoke_key(key_id: uuid.UUID, request: Request, user: User = Depends(require_session_user), db: Session = Depends(get_db)):
    row = db.get(ApiKey, key_id)
    if row is None or row.owner_id != user.id or row.revoked_at is not None:
        raise HTTPException(404, "API key not found")
    row.revoked_at = datetime.now(UTC)
    audit(db, request, user.id, "api_key.revoke", "api_key", str(row.id))
    db.commit()
