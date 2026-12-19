"""Session / token lifecycle helpers."""
from datetime import timedelta

from fastapi import HTTPException, Request, Response
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.api.deps import aware, set_auth_cookies
from app.core.config import get_settings
from app.core.security import create_access_token, hash_token, new_opaque_token, utcnow
from app.models import EmailToken, RefreshToken, User
from app.services import email as mail


def issue_session(db: Session, request: Request, response: Response, user: User) -> None:
    s = get_settings()
    refresh = new_opaque_token()
    db.add(RefreshToken(user_id=user.id, token_hash=hash_token(refresh), expires_at=utcnow() + timedelta(days=s.refresh_token_days),
                        user_agent=(request.headers.get("user-agent") or "")[:200]))
    user.last_login_at = utcnow()
    db.commit()
    set_auth_cookies(response, create_access_token(user.id, user.role.value, user.token_version), refresh)


def revoke_all_sessions(db: Session, user: User) -> None:
    """Invalidate every access token (token_version) and refresh token for the user."""
    user.token_version += 1
    db.execute(update(RefreshToken).where(RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None))
               .values(revoked_at=utcnow()))
    db.commit()


def _ttl(purpose: str) -> timedelta:
    s = get_settings()
    return timedelta(hours=s.email_token_hours) if purpose == "verify" else timedelta(minutes=s.reset_token_minutes)


def create_email_token(db: Session, user: User, purpose: str) -> str:
    """Issue a token and invalidate older live ones for the same purpose (kept for callers that do not send mail)."""
    token = new_opaque_token()
    for old in db.scalars(select(EmailToken).where(EmailToken.user_id == user.id, EmailToken.purpose == purpose,
                                                  EmailToken.used_at.is_(None))):
        old.used_at = utcnow()
    now = utcnow()
    db.add(EmailToken(user_id=user.id, purpose=purpose, token_hash=hash_token(token), created_at=now,
                      expires_at=now + _ttl(purpose)))
    db.commit()
    return token


def deliver_email_token(db: Session, user: User, purpose: str) -> mail.EmailResult:
    """Create a token, email it, and report what *really* happened.

    * Delivery accepted by the provider (or dev console mode): older live tokens are superseded, the new one stays valid.
    * Delivery failed: the new token is deleted (the user never received it, and it must not start a cooldown) and any
      link the user already holds stays valid, so a transient provider outage never invalidates an earlier email.
    """
    token, now = new_opaque_token(), utcnow()
    row = EmailToken(user_id=user.id, purpose=purpose, token_hash=hash_token(token), created_at=now,
                     expires_at=now + _ttl(purpose))
    db.add(row)
    db.commit()
    send = mail.verification_email if purpose == "verify" else mail.reset_email
    try:
        result = send(user.email, user.full_name, token)
    except Exception:  # noqa: BLE001  (a bug in templating/transport must not masquerade as success)
        mail.log.exception("unexpected error while sending %s email", purpose)
        result = mail.EmailResult("failed", "internal", reason="unexpected error")
    if result.status in ("sent", "console"):
        for old in db.scalars(select(EmailToken).where(EmailToken.user_id == user.id, EmailToken.purpose == purpose,
                                                      EmailToken.used_at.is_(None), EmailToken.id != row.id)):
            old.used_at = utcnow()
    else:
        db.delete(row)
    db.commit()
    return result


def seconds_until_resend_allowed(db: Session, user: User, purpose: str = "verify") -> int:
    """Per-account cooldown derived from the database, so it is correct across gunicorn workers and restarts."""
    cooldown = get_settings().verification_resend_cooldown_seconds
    if cooldown <= 0:
        return 0
    last = db.scalar(select(EmailToken.created_at).where(EmailToken.user_id == user.id, EmailToken.purpose == purpose,
                                                        EmailToken.created_at.is_not(None))
                     .order_by(EmailToken.created_at.desc()).limit(1))
    if last is None:
        return 0
    remaining = cooldown - (utcnow() - aware(last)).total_seconds()
    return max(0, int(remaining) + (1 if remaining % 1 else 0))


GENERIC_TOKEN_ERROR = "This link is invalid or has expired."


def _token_error(purpose: str, kind: str) -> HTTPException:
    """Verification links get precise messages (the token is a 384-bit secret, so this reveals nothing guessable);
    password-reset links keep the original generic message."""
    if purpose != "verify":
        return HTTPException(status_code=400, detail=GENERIC_TOKEN_ERROR)
    msgs = {"expired": "This verification link has expired. Request a new one to continue.",
            "used": "This verification link has already been used. If you already verified your email, just sign in.",
            "invalid": "This verification link is not valid. Request a new one to continue."}
    return HTTPException(status_code=400, detail=msgs[kind], headers={"X-Error-Code": f"token_{kind}"})


def consume_email_token(db: Session, token: str, purpose: str) -> User:
    row = db.scalar(select(EmailToken).where(EmailToken.token_hash == hash_token(token), EmailToken.purpose == purpose))
    if not row:
        raise _token_error(purpose, "invalid")
    if row.used_at is not None:
        raise _token_error(purpose, "used")
    if aware(row.expires_at) < utcnow():
        raise _token_error(purpose, "expired")
    user = db.get(User, row.user_id)
    if not user or not user.is_active:
        raise _token_error(purpose, "invalid")
    row.used_at = utcnow()
    db.commit()
    return user
