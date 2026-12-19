"""Google OAuth 2.0 / OpenID Connect flow, end to end, against a REAL local OpenID provider.

``FakeIdP`` is an actual HTTP server (discovery document, JWKS, token endpoint, RS256-signed ID tokens, client
authentication, single-use codes, redirect-URI and PKCE checks). Authlib talks to it over HTTP and performs its genuine
state / nonce / PKCE / signature / issuer / audience / expiry validation. Only the identity provider is simulated:
these tests do NOT prove that your Google Cloud credentials are right. That needs a real Google round trip (see
docs/google-oauth-setup.md).
"""
import base64
import hashlib
import json
import secrets
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.db import SessionLocal
from app.main import app
from app.models import AuditLog, User
from app.services.google import oauth, register_google
from tests.conftest import LOW, PASSWORD, csrf_headers, register

CLIENT_ID = "test-client-id.apps.googleusercontent.com"
CLIENT_SECRET = "GOCSPX-test-secret-value"
FRONTEND = "http://localhost:5173"
CALLBACK = f"{FRONTEND}/api/auth/google/callback"


class FakeIdP:
    def __init__(self):
        self.key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        self.evil_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        self.kid = "kid-1"
        self.codes: dict[str, dict] = {}
        self.token_requests: list[dict] = []
        idp = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):  # silence
                pass

            def _json(self, status, body):
                data = json.dumps(body).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self):
                if self.path == "/.well-known/openid-configuration":
                    self._json(200, {"issuer": idp.base, "authorization_endpoint": f"{idp.base}/authorize",
                                     "token_endpoint": f"{idp.base}/token", "jwks_uri": f"{idp.base}/jwks",
                                     "response_types_supported": ["code"], "subject_types_supported": ["public"],
                                     "id_token_signing_alg_values_supported": ["RS256"],
                                     "code_challenge_methods_supported": ["S256"]})
                elif self.path == "/jwks":
                    jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(idp.key.public_key()))
                    jwk.update(kid=idp.kid, use="sig", alg="RS256")
                    self._json(200, {"keys": [jwk]})
                else:
                    self._json(404, {"error": "not_found"})

            def do_POST(self):
                if self.path != "/token":
                    return self._json(404, {"error": "not_found"})
                form = {k: v[0] for k, v in parse_qs(self.rfile.read(int(self.headers["Content-Length"])).decode()).items()}
                cid, secret = form.get("client_id"), form.get("client_secret")
                auth = self.headers.get("Authorization", "")
                if auth.startswith("Basic "):
                    cid, _, secret = base64.b64decode(auth[6:]).decode().partition(":")
                idp.token_requests.append({**form, "_client_id": cid, "_client_secret": secret})
                if cid != CLIENT_ID or secret != CLIENT_SECRET:
                    return self._json(401, {"error": "invalid_client", "error_description": "Unauthorized"})
                entry = idp.codes.get(form.get("code", ""))
                if not entry or entry["used"] or form.get("grant_type") != "authorization_code":
                    return self._json(400, {"error": "invalid_grant", "error_description": "Bad Request"})
                entry["used"] = True
                if form.get("redirect_uri") != entry["redirect_uri"]:
                    return self._json(400, {"error": "redirect_uri_mismatch"})
                if entry.get("challenge"):  # PKCE S256
                    digest = hashlib.sha256(form.get("code_verifier", "").encode()).digest()
                    if base64.urlsafe_b64encode(digest).rstrip(b"=").decode() != entry["challenge"]:
                        return self._json(400, {"error": "invalid_grant", "error_description": "PKCE failed"})
                now = int(time.time())
                claims = {"iss": idp.base, "aud": CLIENT_ID, "sub": "google-sub-1", "email": "gina@example.com",
                          "email_verified": True, "name": "Gina Google", "iat": now, "exp": now + 3600,
                          "nonce": entry["nonce"], **entry["claims"]}
                signing_key = idp.evil_key if entry["forge"] else idp.key
                id_token = jwt.encode(claims, signing_key, algorithm="RS256", headers={"kid": idp.kid})
                self._json(200, {"access_token": "at-" + secrets.token_hex(8), "token_type": "Bearer", "expires_in": 3600,
                                 "id_token": id_token, "scope": "openid email profile"})

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def grant(self, authorize_query: dict, forge=False, **claims) -> str:
        """Simulate the user approving at Google: mint a single-use code bound to this request's nonce/redirect/PKCE."""
        code = secrets.token_urlsafe(16)
        self.codes[code] = {"nonce": authorize_query["nonce"][0], "redirect_uri": authorize_query["redirect_uri"][0],
                            "challenge": authorize_query.get("code_challenge", [None])[0], "claims": claims,
                            "forge": forge, "used": False}
        return code

    def stop(self):
        self.server.shutdown()
        self.server.server_close()


