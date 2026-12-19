"""Email delivery + verification lifecycle.

The Resend REST API is replaced by ``httpx.MockTransport`` so these tests exercise our real request/response handling
(headers, payload, retries, error mapping) WITHOUT touching the network. They cannot prove that a real inbox received a
message: that needs a real RESEND_API_KEY and a verified sending domain (see docs/resend-setup.md).
"""
import json
import logging
import re
import subprocess
import sys
from datetime import timedelta
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.core.security import utcnow
from app.db import SessionLocal
from app.main import app
from app.models import AuditLog, EmailToken, User
from app.services import email as mail
from tests.conftest import PASSWORD, csrf_headers, register

KEY = "re_test_SUPERSECRETKEY123456"
BACKEND_DIR = Path(__file__).resolve().parent.parent


class FakeResend:
    """Programmable stand-in for api.resend.com. ``script`` is a list of responses/exceptions, consumed in order
    (the last one repeats)."""

    def __init__(self, *script):
        self.script, self.requests = list(script), []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        step = self.script[min(len(self.requests) - 1, len(self.script) - 1)]
        if isinstance(step, Exception):
            raise step
        status, body = step
        return httpx.Response(status, json=body)

    @property
    def last_json(self):
        return json.loads(self.requests[-1].content)


OK = (200, {"id": "49a3999c-0ce1-4ea6-ab68-afcd6dc2e794"})


@pytest.fixture
def resend(monkeypatch):
    """Configure Resend and install a fake transport; returns a function to set the scripted responses."""
    s = get_settings()
    monkeypatch.setattr(s, "resend_api_key", KEY)
    monkeypatch.setattr(s, "email_from", "CardioInsight AI <no-reply@cardio.example>")
    monkeypatch.setattr(s, "verification_resend_cooldown_seconds", 60)
    monkeypatch.setattr(mail, "_sleep", lambda _s: None)

    def install(*script):
        fake = FakeResend(*script)
        monkeypatch.setattr(mail, "_TRANSPORT", httpx.MockTransport(fake))
        return fake

    return install


def latest_token_from_requests(fake: FakeResend) -> str:
    return re.search(r"token=([\w\-]+)", fake.last_json["text"]).group(1)


# ------------------------------------------------------------------ provider behaviour
def test_resend_success_sends_correct_request(resend):
    fake = resend(OK)
    res = mail.send_email("bob@example.com", "Hi", "plain", "<p>html</p>", idempotency_key="k1")
    assert res.ok and res.status == "sent" and res.provider == "resend" and res.message_id
    req = fake.requests[0]
    assert str(req.url) == "https://api.resend.com/emails" and req.method == "POST"
    assert req.headers["authorization"] == f"Bearer {KEY}" and req.headers["idempotency-key"] == "k1"
    assert fake.last_json == {"from": "CardioInsight AI <no-reply@cardio.example>", "to": ["bob@example.com"],
                              "subject": "Hi", "text": "plain", "html": "<p>html</p>"}


@pytest.mark.parametrize("status,body", [
    (401, {"name": "validation_error", "message": "API key is invalid"}),
    (403, {"name": "validation_error", "message": "You can only send testing emails to your own email address"}),
    (422, {"name": "validation_error", "message": "Invalid `from` field"}),
])
def test_resend_client_errors_are_failures_and_not_retried(resend, status, body):
    fake = resend((status, body))
    res = mail.send_email("bob@example.com", "Hi", "t")
    assert res.status == "failed" and not res.ok and not res.retryable
    assert len(fake.requests) == 1  # client errors are never retried


def test_resend_retries_rate_limit_then_succeeds_with_same_idempotency_key(resend):
    fake = resend((429, {"name": "rate_limit_exceeded", "message": "slow down"}), OK)
    res = mail.send_email("bob@example.com", "Hi", "t", idempotency_key="same-key")
    assert res.ok and len(fake.requests) == 2
    assert {r.headers["idempotency-key"] for r in fake.requests} == {"same-key"}  # a retry can never double-send


def test_resend_server_error_twice_is_failure(resend):
    fake = resend((500, {"message": "boom"}))
    res = mail.send_email("bob@example.com", "Hi", "t")
    assert res.status == "failed" and res.retryable and len(fake.requests) == 2


