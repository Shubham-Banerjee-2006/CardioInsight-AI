import pytest

from app.db import SessionLocal
from app.models import Assessment, PredictionEvent
from tests.conftest import HIGH, LOW, csrf_headers


def predict(c, inputs=LOW, save=True):
    return c.post("/api/predictions", json={"inputs": inputs, "save": save, "consent_to_store": save}, headers=csrf_headers(c))


def test_requires_auth():
    from fastapi.testclient import TestClient
    from app.main import app
    c = TestClient(app)
    assert c.post("/api/predictions", json={"inputs": LOW}).status_code == 401
    assert c.get("/api/predictions").status_code == 401


def test_prediction_low_vs_high_and_explanation(make_client):
    c = make_client()
    lo, hi = predict(c, LOW).json(), predict(c, HIGH).json()
    assert 0 <= lo["probability"] < 0.2 and hi["probability"] > 0.9
    assert lo["prediction"] == 0 and hi["prediction"] == 1
    ex = hi["explanation"]
    assert ex["method"] == "SHAP" and len(ex["contributions"]) == 20
    abs_sorted = [abs(x["shap"]) for x in ex["contributions"]]
    assert abs_sorted == sorted(abs_sorted, reverse=True)
    assert "emergency" not in lo["disclaimer"].lower() and "chest pain" in lo["emergency_notice"]
    assert "not a medical diagnosis" in lo["disclaimer"]
    assert "cause" in ex["note"].lower()


def test_explanations_are_additive_in_logit_space(make_client):
    """For the linear model SHAP values + base value must reproduce the logit of the probability."""
    import math
    from app.services.ml_service import get_model_service
    svc = get_model_service()
    if svc.bundle.calibrator is not None or type(svc.bundle.pipeline.named_steps["model"]).__name__ != "LogisticRegression":
        pytest.skip("additivity check is exact only for uncalibrated logistic regression")
    c = make_client()
    r = predict(c, HIGH, save=False).json()
    logit = r["explanation"]["base_value"] + sum(x["shap"] for x in r["explanation"]["contributions"])
    p = 1 / (1 + math.exp(-logit))
    assert abs(p - r["probability"]) < 5e-3


def test_unsaved_prediction_is_not_stored(make_client):
    c = make_client()
    r = predict(c, LOW, save=False).json()
    assert r["saved"] is False and r["id"] is None
    with SessionLocal() as db:
        assert db.query(Assessment).count() == 0
        ev = db.query(PredictionEvent).one()
        assert not hasattr(ev, "user_id") and ev.saved is False  # monitoring row has no user and no inputs


def test_saving_requires_explicit_consent(make_client):
    c = make_client()
    r = c.post("/api/predictions", json={"inputs": LOW, "save": True, "consent_to_store": False}, headers=csrf_headers(c))
    assert r.status_code == 422
    with SessionLocal() as db:
        assert db.query(Assessment).count() == 0
    assert predict(c, LOW).status_code == 201
    assert c.get("/api/users/profile").json()["store_assessments_consent"] is True


@pytest.mark.parametrize("field,value", [
    ("age", 19), ("age", 81), ("age", 30.5), ("age", "30"), ("age", None), ("age", True), ("sex", 2), ("chest_pain_type", 4),
    ("resting_bp", 79), ("cholesterol", 411), ("st_depression", 6.1), ("bmi", 14.9), ("stress_level", 0),
    ("physical_activity", -1), ("rest_ecg", 3), ("max_heart_rate", 221), ("smoking", "yes"), ("age", float("nan")),
])
def test_invalid_values_rejected(make_client, field, value):
    import json
    c = make_client()
    body = json.dumps({"inputs": {**LOW, field: value}, "save": False}, allow_nan=True)
    r = c.post("/api/predictions", content=body, headers={**csrf_headers(c), "Content-Type": "application/json"})
    assert r.status_code == 422, r.text
    assert field in r.json()["fields"]


def test_missing_and_unknown_fields(make_client):
    c = make_client()
    partial = {k: v for k, v in LOW.items() if k != "cholesterol"}
    r = c.post("/api/predictions", json={"inputs": partial}, headers=csrf_headers(c))
    assert r.status_code == 422 and "cholesterol" in r.json()["fields"]
    r = c.post("/api/predictions", json={"inputs": {**LOW, "is_admin": 1}}, headers=csrf_headers(c))
    assert r.status_code == 422
    assert c.post("/api/predictions", content="not json", headers={**csrf_headers(c), "Content-Type": "application/json"}).status_code == 422