@pytest.fixture(scope="module")
def idp():
    p = FakeIdP()
    yield p
    p.stop()


@pytest.fixture
def google(idp, monkeypatch):
    """Enable Google sign-in pointed at the local provider, with the redirect-URI fallback (no GOOGLE_REDIRECT_URI)."""
    s = get_settings()
    monkeypatch.setattr(s, "google_client_id", CLIENT_ID)
    monkeypatch.setattr(s, "google_client_secret", CLIENT_SECRET)
    monkeypatch.setattr(s, "google_redirect_uri", None)
    idp.codes.clear(); idp.token_requests.clear()
    register_google(CLIENT_ID, CLIENT_SECRET, metadata_url=f"{idp.base}/.well-known/openid-configuration", overwrite=True)
    yield idp
    oauth._registry.pop("google", None)
    oauth._clients.pop("google", None)


def start(client: TestClient) -> dict:
    r = client.get("/api/auth/google/login", follow_redirects=False)
    assert r.status_code == 302, r.text
    return parse_qs(urlparse(r.headers["location"]).query)


def finish(client: TestClient, code: str, state: str):
    return client.get(f"/api/auth/google/callback?code={code}&state={state}", follow_redirects=False)


def error_of(r) -> str:
    assert r.status_code == 302
    loc = r.headers["location"]
    assert "/dashboard" not in loc
    return parse_qs(urlparse(loc).query)["error"][0]


# ------------------------------------------------------------------ authorization request
def test_authorization_redirect_is_correct_and_leaks_no_secret(google, client):
    r = client.get("/api/auth/google/login", follow_redirects=False)
    loc, q = r.headers["location"], start(client)
    assert loc.startswith(f"{google.base}/authorize?")
    assert q["client_id"] == [CLIENT_ID] and q["response_type"] == ["code"]
    assert q["redirect_uri"] == [CALLBACK]                   # fallback = FRONTEND_URL + /api/auth/google/callback
    assert set(q["scope"][0].split()) == {"openid", "email", "profile"}
    assert q["state"][0] and q["nonce"][0] and q["code_challenge_method"] == ["S256"] and q["code_challenge"][0]
    assert q["prompt"] == ["select_account"]
    assert CLIENT_SECRET not in loc and "client_secret" not in loc  # the secret never reaches the browser


def test_explicit_redirect_uri_setting_is_used(google, client, monkeypatch):
    monkeypatch.setattr(get_settings(), "google_redirect_uri", "https://app.example.com/api/auth/google/callback")
    assert start(client)["redirect_uri"] == ["https://app.example.com/api/auth/google/callback"]


def test_each_login_gets_fresh_state_and_nonce(google):
    a, b = start(TestClient(app)), start(TestClient(app))
    assert a["state"] != b["state"] and a["nonce"] != b["nonce"]