def test_resend_timeout_is_failure(resend):
    resend(httpx.ConnectTimeout("timed out"))
    res = mail.send_email("bob@example.com", "Hi", "t")
    assert res.status == "failed" and "ConnectTimeout" in res.reason


def test_resend_2xx_without_message_id_is_not_success(resend):
    resend((200, {}))
    assert mail.send_email("bob@example.com", "Hi", "t").status == "failed"


def test_no_secrets_or_addresses_or_links_in_logs(resend, caplog):
    resend((401, {"name": "validation_error", "message": "API key is invalid"}))
    caplog.set_level(logging.DEBUG)
    mail.verification_email("victim.person@example.com", "Vic", "SECRET-TOKEN-ABCDEFGHIJ")
    text = caplog.text
    assert KEY not in text and "victim.person@example.com" not in text and "SECRET-TOKEN-ABCDEFGHIJ" not in text
    assert "resend delivery failed" in text and "example.com" in text  # only the domain is logged


def test_dev_console_mode_never_reports_sent():
    res = mail.send_email("a@example.com", "Hi", "t")  # test env: no provider configured
    assert res.status == "console" and not res.ok and mail.OUTBOX


def test_production_without_provider_is_not_configured(monkeypatch):
    monkeypatch.setattr(get_settings(), "environment", "production")
    res = mail.send_email("a@example.com", "Hi", "t")
    assert res.status == "not_configured" and not res.ok and not mail.OUTBOX


def test_verification_email_content(resend):
    fake = resend(OK)
    mail.verification_email("a@example.com", "<b>Eve</b>", "tok123456789")
    j = fake.last_json
    assert "http://localhost:5173/verify-email?token=tok123456789" in j["text"]
    assert "&lt;b&gt;Eve&lt;/b&gt;" in j["html"] and "<b>Eve</b>" not in j["html"]  # name is HTML-escaped


# ------------------------------------------------------------------ registration
def test_register_reports_sent_only_when_provider_accepts(resend, client):
    resend(OK)
    r = register(client)
    assert r.json()["verification_email"] == "sent"


def test_register_with_failing_provider_still_creates_account_but_says_failed(resend, client):
    resend((401, {"message": "API key is invalid"}))
    r = register(client)
    assert r.status_code == 201 and r.json()["verification_email"] == "failed"
    assert client.get("/api/auth/me").status_code == 200  # account + session exist
    with SessionLocal() as db:
        assert db.query(EmailToken).count() == 0  # the undelivered token was discarded


def test_register_in_unconfigured_production_reports_not_configured(monkeypatch, client):
    monkeypatch.setattr(get_settings(), "environment", "production")
    assert register(client).json()["verification_email"] == "not_configured"


def test_register_in_dev_console_mode_reports_console(client):
    assert register(client).json()["verification_email"] == "console"


# ------------------------------------------------------------------ resend (signed-in)
def test_resend_never_claims_success_on_provider_error(resend, client):
    resend(OK)
    register(client)
    with SessionLocal() as db:  # clear the cooldown started by the registration email
        db.query(EmailToken).update({EmailToken.created_at: utcnow() - timedelta(minutes=5)})
        db.commit()
    resend((403, {"message": "domain is not verified"}))
    r = client.post("/api/auth/resend-verification", headers=csrf_headers(client))
    assert r.status_code == 502 and "could not send" in r.json()["detail"].lower()
    assert "delivery" not in r.json()


def test_resend_success_and_cooldown(resend, client):
    fake = resend(OK)
    register(client)
    r = client.post("/api/auth/resend-verification", headers=csrf_headers(client))
    assert r.status_code == 429 and int(r.headers["retry-after"]) > 0  # registration mail was just sent
    with SessionLocal() as db:
        db.query(EmailToken).update({EmailToken.created_at: utcnow() - timedelta(minutes=5)})
        db.commit()
    r = client.post("/api/auth/resend-verification", headers=csrf_headers(client))
    assert r.status_code == 202 and r.json()["delivery"] == "sent" and len(fake.requests) == 2
    r = client.post("/api/auth/resend-verification", headers=csrf_headers(client))
    assert r.status_code == 429  # cooldown applies again


