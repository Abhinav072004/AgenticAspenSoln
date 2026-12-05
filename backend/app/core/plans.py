"""Plans and daily usage limits (Phase 6).

Limits are rolling 24-hour windows counted from usage_records (AI calls) and documents (uploads), so they need no
extra bookkeeping. Billing is not wired: plans are assigned by an admin until a payment provider is connected.
None means unlimited.
"""

from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import ApiKey, Document, UsageRecord, User

AI_KINDS = ("chat", "agent", "sketch", "summary", "extraction")


@dataclass(frozen=True)
class Plan:
    key: str
    name: str
    ai_requests_per_day: int | None
    uploads_per_day: int | None
    api_keys: int
    description: str


PLANS: dict[str, Plan] = {
    "free": Plan("free", "Free", 50, 20, 2, "For individual engineers and students."),
    "pro": Plan("pro", "Pro", 500, 200, 10, "For heavy individual use."),
    "team": Plan("team", "Team", None, None, 25, "Unlimited AI requests and uploads, fair use."),
}


def plan_of(user: User) -> Plan:
    return PLANS.get(user.plan or "free", PLANS["free"])


def _since() -> datetime:
    return datetime.now(UTC) - timedelta(hours=24)


def usage_today(db: Session, user: User) -> dict[str, int]:
    since = _since()
    ai = db.scalar(select(func.count()).select_from(UsageRecord).where(UsageRecord.user_id == user.id, UsageRecord.kind.in_(AI_KINDS), UsageRecord.created_at >= since)) or 0
    uploads = db.scalar(select(func.count()).select_from(Document).where(Document.owner_id == user.id, Document.created_at >= since)) or 0
    keys = db.scalar(select(func.count()).select_from(ApiKey).where(ApiKey.owner_id == user.id, ApiKey.revoked_at.is_(None))) or 0
    return {"ai_requests": ai, "uploads": uploads, "api_keys": keys}


def enforce(db: Session, user: User, what: str) -> None:
    """Raise 429 when the user's plan limit for 'ai' or 'upload' is reached in the last 24 hours."""
    if not get_settings().plan_limits_enabled or user.is_admin:
        return
    plan = plan_of(user)
    limit = plan.ai_requests_per_day if what == "ai" else plan.uploads_per_day
    if limit is None:
        return
    used = usage_today(db, user)["ai_requests" if what == "ai" else "uploads"]
    if used >= limit:
        noun = "AI requests" if what == "ai" else "uploads"
        raise HTTPException(429, f"Daily limit reached: the {plan.name} plan allows {limit} {noun} per 24 hours. Try again later or ask an administrator about a higher plan.")


def plan_summary(db: Session, user: User) -> dict:
    plan = plan_of(user)
    return {
        "plan": asdict(plan),
        "usage": usage_today(db, user),
        "limits_enabled": get_settings().plan_limits_enabled and not user.is_admin,
        "plans": [asdict(p) for p in PLANS.values()],
        "billing": "Plans are assigned by an administrator; online payment is not connected yet.",
    }