# ------------------------------------------------------------------ happy paths
def test_new_google_user_is_created_and_signed_in(google, client):
    q = start(client)
    r = finish(client, google.grant(q), q["state"][0])
    assert r.status_code == 302 and r.headers["location"] == f"{FRONTEND}/dashboard"
    me = client.get("/api/auth/me")                          # session cookies were issued
    assert me.status_code == 200
    body = me.json()
    assert body["email"] == "gina@example.com" and body["full_name"] == "Gina Google"
    assert body["email_verified"] is True and body["google_linked"] is True and body["has_password"] is False
    assert body["role"] == "USER"
    # the token exchange was authenticated with the secret and the right redirect URI, server to server
    t = google.token_requests[-1]
    assert t["_client_secret"] == CLIENT_SECRET and t["redirect_uri"] == CALLBACK and t["code_verifier"]
    with SessionLocal() as db:
        assert db.query(User).count() == 1
        assert db.query(AuditLog).filter_by(action="login_google").count() == 1


def test_session_survives_refresh_and_logout_works(google, client):
    q = start(client)
    finish(client, google.grant(q), q["state"][0])
    assert client.get("/api/auth/me").status_code == 200
    assert client.post("/api/auth/refresh", headers=csrf_headers(client)).status_code == 200  # token rotation
    assert client.get("/api/auth/me").status_code == 200
    assert client.post("/api/auth/logout", headers=csrf_headers(client)).status_code == 200
    assert client.get("/api/auth/me").status_code == 401


def test_returning_google_user_is_not_duplicated(google):
    for _ in range(2):
        c = TestClient(app)
        q = start(c)
        assert finish(c, google.grant(q), q["state"][0]).headers["location"].endswith("/dashboard")
    with SessionLocal() as db:
        assert db.query(User).count() == 1


def test_google_login_links_existing_verified_password_account_and_keeps_data(google, make_client):
    a = make_client("gina@example.com", "Gina Pw")
    a.post("/api/predictions", json={"inputs": LOW, "save": True, "consent_to_store": True}, headers=csrf_headers(a))
    with SessionLocal() as db:
        db.query(User).update({User.email_verified: True}); db.commit()
        uid = db.query(User).one().id
    c = TestClient(app)
    q = start(c)
    assert finish(c, google.grant(q), q["state"][0]).headers["location"].endswith("/dashboard")
    me = c.get("/api/auth/me").json()
    assert me["id"] == uid and me["google_linked"] and me["has_password"]                # same account, password kept
    assert c.get("/api/predictions").json()["total"] == 1                                  # history intact
    assert TestClient(app).post("/api/auth/login", json={"email": "gina@example.com", "password": PASSWORD}).status_code == 200


def test_google_users_data_is_private(google, make_client):
    b = make_client("bob@example.com", "Bob Other")
    b.post("/api/predictions", json={"inputs": LOW, "save": True, "consent_to_store": True}, headers=csrf_headers(b))
    bid = b.get("/api/predictions").json()["items"][0]["id"]
    g = TestClient(app)
    q = start(g)
    finish(g, google.grant(q), q["state"][0])
    assert g.get("/api/predictions").json()["total"] == 0
    assert g.get(f"/api/predictions/{bid}").status_code == 404 and g.delete(f"/api/predictions/{bid}", headers=csrf_headers(g)).status_code == 404


# ------------------------------------------------------------------ user-cancelled, expired, invalid
def test_user_cancels_at_google(google, client):
    start(client)
    r = client.get("/api/auth/google/callback?error=access_denied&state=x", follow_redirects=False)
    assert error_of(r) == "google_cancelled" and client.get("/api/auth/me").status_code == 401


def test_other_google_side_errors(google, client):
    r = client.get("/api/auth/google/callback?error=server_error", follow_redirects=False)
    assert error_of(r) == "google_failed"


def test_forged_state_is_rejected(google, client):
    q = start(client)
    r = finish(client, google.grant(q), "forged-state")
    assert error_of(r) == "google_invalid_state" and client.get("/api/auth/me").status_code == 401
    assert not google.token_requests                        # rejected BEFORE any token exchange


