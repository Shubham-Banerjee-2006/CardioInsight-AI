"""Password hashing (Argon2id), JWT access tokens, opaque refresh/email tokens, CSRF helpers."""
import hashlib
import hmac
import re
import secrets
import uuid
from datetime import datetime, timedelta, timezone

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

from app.core.config import get_settings

_ph = PasswordHasher()  # Argon2id with library defaults (RFC 9106 low-memory profile)
# A fixed hash used to equalise timing when the account does not exist.
_DUMMY_HASH = _ph.hash("timing-equalisation-placeholder")

COMMON_PASSWORDS = {
    "password", "password1", "password123", "123456789", "1234567890", "qwertyuiop", "iloveyou1",
    "admin12345", "welcome123", "letmein123", "changeme123", "abc123456", "passw0rd123",
}


def hash_password(password: str) -> str:
    return _ph.hash(password)


def verify_password(password: str, hashed: str | None) -> bool:
    if not hashed:
        try:
            _ph.verify(_DUMMY_HASH, password)
        except Exception:  # noqa: BLE001
            pass
        return False
    try:
        return _ph.verify(hashed, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def needs_rehash(hashed: str) -> bool:
    return _ph.check_needs_rehash(hashed)


def password_problems(password: str, email: str | None = None) -> list[str]:
    problems = []
    if len(password) < 10:
        problems.append("at least 10 characters")
    if len(password) > 128:
        problems.append("at most 128 characters")
    if not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        problems.append("a mix of letters and numbers")
    if password.lower() in COMMON_PASSWORDS:
        problems.append("not a commonly used password")
    if email and password.lower() == email.lower():
        problems.append("different from your email")
    return problems


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def create_access_token(user_id: str, role: str, token_version: int) -> str:
    s = get_settings()
    now = utcnow()
    payload = {"sub": user_id, "role": role, "tv": token_version, "type": "access", "jti": uuid.uuid4().hex,
               "iat": now, "exp": now + timedelta(minutes=s.access_token_minutes)}
    return jwt.encode(payload, s.secret_key, algorithm="HS256")


def decode_access_token(token: str) -> dict | None:
    try:
        payload = jwt.decode(token, get_settings().secret_key, algorithms=["HS256"],
                             options={"require": ["exp", "sub", "iat", "type"]})
    except jwt.PyJWTError:
        return None
    return payload if payload.get("type") == "access" else None


def new_opaque_token() -> str:
    return secrets.token_urlsafe(48)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def new_csrf_token() -> str:
    return secrets.token_urlsafe(32)


def constant_time_equal(a: str, b: str) -> bool:
    return hmac.compare_digest(a.encode(), b.encode())