def test_failed_send_does_not_start_cooldown(resend, client):
    resend(OK)
    register(client)
    with SessionLocal() as db:
        db.query(EmailToken).update({EmailToken.created_at: utcnow() - timedelta(minutes=5)})
        db.commit()
    resend((500, {"message": "down"}))
    assert client.post("/api/auth/resend-verification", headers=csrf_headers(client)).status_code == 502
    fake = resend(OK)  # provider recovers: the user can retry IMMEDIATELY (the failure did not start a cooldown)
    r = client.post("/api/auth/resend-verification", headers=csrf_headers(client))
    assert r.status_code == 202 and r.json()["delivery"] == "sent" and len(fake.requests) == 1


def test_old_link_is_invalidated_only_after_new_one_is_delivered(resend, client):
    fake = resend(OK)
    register(client)
    first = latest_token_from_requests(fake)
    with SessionLocal() as db:
        db.query(EmailToken).update({EmailToken.created_at: utcnow() - timedelta(minutes=5)})
        db.commit()
    resend((401, {"message": "bad key"}))
    assert client.post("/api/auth/resend-verification", headers=csrf_headers(client)).status_code == 502
    r = TestClient(app).post("/api/auth/verify-email", json={"token": first})
    assert r.status_code == 200  # still valid: the failed resend did not kill it


def test_resend_after_successful_resend_supersedes_previous_link(resend, client):
    fake = resend(OK)
    register(client)
    first = latest_token_from_requests(fake)
    with SessionLocal() as db:
        db.query(EmailToken).update({EmailToken.created_at: utcnow() - timedelta(minutes=5)})
        db.commit()
    assert client.post("/api/auth/resend-verification", headers=csrf_headers(client)).status_code == 202
    second = latest_token_from_requests(fake)
    assert first != second
    r = TestClient(app).post("/api/auth/verify-email", json={"token": first})
    assert r.status_code == 400 and r.headers["x-error-code"] == "token_used"
    assert TestClient(app).post("/api/auth/verify-email", json={"token": second}).status_code == 200


def test_resend_when_already_verified(resend, client):
    fake = resend(OK)
    register(client)
    client.post("/api/auth/verify-email", json={"token": latest_token_from_requests(fake)})
    n = len(fake.requests)
    r = client.post("/api/auth/resend-verification", headers=csrf_headers(client))
    assert r.status_code == 200 and r.json()["delivery"] == "already_verified" and len(fake.requests) == n


def test_resend_in_dev_console_mode_says_nothing_was_sent(client):
    register(client)
    with SessionLocal() as db:
        db.query(EmailToken).update({EmailToken.created_at: utcnow() - timedelta(minutes=5)})
        db.commit()
    r = client.post("/api/auth/resend-verification", headers=csrf_headers(client))
    assert r.status_code == 202 and r.json()["delivery"] == "console" and "nothing was actually sent" in r.json()["detail"]


def test_resend_in_unconfigured_production_is_503(monkeypatch, client):
    register(client)
    monkeypatch.setattr(get_settings(), "environment", "production")
    r = client.post("/api/auth/resend-verification", headers=csrf_headers(client))
    assert r.status_code == 503 and "not configured" in r.json()["detail"].lower()


def test_resend_requires_authentication():
    assert TestClient(app).post("/api/auth/resend-verification").status_code == 401


def test_resend_is_rate_limited_per_ip(client, monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "rate_limit_enabled", True)
    monkeypatch.setattr(s, "verification_resend_cooldown_seconds", 0)
    register(client)
    codes = [client.post("/api/auth/resend-verification", headers=csrf_headers(client)).status_code for _ in range(5)]
    assert 429 in codes


# ------------------------------------------------------------------ verification links
def test_verification_flow_updates_database_and_me(resend, client):
    fake = resend(OK)
    register(client)
    tok = latest_token_from_requests(fake)
    assert client.get("/api/auth/me").json()["email_verified"] is False
    r = TestClient(app).post("/api/auth/verify-email", json={"token": tok})  # e.g. opened in another browser
    assert r.status_code == 200
    assert client.get("/api/auth/me").json()["email_verified"] is True
    with SessionLocal() as db:
        assert db.query(User).one().email_verified is True