def test_callback_without_the_state_cookie_is_rejected(google):
    q = start(TestClient(app))                              # flow started in one browser ...
    attacker = TestClient(app)                              # ... code delivered to a different one (login CSRF)
    r = finish(attacker, google.grant(q), q["state"][0])
    assert error_of(r) == "google_invalid_state" and attacker.get("/api/auth/me").status_code == 401


def test_state_is_single_use(google, client):
    q = start(client)
    code = google.grant(q)
    assert finish(client, code, q["state"][0]).headers["location"].endswith("/dashboard")
    c2 = TestClient(app)
    c2.cookies.update(client.cookies)                       # replay with the same cookies
    assert error_of(finish(c2, google.grant(q), q["state"][0])) in ("google_invalid_state", "google_failed")


def test_expired_session_state_means_sign_in_expired(google, client, monkeypatch):
    """The oauth_state session cookie lives 10 minutes. Simulate expiry by dropping it."""
    q = start(client)
    client.cookies.delete("oauth_state")
    assert error_of(finish(client, google.grant(q), q["state"][0])) == "google_invalid_state"


def test_expired_or_reused_authorization_code(google, client):
    q = start(client)
    assert error_of(finish(client, "code-that-never-existed", q["state"][0])) == "google_expired"
    q = start(client)
    code = google.grant(q)
    finish(client, code, q["state"][0])                     # first use succeeds
    c2 = TestClient(app)
    q2 = start(c2)
    google.codes[code]["nonce"] = q2["nonce"][0]
    assert error_of(finish(c2, code, q2["state"][0])) == "google_expired"   # same code again -> invalid_grant


def test_invalid_oauth_client_credentials(google, client, monkeypatch):
    register_google(CLIENT_ID, "WRONG-SECRET", metadata_url=f"{google.base}/.well-known/openid-configuration", overwrite=True)
    q = start(client)
    assert error_of(finish(client, google.grant(q), q["state"][0])) == "google_invalid_credentials"
    assert client.get("/api/auth/me").status_code == 401


def test_redirect_uri_mismatch_is_a_failure_not_a_login(google, client):
    q = start(client)
    q["redirect_uri"] = ["https://evil.example/cb"]         # code was bound to a different redirect URI
    assert error_of(finish(client, google.grant(q), q["state"][0])) == "google_failed"


def test_pkce_verifier_mismatch_is_rejected(google, client):
    q = start(client)
    q["code_challenge"] = ["A" * 43]                        # challenge does not match the verifier Authlib kept
    # Like real Google, the provider answers invalid_grant; the user is told to start over. No session either way.
    assert error_of(finish(client, google.grant(q), q["state"][0])) == "google_expired"
    assert client.get("/api/auth/me").status_code == 401


# ------------------------------------------------------------------ ID token verification (Authlib's real checks)
@pytest.mark.parametrize("name,kwargs", [
    ("wrong audience", {"claims": {"aud": "someone-elses-client-id"}}),
    ("other app's real token", {"claims": {"aud": "attacker-app", "azp": "attacker-app"}}),
    ("crafted: foreign aud, our azp", {"claims": {"aud": "attacker-app", "azp": CLIENT_ID}}),
    ("crafted: foreign aud list, our azp", {"claims": {"aud": ["attacker-app", "another-app"], "azp": CLIENT_ID}}),
    ("our aud but someone else's azp", {"claims": {"aud": [CLIENT_ID, "attacker-app"], "azp": "attacker-app"}}),
    ("wrong issuer", {"claims": {"iss": "https://evil.example"}}),
    ("expired", {"claims": {"exp": 1_000_000_000}}),
    ("wrong nonce", {"claims": {"nonce": "attacker-nonce"}}),
    ("forged signature", {"forge": True}),
])
def test_invalid_id_tokens_never_create_a_session(google, client, name, kwargs):
    q = start(client)
    claims = kwargs.get("claims", {})
    code = google.grant(q, forge=kwargs.get("forge", False), **claims)
    r = finish(client, code, q["state"][0])
    assert error_of(r) == "google_failed", name
    assert client.get("/api/auth/me").status_code == 401, name
    with SessionLocal() as db:
        assert db.query(User).count() == 0, name


