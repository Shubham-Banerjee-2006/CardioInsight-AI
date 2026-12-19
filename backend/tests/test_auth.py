import re

from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.core.ratelimit import limiter
from app.db import SessionLocal
from app.main import app
from app.models import AuditLog, RefreshToken, User
from app.services import email as mail
from tests.conftest import PASSWORD, csrf_headers, register


def token_from_outbox(kind):
    msg = [m for m in mail.OUTBOX if kind in m["subject"].lower()][-1]
    return re.search(r"token=([\w\-]+)", msg["text"]).group(1)


def test_register_login_me_logout(client):
    r = register(client)
    body = r.json()
    assert body["email"] == "alice@example.com" and body["role"] == "USER"
    assert "password" not in str(body).lower() or "has_password" in body
    assert "password_hash" not in body
    assert client.get("/api/auth/me").json()["email"] == "alice@example.com"
    assert client.post("/api/auth/logout", headers=csrf_headers(client)).status_code == 200
    assert client.get("/api/auth/me").status_code == 401


def test_password_is_hashed_with_argon2(client):
    register(client)
    with SessionLocal() as db:
        u = db.query(User).one()
        assert u.password_hash.startswith("$argon2id$") and PASSWORD not in u.password_hash


def test_register_validation(client):
    base = {"email": "a@example.com", "password": PASSWORD, "full_name": "Ann", "accept_terms": True}
    assert client.post("/api/auth/register", json={**base, "password": "short1"}).status_code == 422
    assert client.post("/api/auth/register", json={**base, "password": "onlyletterspassword"}).status_code == 422
    assert client.post("/api/auth/register", json={**base, "email": "not-an-email"}).status_code == 422
    assert client.post("/api/auth/register", json={**base, "accept_terms": False}).status_code == 422
    assert client.post("/api/auth/register", json={**base, "full_name": "<script>alert(1)</script>"}).status_code == 422
    assert client.post("/api/auth/register", json={**base, "role": "ADMIN"}).status_code == 422  # no mass-assignment
    r = client.post("/api/auth/register", json={**base, "password": "short1"})
    assert "fields" in r.json()


def test_duplicate_email_and_case_insensitive(client):
    register(client)
    r = TestClient(app).post("/api/auth/register", json={"email": "ALICE@example.com", "password": PASSWORD,
                                                         "full_name": "Other", "accept_terms": True})
    assert r.status_code == 409


def test_login_wrong_password_generic_message(client):
    register(client)
    c2 = TestClient(app)
    a = c2.post("/api/auth/login", json={"email": "alice@example.com", "password": "WrongPassw0rd!"})
    b = c2.post("/api/auth/login", json={"email": "nobody@example.com", "password": "WrongPassw0rd!"})
    assert a.status_code == b.status_code == 401 and a.json() == b.json()


def test_cookie_flags(client):
    r = register(client)
    cookies = r.headers.get_list("set-cookie")
    access = next(c for c in cookies if c.startswith("access_token"))
    refresh = next(c for c in cookies if c.startswith("refresh_token"))
    csrf = next(c for c in cookies if c.startswith("csrf_token"))
    assert "HttpOnly" in access and "samesite=lax" in access.lower()
    assert "HttpOnly" in refresh and "Path=/api/auth" in refresh
    assert "HttpOnly" not in csrf


def test_lockout_after_repeated_failures(client):
    register(client)
    c2 = TestClient(app)
    for _ in range(get_settings().account_lockout_threshold):
        assert c2.post("/api/auth/login", json={"email": "alice@example.com", "password": "WrongPassw0rd!"}).status_code == 401
    r = c2.post("/api/auth/login", json={"email": "alice@example.com", "password": PASSWORD})
    assert r.status_code == 429 and "retry-after" in r.headers  # even the right password is refused while locked


