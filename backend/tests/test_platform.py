"""Model API, health, headers, schema/migration consistency."""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from fastapi.testclient import TestClient

from app.main import app
from tests.conftest import csrf_headers


def test_health_endpoints(client):
    assert client.get("/health").json() == {"status": "ok"}
    r = client.get("/health/ready")
    assert r.status_code == 200 and r.json()["checks"] == {"database": "ok", "model": "ok"}


def test_model_endpoints(make_client):
    anon = TestClient(app)
    info = anon.get("/api/model/info").json()
    assert info["available"] and len(info["features"]) == 20 and "synthetic" in info["dataset_note"]
    assert anon.get("/api/model/schema").json()["steps"][0]["id"] == "personal"
    assert anon.get("/api/model/metrics").status_code == 401
    c = make_client()
    m = c.get("/api/model/metrics").json()
    assert 0.9 < m["test"]["roc_auc"] <= 1 and "not clinical validation" in m["evaluation"]
    e = c.get("/api/model/explainability").json()
    assert e["importance"][0]["mean_abs_shap"] >= e["importance"][-1]["mean_abs_shap"] and e["samples"]


def test_security_headers_and_cors(client):
    r = client.get("/health")
    assert r.headers["x-content-type-options"] == "nosniff" and r.headers["x-frame-options"] == "DENY"
    assert "frame-ancestors 'none'" in r.headers["content-security-policy"] and r.headers["x-request-id"]
    ok = client.options("/api/auth/login", headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "POST"})
    assert ok.headers.get("access-control-allow-origin") == "http://localhost:5173"
    assert ok.headers.get("access-control-allow-credentials") == "true"
    bad = client.options("/api/auth/login", headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "POST"})
    assert "access-control-allow-origin" not in bad.headers


def test_no_stack_traces_or_internal_details(client):
    r = client.get("/api/does-not-exist")
    assert r.status_code == 404 and "Traceback" not in r.text
    r = client.post("/api/auth/login", content="{bad json", headers={"Content-Type": "application/json"})
    assert r.status_code == 422 and "Traceback" not in r.text


def test_openapi_docs_available(client):
    spec = client.get("/openapi.json").json()
    assert "/api/predictions" in spec["paths"] and "/api/reports/{assessment_id}/pdf" in spec["paths"]
    assert client.get("/docs").status_code == 200


def test_production_config_guard():
    from app.core.config import Settings
    import pytest
    with pytest.raises(RuntimeError):
        Settings(environment="production").validate_for_production()
    Settings(environment="production", secret_key="k" * 40, cookie_secure=True,
             database_url="postgresql://u:p@h/db").validate_for_production()


def test_alembic_migration_matches_models(tmp_path):
    """`alembic upgrade head` must create exactly the tables the models define."""
    from sqlalchemy import create_engine, inspect
    from app.db import Base
    url = f"sqlite:///{tmp_path}/mig.db"
    env = {**os.environ, "DATABASE_URL": url}
    backend = Path(__file__).resolve().parents[1]
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=backend, env=env, check=True, capture_output=True)
    insp = inspect(create_engine(url))
    tables = set(insp.get_table_names()) - {"alembic_version"}
    assert tables == set(Base.metadata.tables)
    for t, table in Base.metadata.tables.items():
        assert {c["name"] for c in insp.get_columns(t)} == {c.name for c in table.columns}, t
    subprocess.run([sys.executable, "-m", "alembic", "downgrade", "base"], cwd=backend, env=env, check=True, capture_output=True)
