import uuid
from datetime import UTC, datetime

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.ratelimit import client_ip
from app.core.security import decode_access_token
from app.db.session import get_db
from app.models import AuditLog, AuthSession, User

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


def _unauthorized() -> HTTPException:
    return HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated", headers={"WWW-Authenticate": "Bearer"})


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    settings = get_settings()
    token, via_cookie = None, False
    auth = request.headers.get("authorization", "")
    if auth.lower().startswith("bearer "):
        token = auth[7:].strip()
    elif settings.cookie_name in request.cookies:
        token, via_cookie = request.cookies[settings.cookie_name], True
    if not token:
        raise _unauthorized()

    # CSRF defence for cookie auth: browsers cannot add custom headers cross-site without CORS approval.
    if via_cookie and request.method not in SAFE_METHODS and request.headers.get("x-requested-with") != "aspen":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Missing X-Requested-With header")

    claims = decode_access_token(token)
    if not claims:
        raise _unauthorized()
    try:
        sid, uid = uuid.UUID(claims["sid"]), uuid.UUID(claims["sub"])
    except (KeyError, ValueError):
        raise _unauthorized() from None
    sess = db.get(AuthSession, sid)
    now = datetime.now(UTC)
    if sess is None or sess.user_id != uid or sess.revoked_at is not None or _aware(sess.expires_at) <= now:
        raise _unauthorized()
    user = db.get(User, uid)
    if user is None or not user.is_active:
        raise _unauthorized()
    request.state.session_id = sid
    return user


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


def require_admin(user: User = Depends(get_current_user)) -> User:
    if user.role != "admin":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Admin only")
    return user


def audit(db: Session, request: Request, user_id: uuid.UUID | None, action: str, resource_type: str = "", resource_id: str = "", **details) -> None:
    db.add(
        AuditLog(
            user_id=user_id,
            action=action,
            resource_type=resource_type,
            resource_id=str(resource_id),
            ip=client_ip(request)[:64],
            details=details,
        )
    )