def test_login_rate_limit_per_ip():
    s = get_settings()
    s.rate_limit_enabled = True
    limiter.reset()
    try:
        c = TestClient(app)
        codes = [c.post("/api/auth/login", json={"email": f"x{i}@example.com", "password": "WrongPassw0rd!"}).status_code
                 for i in range(s.login_rate_limit + 2)]
        assert codes[: s.login_rate_limit] == [401] * s.login_rate_limit
        assert codes[-1] == 429
    finally:
        s.rate_limit_enabled = False


def test_refresh_rotation_and_reuse_detection(client):
    register(client)
    old_refresh = client.cookies.get("refresh_token", path="/api/auth")
    r = client.post("/api/auth/refresh", headers=csrf_headers(client))
    assert r.status_code == 200
    new_refresh = client.cookies.get("refresh_token", path="/api/auth")
    assert new_refresh != old_refresh
    # replaying the old (rotated) token revokes everything
    thief = TestClient(app)
    thief.cookies.set("refresh_token", old_refresh, path="/api/auth")
    thief.cookies.set("csrf_token", "x")
    assert thief.post("/api/auth/refresh", headers={"X-CSRF-Token": "x"}).status_code == 401
    assert client.get("/api/auth/me").status_code == 401  # access token invalidated by token_version bump


def test_refresh_requires_csrf(client):
    register(client)
    assert client.post("/api/auth/refresh").status_code == 403


def test_csrf_required_for_cookie_authenticated_writes(client):
    register(client)
    assert client.put("/api/users/profile", json={"full_name": "New Name"}).status_code == 403
    assert client.put("/api/users/profile", json={"full_name": "New Name"}, headers=csrf_headers(client)).status_code == 200


def test_bearer_token_works_without_csrf():
    c = TestClient(app)
    r = c.post("/api/auth/register", json={"email": "b@example.com", "password": PASSWORD, "full_name": "Bee", "accept_terms": True})
    token = r.cookies["access_token"]
    api = TestClient(app)  # no cookies
    assert api.put("/api/users/profile", json={"full_name": "Bee Two"}, headers={"Authorization": f"Bearer {token}"}).status_code == 200


def test_invalid_and_tampered_tokens(client):
    for bad in ["garbage", "a.b.c", ""]:
        assert TestClient(app).get("/api/auth/me", headers={"Authorization": f"Bearer {bad}"}).status_code == 401
    register(client)
    tok = client.cookies.get("access_token")
    tampered = tok[:-3] + ("AAA" if not tok.endswith("AAA") else "BBB")
    assert TestClient(app).get("/api/auth/me", headers={"Authorization": f"Bearer {tampered}"}).status_code == 401


def test_expired_token_rejected(client):
    import jwt, time
    register(client)
    with SessionLocal() as db:
        uid = db.query(User).one().id
    expired = jwt.encode({"sub": uid, "type": "access", "tv": 0, "iat": int(time.time()) - 7200, "exp": int(time.time()) - 3600},
                         get_settings().secret_key, algorithm="HS256")
    assert TestClient(app).get("/api/auth/me", headers={"Authorization": f"Bearer {expired}"}).status_code == 401


def test_token_signed_with_other_key_or_alg_none_rejected(client):
    import jwt, time
    register(client)
    with SessionLocal() as db:
        uid = db.query(User).one().id
    payload = {"sub": uid, "type": "access", "tv": 0, "iat": int(time.time()), "exp": int(time.time()) + 600}
    forged = jwt.encode(payload, "x" * 48, algorithm="HS256")
    assert TestClient(app).get("/api/auth/me", headers={"Authorization": f"Bearer {forged}"}).status_code == 401
    none = jwt.encode(payload, None, algorithm="none")
    assert TestClient(app).get("/api/auth/me", headers={"Authorization": f"Bearer {none}"}).status_code == 401


