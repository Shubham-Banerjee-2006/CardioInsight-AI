from fastapi.testclient import TestClient

from app.db import SessionLocal
from app.main import app
from app.models import AuditLog
from tests.conftest import LOW, csrf_headers

ADMIN_URLS = ["/api/admin/dashboard", "/api/admin/users", "/api/admin/audit-logs", "/api/admin/model-performance",
              "/api/admin/model-monitoring", "/api/admin/dataset-info", "/api/admin/system-health", "/api/admin/system-config"]


def test_admin_endpoints_forbidden_for_users_and_anonymous(make_client):
    u = make_client()
    anon = TestClient(app)
    for url in ADMIN_URLS:
        assert u.get(url).status_code == 403, url
        assert anon.get(url).status_code == 401, url
    assert u.patch("/api/admin/users/x", json={"is_active": False}, headers=csrf_headers(u)).status_code == 403


def test_admin_dashboard_and_pages(make_client):
    user = make_client("u@example.com", "Plain User")
    user.post("/api/predictions", json={"inputs": LOW, "save": True, "consent_to_store": True}, headers=csrf_headers(user))
    admin = make_client("root@example.com", "Root Admin", admin=True)
    for url in ADMIN_URLS:
        r = admin.get(url)
        assert r.status_code == 200, (url, r.text)
    d = admin.get("/api/admin/dashboard").json()
    assert d["total_users"] == 2 and d["saved_assessments"] == 1 and d["total_predictions"] == 1
    users = admin.get("/api/admin/users").json()
    assert users["total"] == 2 and all("password" not in str(u).lower() for u in users["items"])
    assert next(i for i in users["items"] if i["email"] == "u@example.com")["assessment_count"] == 1
    cfg = admin.get("/api/admin/system-config").json()
    assert "secret_key" not in cfg and "smtp_password" not in cfg and "database_url" not in cfg
    perf = admin.get("/api/admin/model-performance").json()
    assert perf["metrics"]["test"]["roc_auc"] > 0.9
    assert admin.get("/api/admin/model-monitoring").json()["drift"]["status"] == "insufficient_data"


def test_admin_cannot_read_individual_assessments(make_client):
    user = make_client("u@example.com", "Plain User")
    aid = user.post("/api/predictions", json={"inputs": LOW, "save": True, "consent_to_store": True}, headers=csrf_headers(user)).json()["id"]
    admin = make_client("root@example.com", "Root Admin", admin=True)
    assert admin.get(f"/api/predictions/{aid}").status_code == 404   # ownership applies to admins too
    assert admin.get(f"/api/reports/{aid}/pdf").status_code == 404
    assert not any("age" in str(i) for i in admin.get("/api/admin/audit-logs").json()["items"])


def test_admin_deactivate_user_blocks_access_and_is_audited(make_client):
    user = make_client("u@example.com", "Plain User")
    admin = make_client("root@example.com", "Root Admin", admin=True)
    uid = user.get("/api/auth/me").json()["id"]
    r = admin.patch(f"/api/admin/users/{uid}", json={"is_active": False}, headers=csrf_headers(admin))
    assert r.status_code == 200 and r.json()["is_active"] is False
    assert user.get("/api/auth/me").status_code == 401           # sessions revoked
    assert TestClient(app).post("/api/auth/login", json={"email": "u@example.com", "password": "Str0ngPassw0rd!"}).status_code == 403
    with SessionLocal() as db:
        assert db.query(AuditLog).filter_by(action="admin_user_deactivated").count() == 1
    me = admin.get("/api/auth/me").json()["id"]
    assert admin.patch(f"/api/admin/users/{me}", json={"is_active": False}, headers=csrf_headers(admin)).status_code == 409
    assert admin.patch(f"/api/admin/users/{uid}", json={"role": "SUPERUSER"}, headers=csrf_headers(admin)).status_code == 422


def test_role_cannot_be_self_escalated(make_client):
    u = make_client()
    uid = u.get("/api/auth/me").json()["id"]
    assert u.put("/api/users/profile", json={"full_name": "Alice", "role": "ADMIN"}, headers=csrf_headers(u)).status_code == 422
    assert u.patch(f"/api/admin/users/{uid}", json={"role": "ADMIN"}, headers=csrf_headers(u)).status_code == 403
    assert u.get("/api/auth/me").json()["role"] == "USER"
