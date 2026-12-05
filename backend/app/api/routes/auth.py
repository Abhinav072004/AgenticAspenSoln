import logging
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import audit, get_current_user
from app.core.config import get_settings
from app.core.ratelimit import client_ip, limiter
from app.core.security import (
    create_access_token,
    hash_password,
    hash_token,
    new_url_token,
    session_expiry,
    verify_password,
)
from app.db.session import get_db
from app.domains import DOMAIN_KEYS
from app.models import AuthSession, EmailToken, User, UserProfile
from app.schemas import AuthOut, LoginIn, ProfileUpdate, RegisterIn, UserOut, VerifyEmailIn

router = APIRouter(prefix="/auth", tags=["auth"])
log = logging.getLogger(__name__)

# Used to equalize timing when the email does not exist.
_DUMMY_HASH = hash_password("timing-equalizer-password-1")


def _start_session(db: Session, request: Request, response: Response, user: User) -> str:
    s = get_settings()
    expires = session_expiry()
    sess = AuthSession(
        user_id=user.id,
        expires_at=expires,
        user_agent=(request.headers.get("user-agent") or "")[:300],
        ip=client_ip(request)[:64],
    )
    db.add(sess)
    db.flush()
    token = create_access_token(user.id, sess.id, expires)
    response.set_cookie(
        s.cookie_name,
        token,
        max_age=s.access_token_ttl_minutes * 60,
        httponly=True,
        secure=s.cookie_secure,
        samesite="lax",
        path="/",
    )
    return token


def _send_verification(db: Session, user: User) -> None:
    raw, hashed = new_url_token()
    db.add(EmailToken(user_id=user.id, purpose="verify_email", token_hash=hashed, expires_at=datetime.now(UTC) + timedelta(days=2)))
    link = f"{get_settings().frontend_url}/verify-email?token={raw}"
    # Dev mailer: no email provider is configured yet, so the link is logged (never returned to clients).
    log.info("Email verification link for %s: %s", user.email, link)


@router.post("/register", response_model=AuthOut, status_code=201)
def register(body: RegisterIn, request: Request, response: Response, db: Session = Depends(get_db)):
    limiter.check(f"auth:{client_ip(request)}", get_settings().rate_limit_auth_per_min)
    email = body.email.lower().strip()
    if db.scalar(select(User.id).where(User.email == email)):
        raise HTTPException(status.HTTP_409_CONFLICT, "An account with this email already exists.")
    user = User(email=email, password_hash=hash_password(body.password), full_name=body.full_name.strip())
    user.profile = UserProfile(user_type=body.user_type)
    db.add(user)
    db.flush()
    _send_verification(db, user)
    token = _start_session(db, request, response, user)
    audit(db, request, user.id, "register", "user", str(user.id))
    db.commit()
    return AuthOut(user=UserOut.model_validate(user), access_token=token)


@router.post("/login", response_model=AuthOut)
def login(body: LoginIn, request: Request, response: Response, db: Session = Depends(get_db)):
    limiter.check(f"auth:{client_ip(request)}", get_settings().rate_limit_auth_per_min)
    user = db.scalar(select(User).where(User.email == body.email.lower().strip()))
    if user is None:
        verify_password(body.password, _DUMMY_HASH)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid email or password.")
    if not verify_password(body.password, user.password_hash):
        audit(db, request, user.id, "login_failed", "user", str(user.id))
        db.commit()
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid email or password.")
    if not user.is_active:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "This account is disabled.")
    if get_settings().require_email_verification and not user.email_verified:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Please verify your email address first.")
    token = _start_session(db, request, response, user)
    audit(db, request, user.id, "login", "user", str(user.id))
    db.commit()
    return AuthOut(user=UserOut.model_validate(user), access_token=token)


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    sess = db.get(AuthSession, request.state.session_id) if request.state.session_id else None
    if sess:
        sess.revoked_at = datetime.now(UTC)
    audit(db, request, user.id, "logout", "user", str(user.id))
    db.commit()
    response.delete_cookie(get_settings().cookie_name, path="/")
    response.status_code = 204
    return response


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return user


@router.patch("/me", response_model=UserOut)
def update_me(body: ProfileUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if user.profile is None:
        user.profile = UserProfile()
    if body.full_name is not None:
        user.full_name = body.full_name.strip()
    if body.user_type is not None:
        user.profile.user_type = body.user_type
    if body.institution is not None:
        user.profile.institution = body.institution.strip()
    if body.domains is not None:
        bad = [d for d in body.domains if d not in DOMAIN_KEYS]
        if bad:
            raise HTTPException(422, f"Unknown domains: {bad}")
        user.profile.domains = list(dict.fromkeys(body.domains))
    if body.preferences is not None:
        if len(str(body.preferences)) > 5000:
            raise HTTPException(422, "Preferences are too large.")
        user.profile.preferences = body.preferences
    db.commit()
    db.refresh(user)
    return user


@router.post("/verify-email", status_code=204)
def verify_email(body: VerifyEmailIn, request: Request, db: Session = Depends(get_db)):
    limiter.check(f"auth:{client_ip(request)}", get_settings().rate_limit_auth_per_min)
    tok = db.scalar(select(EmailToken).where(EmailToken.token_hash == hash_token(body.token), EmailToken.purpose == "verify_email"))
    now = datetime.now(UTC)
    exp = tok.expires_at if tok and tok.expires_at.tzinfo else (tok.expires_at.replace(tzinfo=UTC) if tok else None)
    if tok is None or tok.used_at is not None or exp <= now:
        raise HTTPException(400, "The verification link is invalid or has expired.")
    tok.used_at = now
    user = db.get(User, tok.user_id)
    if user:
        user.email_verified = True
    db.commit()
    return Response(status_code=204)


@router.post("/resend-verification", status_code=204)
def resend_verification(request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    limiter.check(f"verify:{user.id}", 3)
    if not user.email_verified:
        _send_verification(db, user)
        db.commit()
    return Response(status_code=204)
