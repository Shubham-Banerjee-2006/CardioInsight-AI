"""Shared FastAPI dependencies: DB session, authentication, CSRF, role checks."""
from datetime import timezone

from fastapi import Depends, HTTPException, Request, Response
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import constant_time_equal, decode_access_token, new_csrf_token, utcnow
from app.db import get_db
from app.models import Role, User

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
ACCESS_COOKIE, REFRESH_COOKIE, CSRF_COOKIE = "access_token", "refresh_token", "csrf_token"


def check_csrf(request: Request) -> None:
    cookie, header = request.cookies.get(CSRF_COOKIE), request.headers.get("x-csrf-token")
    if not cookie or not header or not constant_time_equal(cookie, header):
        raise HTTPException(status_code=403, detail="CSRF validation failed.")


def set_auth_cookies(response: Response, access: str, refresh: str) -> None:
    s = get_settings()
    common = dict(secure=s.cookie_secure, samesite=s.cookie_samesite, domain=s.cookie_domain)
    response.set_cookie(ACCESS_COOKIE, access, max_age=s.access_token_minutes * 60, httponly=True, path="/", **common)
    response.set_cookie(REFRESH_COOKIE, refresh, max_age=s.refresh_token_days * 86400, httponly=True,
                        path=f"{s.api_prefix}/auth", **common)
    response.set_cookie(CSRF_COOKIE, new_csrf_token(), max_age=s.refresh_token_days * 86400, httponly=False,
                        path="/", **common)


def clear_auth_cookies(response: Response) -> None:
    s = get_settings()
    for name, path in ((ACCESS_COOKIE, "/"), (REFRESH_COOKIE, f"{s.api_prefix}/auth"), (CSRF_COOKIE, "/")):
        response.delete_cookie(name, path=path, domain=s.cookie_domain)


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    token, via_cookie = None, False
    auth = request.headers.get("authorization", "")
    if auth.lower().startswith("bearer "):
        token = auth[7:].strip()
    elif request.cookies.get(ACCESS_COOKIE):
        token, via_cookie = request.cookies[ACCESS_COOKIE], True
    if not token:
        raise HTTPException(status_code=401, detail="Not authenticated.", headers={"WWW-Authenticate": "Bearer"})
    payload = decode_access_token(token)
    if not payload:
        raise HTTPException(status_code=401, detail="Invalid or expired token.", headers={"WWW-Authenticate": "Bearer"})
    user = db.get(User, payload["sub"])
    if not user or payload.get("tv") != user.token_version:
        raise HTTPException(status_code=401, detail="Session is no longer valid.", headers={"WWW-Authenticate": "Bearer"})
    if not user.is_active:
        raise HTTPException(status_code=403, detail="This account has been disabled.")
    if via_cookie and request.method not in SAFE_METHODS:
        check_csrf(request)
    request.state.user_id = user.id
    return user


def require_admin(user: User = Depends(get_current_user)) -> User:
    if user.role != Role.ADMIN:
        raise HTTPException(status_code=403, detail="Administrator access required.")
    return user


def user_to_out(user: User) -> dict:
    return {"id": user.id, "email": user.email, "full_name": user.full_name, "role": user.role.value,
            "email_verified": user.email_verified, "has_password": bool(user.password_hash),
            "google_linked": bool(user.google_sub),
            "store_assessments_consent": bool(user.store_assessments_consent_at),
            "created_at": user.created_at, "last_login_at": user.last_login_at}


def aware(dt):
    return dt if dt is None or dt.tzinfo else dt.replace(tzinfo=timezone.utc)