def test_forgot_and_reset_password_flow(client):
    register(client)
    c = TestClient(app)
    r1 = c.post("/api/auth/forgot-password", json={"email": "alice@example.com"})
    r2 = c.post("/api/auth/forgot-password", json={"email": "ghost@example.com"})
    assert r1.status_code == r2.status_code == 202 and r1.json() == r2.json()  # no account enumeration
    tok = token_from_outbox("reset")
    assert c.post("/api/auth/reset-password", json={"token": tok, "new_password": "weak"}).status_code == 422
    assert c.post("/api/auth/reset-password", json={"token": tok, "new_password": "BrandNewPassw0rd"}).status_code == 200
    assert c.post("/api/auth/reset-password", json={"token": tok, "new_password": "AnotherPassw0rd1"}).status_code == 400  # single use
    assert c.post("/api/auth/login", json={"email": "alice@example.com", "password": PASSWORD}).status_code == 401
    assert c.post("/api/auth/login", json={"email": "alice@example.com", "password": "BrandNewPassw0rd"}).status_code == 200
    assert client.get("/api/auth/me").status_code == 401  # old session revoked by the reset


def test_reset_token_expiry(client):
    from datetime import timedelta
    from app.models import EmailToken
    from app.core.security import utcnow
    register(client)
    TestClient(app).post("/api/auth/forgot-password", json={"email": "alice@example.com"})
    tok = token_from_outbox("reset")
    with SessionLocal() as db:
        row = db.query(EmailToken).filter_by(purpose="reset").one()
        row.expires_at = utcnow() - timedelta(minutes=1)
        db.commit()
    assert TestClient(app).post("/api/auth/reset-password", json={"token": tok, "new_password": "BrandNewPassw0rd"}).status_code == 400


def test_email_verification(client):
    register(client)
    assert client.get("/api/auth/me").json()["email_verified"] is False
    tok = token_from_outbox("verify")
    assert client.post("/api/auth/verify-email", json={"token": tok}).status_code == 200
    assert client.get("/api/auth/me").json()["email_verified"] is True
    assert client.post("/api/auth/verify-email", json={"token": tok}).status_code == 400


def test_require_email_verification_blocks_login(client):
    register(client)
    s = get_settings()
    s.require_email_verification = True
    try:
        assert TestClient(app).post("/api/auth/login", json={"email": "alice@example.com", "password": PASSWORD}).status_code == 403
    finally:
        s.require_email_verification = False


def test_change_password_revokes_other_sessions(make_client):
    a = make_client()
    other = TestClient(app)
    assert other.post("/api/auth/login", json={"email": "alice@example.com", "password": PASSWORD}).status_code == 200
    r = a.post("/api/auth/change-password", json={"current_password": "WrongOne12345", "new_password": "NewPassw0rd!!"}, headers=csrf_headers(a))
    assert r.status_code == 400
    r = a.post("/api/auth/change-password", json={"current_password": PASSWORD, "new_password": "NewPassw0rd!!"}, headers=csrf_headers(a))
    assert r.status_code == 200
    assert a.get("/api/auth/me").status_code == 200       # current session continues
    assert other.get("/api/auth/me").status_code == 401   # other device signed out


def test_account_deletion_removes_all_data(make_client):
    from tests.conftest import LOW
    a = make_client()
    a.post("/api/predictions", json={"inputs": LOW, "save": True, "consent_to_store": True}, headers=csrf_headers(a))
    assert a.request("DELETE", "/api/users/account", json={"password": "WrongOne12345", "confirm": "DELETE"}, headers=csrf_headers(a)).status_code == 400
    r = a.request("DELETE", "/api/users/account", json={"password": PASSWORD, "confirm": "DELETE"}, headers=csrf_headers(a))
    assert r.status_code == 200
    with SessionLocal() as db:
        from app.models import Assessment
        assert db.query(User).count() == 0 and db.query(Assessment).count() == 0 and db.query(RefreshToken).count() == 0
        assert db.query(AuditLog).filter_by(action="account_deleted").count() == 1
    assert a.get("/api/auth/me").status_code == 401