def test_verification_token_cannot_be_reused(resend, client):
    fake = resend(OK)
    register(client)
    tok = latest_token_from_requests(fake)
    assert client.post("/api/auth/verify-email", json={"token": tok}).status_code == 200
    r = client.post("/api/auth/verify-email", json={"token": tok})
    assert r.status_code == 400 and r.headers["x-error-code"] == "token_used" and "already been used" in r.json()["detail"]


def test_verification_token_expires(resend, client):
    fake = resend(OK)
    register(client)
    tok = latest_token_from_requests(fake)
    with SessionLocal() as db:
        db.query(EmailToken).update({EmailToken.expires_at: utcnow() - timedelta(seconds=1)})
        db.commit()
    r = client.post("/api/auth/verify-email", json={"token": tok})
    assert r.status_code == 400 and r.headers["x-error-code"] == "token_expired" and "expired" in r.json()["detail"]
    assert client.get("/api/auth/me").json()["email_verified"] is False  # an expired link verifies nothing


def test_garbage_verification_token(client):
    r = client.post("/api/auth/verify-email", json={"token": "x" * 40})
    assert r.status_code == 400 and r.headers["x-error-code"] == "token_invalid"


def test_reset_token_cannot_verify_email_and_vice_versa(resend, client):
    fake = resend(OK)
    register(client)
    vtok = latest_token_from_requests(fake)
    assert client.post("/api/auth/reset-password", json={"token": vtok, "new_password": "BrandNewPassw0rd"}).status_code == 400
    c2 = TestClient(app)
    c2.post("/api/auth/forgot-password", json={"email": "alice@example.com"})
    rtok = latest_token_from_requests(fake)
    assert c2.post("/api/auth/verify-email", json={"token": rtok}).status_code == 400


def test_tokens_are_stored_hashed_unique_and_long(resend, client):
    fake = resend(OK)
    register(client)
    tok = latest_token_from_requests(fake)
    assert len(tok) >= 60
    with SessionLocal() as db:
        row = db.query(EmailToken).one()
        assert row.token_hash != tok and tok not in row.token_hash and len(row.token_hash) == 64
        from app.api.deps import aware
        assert row.created_at is not None and aware(row.expires_at) > utcnow()


# ------------------------------------------------------------------ public resend + login gate
def test_require_verification_login_gives_machine_readable_code(client, monkeypatch):
    register(client)
    monkeypatch.setattr(get_settings(), "require_email_verification", True)
    r = TestClient(app).post("/api/auth/login", json={"email": "alice@example.com", "password": PASSWORD})
    assert r.status_code == 403 and r.headers["x-error-code"] == "email_not_verified"


def test_public_resend_is_enumeration_safe_and_only_mails_unverified_accounts(resend, client):
    fake = resend(OK)
    register(client)
    register(TestClient(app), "done@example.com", "Done Person")
    with SessionLocal() as db:
        db.query(User).filter_by(email="done@example.com").update({User.email_verified: True})
        db.query(EmailToken).update({EmailToken.created_at: utcnow() - timedelta(minutes=5)})
        db.commit()
    n0, anon = len(fake.requests), TestClient(app)
    bodies = []
    for email in ("alice@example.com", "done@example.com", "ghost@example.com"):
        r = anon.post("/api/auth/resend-verification/public", json={"email": email})
        assert r.status_code == 202
        bodies.append(r.json())
    assert bodies[0] == bodies[1] == bodies[2]
    assert len(fake.requests) - n0 == 1 and fake.last_json["to"] == ["alice@example.com"]
    # cooldown also applies to the public endpoint
    anon.post("/api/auth/resend-verification/public", json={"email": "alice@example.com"})
    assert len(fake.requests) - n0 == 1