def test_history_crud_filter_search_pagination(make_client):
    c = make_client()
    ids = [predict(c, LOW).json()["id"] for _ in range(3)] + [predict(c, HIGH).json()["id"]]
    r = c.get("/api/predictions?page_size=2").json()
    assert r["total"] == 4 and len(r["items"]) == 2
    assert c.get("/api/predictions?prediction=1").json()["total"] == 1
    assert c.get("/api/predictions?min_probability=0.5").json()["total"] == 1
    assert c.get("/api/predictions?q=positive").json()["total"] == 1
    assert c.get(f"/api/predictions?q={ids[0][:8]}").json()["total"] == 1
    assert c.get("/api/predictions?date_from=2099-01-01").json()["total"] == 0
    assert c.get("/api/predictions?sort=probability&order=desc").json()["items"][0]["id"] == ids[3]
    assert c.get("/api/predictions?page_size=1000").status_code == 422
    detail = c.get(f"/api/predictions/{ids[0]}").json()
    assert detail["inputs"]["age"] == 30
    assert c.delete(f"/api/predictions/{ids[0]}", headers=csrf_headers(c)).status_code == 200
    assert c.get(f"/api/predictions/{ids[0]}").status_code == 404
    st = c.get("/api/predictions/stats").json()
    assert st["total_assessments"] == 3 and st["latest"]["id"] == ids[3] and st["feature_contributions"]
    assert "not a measured change" in st["trend_note"] or "not a measured change in health" in st["trend_note"]
    assert c.delete("/api/predictions", headers=csrf_headers(c)).status_code == 200
    assert c.get("/api/predictions").json()["total"] == 0


def test_history_limit(make_client):
    from app.core.config import get_settings
    s = get_settings()
    s.max_history_per_user = 2
    try:
        c = make_client()
        assert predict(c).status_code == 201 and predict(c).status_code == 201
        assert predict(c).status_code == 409
        assert predict(c, save=False).status_code == 201  # unsaved predictions are unaffected
    finally:
        s.max_history_per_user = 1000


def test_user_data_isolation(make_client):
    a, b = make_client("alice@example.com", "Alice"), make_client("bob@example.com", "Bob")
    a_id = predict(a, HIGH).json()["id"]
    b_id = predict(b, LOW).json()["id"]
    # B cannot read, delete, export or list A's data
    assert b.get(f"/api/predictions/{a_id}").status_code == 404
    assert b.delete(f"/api/predictions/{a_id}", headers=csrf_headers(b)).status_code == 404
    assert b.get(f"/api/reports/{a_id}/pdf").status_code == 404
    assert [i["id"] for i in b.get("/api/predictions").json()["items"]] == [b_id]
    assert b.get("/api/predictions/stats").json()["total_assessments"] == 1
    export = b.get("/api/users/data-export").json()
    assert [x["id"] for x in export["assessments"]] == [b_id] and "alice" not in str(export).lower()
    xlsx = b.get("/api/reports/export/excel").content
    from io import BytesIO
    from openpyxl import load_workbook
    ws = load_workbook(BytesIO(xlsx))["Assessments"]
    assert ws.max_row == 2 and ws["B2"].value == b_id
    # A's record is untouched
    assert a.get(f"/api/predictions/{a_id}").status_code == 200
    # same 404 for a nonexistent id (no existence oracle)
    assert b.get("/api/predictions/00000000-0000-0000-0000-000000000000").status_code == 404
    # profile endpoints only ever return the caller
    assert b.get("/api/users/profile").json()["email"] == "bob@example.com"


def test_sql_injection_attempts_are_inert(make_client):
    c = make_client()
    predict(c)
    for payload in ["' OR '1'='1", "1; DROP TABLE assessments;--", "%' UNION SELECT password_hash FROM users--"]:
        r = c.get("/api/predictions", params={"q": payload})
        assert r.status_code == 200 and r.json()["total"] == 0
        assert c.get(f"/api/predictions/{payload}").status_code == 404
    from fastapi.testclient import TestClient
    from app.main import app
    assert TestClient(app).post("/api/auth/login", json={"email": "admin'--@example.com", "password": "' OR 1=1 --"}).status_code in (401, 422)
    assert c.get("/api/predictions").json()["total"] == 1  # table intact