def test_google_upsert_logic():
    from fastapi import HTTPException
    from app.services.google import upsert_google_user
    import pytest
    with SessionLocal() as db:
        u = upsert_google_user(db, {"sub": "g1", "email": "G@example.com", "email_verified": True, "name": "Gina"})
        assert u.email == "g@example.com" and u.email_verified and u.password_hash is None
        assert upsert_google_user(db, {"sub": "g1", "email": "g@example.com", "email_verified": True}).id == u.id
        with pytest.raises(HTTPException):
            upsert_google_user(db, {"sub": "g2", "email": "x@example.com", "email_verified": False})
        db.add(User(email="pw@example.com", full_name="Pw", password_hash="x", email_verified=True))
        db.commit()
        linked = upsert_google_user(db, {"sub": "g3", "email": "pw@example.com", "email_verified": True})
        assert linked.google_sub == "g3" and linked.password_hash == "x"


def test_google_login_not_configured(client):
    r = client.get("/api/auth/google/login", follow_redirects=False)
    assert r.status_code == 302 and "error=google_not_configured" in r.headers["location"]


# ---------------------------------------------------------------- regressions for the broken-auth report
def test_blank_secret_key_in_env_file_falls_back_and_tokens_work(monkeypatch):
    """`SECRET_KEY=` (as copied from .env.example) used to make JWT signing raise -> HTTP 500 on login/register."""
    from app.core.config import INSECURE_DEFAULT_SECRET, Settings
    from app.core.security import create_access_token, decode_access_token
    monkeypatch.setenv("SECRET_KEY", "")
    assert Settings().secret_key == INSECURE_DEFAULT_SECRET
    monkeypatch.setenv("SECRET_KEY", "x" * 40)
    tok = create_access_token("u1", "USER", 0)
    assert decode_access_token(tok)["sub"] == "u1"


def test_blank_optional_settings_become_none(monkeypatch):
    from app.core.config import Settings
    for k in ("GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET", "GOOGLE_REDIRECT_URI", "SMTP_HOST"):
        monkeypatch.setenv(k, "")
    s = Settings()
    assert s.google_redirect_uri is None and s.smtp_host is None and not s.google_enabled


def test_register_confirm_password(client):
    base = {"email": "c@example.com", "password": PASSWORD, "full_name": "Cee Example", "accept_terms": True}
    r = client.post("/api/auth/register", json={**base, "confirm_password": "Different123"})
    assert r.status_code == 422
    assert client.post("/api/auth/register", json={**base, "confirm_password": PASSWORD}).status_code == 201


def test_google_routes_redirect_with_readable_codes_when_unconfigured(client):
    r = client.get("/api/auth/google/login", follow_redirects=False)
    assert r.status_code == 302 and r.headers["location"].endswith("/login?error=google_not_configured")
    r = client.get("/api/auth/google/callback?error=access_denied", follow_redirects=False)
    assert r.status_code == 302 and "error=google_not_configured" in r.headers["location"]


def test_google_cancelled_and_bad_state(client, monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "google_client_id", "id"); monkeypatch.setattr(s, "google_client_secret", "secret")
    r = client.get("/api/auth/google/callback?error=access_denied", follow_redirects=False)
    assert "error=google_cancelled" in r.headers["location"]
    r = client.get("/api/auth/google/callback?code=abc&state=forged", follow_redirects=False)
    assert "error=google_" in r.headers["location"] and "dashboard" not in r.headers["location"]
    assert client.get("/api/auth/me").status_code == 401  # no session was created


def test_google_link_to_unverified_password_account_drops_the_password(client):
    """Pre-registration hijack: attacker registers victim@x with a password; victim later uses Google."""
    from app.db import SessionLocal
    from app.models import User
    from app.services.google import upsert_google_user
    register(client, "victim@example.com", "Victim")
    with SessionLocal() as db:
        u = upsert_google_user(db, {"sub": "g-1", "email": "victim@example.com", "email_verified": True, "name": "Victim"})
        assert u.password_hash is None and u.email_verified and u.google_sub == "g-1"
    assert client.get("/api/auth/me").status_code == 401  # attacker's pre-existing session is dead
    r = TestClient(app).post("/api/auth/login", json={"email": "victim@example.com", "password": PASSWORD})
    assert r.status_code == 401