def test_forgot_password_unconfigured_production_is_503_but_failures_stay_generic(resend, client, monkeypatch):
    resend((500, {"message": "down"}))
    register(client)
    r = TestClient(app).post("/api/auth/forgot-password", json={"email": "alice@example.com"})
    assert r.status_code == 202 and "If an account exists" in r.json()["detail"]  # no enumeration even when delivery fails
    monkeypatch.setattr(get_settings(), "resend_api_key", None)
    monkeypatch.setattr(get_settings(), "environment", "production")
    assert TestClient(app).post("/api/auth/forgot-password", json={"email": "alice@example.com"}).status_code == 503


def test_audit_log_records_delivery_outcome_without_secrets(resend, client):
    resend(OK)
    register(client)
    with SessionLocal() as db:
        db.query(EmailToken).update({EmailToken.created_at: utcnow() - timedelta(minutes=5)})
        db.commit()
    resend((401, {"message": "bad key"}))
    client.post("/api/auth/resend-verification", headers=csrf_headers(client))
    with SessionLocal() as db:
        rows = db.query(AuditLog).filter(AuditLog.action.like("verification_email_%")).all()
        assert [r.action for r in rows] == ["verification_email_failed"] and rows[0].success is False
        assert KEY not in json.dumps([r.detail for r in rows])


# ------------------------------------------------------------------ privacy (extends test_user_data_isolation)
def test_client_supplied_user_ids_are_ignored(make_client):
    from tests.conftest import LOW
    a, b = make_client("a@example.com", "Aaa Aaa"), make_client("b@example.com", "Bbb Bbb")
    r = a.post("/api/predictions", json={"inputs": LOW, "save": True, "consent_to_store": True}, headers=csrf_headers(a))
    assert r.status_code == 201, r.text
    assert a.get("/api/predictions").json()["total"] == 1  # A really has a saved record
    a_user = a.get("/api/auth/me").json()["id"]
    # B cannot read A's data by passing A's id in any position
    assert b.get(f"/api/predictions?user_id={a_user}").json()["total"] == 0
    assert b.get(f"/api/predictions/stats?user_id={a_user}").json()["total_assessments"] == 0
    r = b.post("/api/predictions", json={"inputs": LOW, "save": True, "consent_to_store": True, "user_id": a_user},
               headers=csrf_headers(b))
    assert r.status_code == 422 and "user_id" in str(r.json())  # unknown field rejected (no mass assignment)
    assert b.get("/api/auth/me").json()["id"] != a_user


# ------------------------------------------------------------------ migration safety
def test_migration_0002_preserves_existing_data(tmp_path):
    """Upgrade a database that already holds users/tokens at revision 0001 and prove nothing is lost."""
    import sqlite3
    db_file = tmp_path / "prod_like.db"
    env = {**__import__("os").environ, "DATABASE_URL": f"sqlite:///{db_file}", "ENVIRONMENT": "development",
           "SECRET_KEY": "m" * 48, "LOG_JSON": "false", "LOG_LEVEL": "ERROR"}

    def alembic(*args):
        return subprocess.run([sys.executable, "-m", "alembic", *args], cwd=BACKEND_DIR, env=env, capture_output=True, text=True)

    r = alembic("upgrade", "0001")
    assert r.returncode == 0, r.stderr
    con = sqlite3.connect(db_file)
    con.execute("INSERT INTO users (id,email,full_name,role,is_active,email_verified,token_version,failed_logins,created_at) "
                "VALUES ('u1','old@example.com','Old User','USER',1,0,0,0,'2026-01-01 00:00:00')")
    con.execute("INSERT INTO email_tokens (id,user_id,purpose,token_hash,expires_at) VALUES ('t1','u1','verify','h1','2999-01-01 00:00:00')")
    con.commit(); con.close()

    r = alembic("upgrade", "head")
    assert r.returncode == 0, r.stderr
    con = sqlite3.connect(db_file)
    assert con.execute("SELECT email, full_name FROM users").fetchall() == [("old@example.com", "Old User")]
    assert con.execute("SELECT id, created_at FROM email_tokens").fetchall() == [("t1", None)]  # old rows untouched (NULL)
    assert "created_at" in [c[1] for c in con.execute("PRAGMA table_info(email_tokens)")]
    con.close()
    # downgrade is also clean
    assert alembic("downgrade", "0001").returncode == 0
