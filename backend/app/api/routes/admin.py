"""Admin dashboard API (Phase 6): platform overview, user list, plan and access management.

Only users with role 'admin' or an email in ADMIN_EMAILS, signed in through the web app (not API keys).
Aggregates only: no message contents or document text are exposed here.
"""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.api.deps import audit, require_admin
from app.core.plans import AI_KINDS, PLANS
from app.db.session import get_db
from app.models import Conversation, Document, SavedCalculation, UsageRecord, User

router = APIRouter(prefix="/admin", tags=["admin"])


@router.get("/overview")
def overview(days: int = Query(14, ge=1, le=90), admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    now = datetime.now(UTC)
    since = now - timedelta(days=days)
    week = now - timedelta(days=7)
    count = lambda model, *where: db.scalar(select(func.count()).select_from(model).where(*where)) or 0  # noqa: E731
    day = func.date(UsageRecord.created_at)
    daily = db.execute(
        select(day.label("day"), UsageRecord.kind, func.count(), func.coalesce(func.sum(UsageRecord.tokens_in + UsageRecord.tokens_out), 0))
        .where(UsageRecord.created_at >= since)
        .group_by(day, UsageRecord.kind)
        .order_by(day)
    ).all()
    models = db.execute(
        select(UsageRecord.model, func.count(), func.coalesce(func.sum(UsageRecord.tokens_in), 0), func.coalesce(func.sum(UsageRecord.tokens_out), 0))
        .where(UsageRecord.created_at >= since)
        .group_by(UsageRecord.model)
        .order_by(func.count().desc())
    ).all()
    plans = dict(db.execute(select(User.plan, func.count()).group_by(User.plan)).all())
    return {
        "days": days,
        "users": {
            "total": count(User),
            "new_7d": count(User, User.created_at >= week),
            "active_7d": db.scalar(select(func.count(func.distinct(UsageRecord.user_id))).where(UsageRecord.created_at >= week)) or 0,
            "by_plan": {k: plans.get(k, 0) for k in PLANS},
        },
        "content": {"documents": count(Document), "conversations": count(Conversation), "saved_calculations": count(SavedCalculation)},
        "ai_requests": count(UsageRecord, UsageRecord.created_at >= since, UsageRecord.kind.in_(AI_KINDS)),
        "daily": [{"day": str(d), "kind": k, "requests": n, "tokens": int(t)} for d, k, n, t in daily],
        "models": [{"model": m or "(unknown)", "requests": n, "tokens_in": int(ti), "tokens_out": int(to)} for m, n, ti, to in models],
    }


@router.get("/users")
def users(q: str = "", limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0), admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    since = datetime.now(UTC) - timedelta(days=30)
    usage = select(UsageRecord.user_id, func.count().label("n")).where(UsageRecord.created_at >= since).group_by(UsageRecord.user_id).subquery()
    stmt = select(User, func.coalesce(usage.c.n, 0)).outerjoin(usage, usage.c.user_id == User.id)
    if q.strip():
        like = f"%{q.strip().lower()}%"
        stmt = stmt.where(or_(func.lower(User.email).like(like), func.lower(User.full_name).like(like)))
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.execute(stmt.order_by(User.created_at.desc()).limit(limit).offset(offset)).all()
    return {
        "total": total,
        "users": [
            {"id": str(u.id), "email": u.email, "full_name": u.full_name, "plan": u.plan, "role": u.role, "is_admin": u.is_admin, "is_active": u.is_active, "created_at": u.created_at, "requests_30d": n}
            for u, n in rows
        ],
    }


class UserPatch(BaseModel):
    plan: Literal["free", "pro", "team"] | None = None
    is_active: bool | None = None


@router.patch("/users/{user_id}")
def update_user(user_id: uuid.UUID, body: UserPatch, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    u = db.get(User, user_id)
    if u is None:
        raise HTTPException(404, "User not found")
    if body.is_active is False and u.id == admin.id:
        raise HTTPException(400, "You cannot deactivate your own account.")
    changes = body.model_dump(exclude_none=True)
    for k, v in changes.items():
        setattr(u, k, v)
    audit(db, request, admin.id, "admin.user_update", "user", str(u.id), **changes)
    db.commit()
    return {"id": str(u.id), "plan": u.plan, "is_active": u.is_active}