def test_unverified_google_email_is_refused(google, client):
    q = start(client)
    assert error_of(finish(client, google.grant(q, email_verified=False), q["state"][0])) == "google_email_unverified"
    with SessionLocal() as db:
        assert db.query(User).count() == 0


def test_disabled_account_cannot_sign_in_with_google(google, client):
    c = TestClient(app)
    q = start(c)
    finish(c, google.grant(q), q["state"][0])
    with SessionLocal() as db:
        db.query(User).update({User.is_active: False}); db.commit()
    c2 = TestClient(app)
    q = start(c2)
    assert error_of(finish(c2, google.grant(q), q["state"][0])) == "account_disabled"


def test_pre_registration_hijack_is_neutralised_through_the_real_flow(google, client):
    """Attacker registers victim's email with a password; the real owner then signs in with Google."""
    register(client, "gina@example.com", "Attacker Pw")
    c = TestClient(app)
    q = start(c)
    assert finish(c, google.grant(q), q["state"][0]).headers["location"].endswith("/dashboard")
    assert client.get("/api/auth/me").status_code == 401    # attacker's pre-existing session was revoked
    assert TestClient(app).post("/api/auth/login", json={"email": "gina@example.com", "password": PASSWORD}).status_code == 401


# ------------------------------------------------------------------ discovery outage + configuration
def test_google_unreachable_gives_readable_error(client, monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "google_client_id", CLIENT_ID); monkeypatch.setattr(s, "google_client_secret", CLIENT_SECRET)
    register_google(CLIENT_ID, CLIENT_SECRET, metadata_url="http://127.0.0.1:9/.well-known/openid-configuration", overwrite=True)
    try:
        assert error_of(client.get("/api/auth/google/login", follow_redirects=False)) == "google_unavailable"
    finally:
        oauth._registry.pop("google", None); oauth._clients.pop("google", None)


def test_callback_redirect_target_is_never_user_controlled(google, client):
    q = start(client)
    r = client.get(f"/api/auth/google/callback?code={google.grant(q)}&state={q['state'][0]}&next=https://evil.example&redirect=https://evil.example",
                   follow_redirects=False)
    assert r.headers["location"] == f"{FRONTEND}/dashboard"


def test_secret_never_appears_in_any_response_or_log(google, client, caplog):
    caplog.set_level("DEBUG")
    q = start(client)
    r = finish(client, google.grant(q), q["state"][0])
    for resp in (r, client.get("/api/auth/me")):
        assert CLIENT_SECRET not in resp.text and CLIENT_SECRET not in str(dict(resp.headers))
    assert CLIENT_SECRET not in caplog.text


def test_effective_redirect_uri_and_startup_warnings(monkeypatch, caplog):
    from app.main import _warn_about_auth_configuration
    s = get_settings()
    assert s.effective_google_redirect_uri == CALLBACK
    monkeypatch.setattr(s, "environment", "production")
    monkeypatch.setattr(s, "google_client_id", CLIENT_ID); monkeypatch.setattr(s, "google_client_secret", CLIENT_SECRET)
    monkeypatch.setattr(s, "frontend_url", "https://app.vercel.app")
    monkeypatch.setattr(s, "google_redirect_uri", "https://cardio-api.onrender.com/api/auth/google/callback")  # the classic mistake
    _warn_about_auth_configuration(s)
    assert "differs from FRONTEND_URL host" in caplog.text and "EMAIL: no provider configured" in caplog.text
    caplog.clear()
    monkeypatch.setattr(s, "google_redirect_uri", None)
    _warn_about_auth_configuration(s)
    assert "differs from FRONTEND_URL host" not in caplog.text
