import os
import shutil
import tempfile
from pathlib import Path

import pytest

# --- environment must be set BEFORE the app is imported ---
_TMP = tempfile.mkdtemp(prefix="cardio_test_")
os.environ.update({
    "ENVIRONMENT": "test", "DATABASE_URL": f"sqlite:///{_TMP}/test.db", "SECRET_KEY": "t" * 48,
    "LOG_JSON": "false", "LOG_LEVEL": "WARNING", "RATE_LIMIT_ENABLED": "false", "COOKIE_SECURE": "false",
})
if os.environ.get("TEST_ARTIFACTS_DIR"):
    os.environ["MODEL_ARTIFACTS_DIR"] = os.environ["TEST_ARTIFACTS_DIR"]

from fastapi.testclient import TestClient  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.core.ratelimit import limiter  # noqa: E402
from app.db import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Role, User  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.services import email as mail  # noqa: E402

PASSWORD = "Str0ngPassw0rd!"
LOW = dict(age=30, sex=0, chest_pain_type=2, resting_bp=110, cholesterol=170, fasting_blood_sugar=0, rest_ecg=0,
           max_heart_rate=190, exercise_induced_angina=0, st_depression=0.0, st_slope=0, bmi=23.0, smoking=0,
           alcohol_consumption=0, physical_activity=200, stress_level=2, family_history=0, diabetes=0,
           hypertension=0, previous_mi=0)
HIGH = dict(age=72, sex=1, chest_pain_type=0, resting_bp=170, cholesterol=330, fasting_blood_sugar=1, rest_ecg=2,
            max_heart_rate=95, exercise_induced_angina=1, st_depression=3.5, st_slope=2, bmi=34.0, smoking=1,
            alcohol_consumption=1, physical_activity=5, stress_level=9, family_history=1, diabetes=1,
            hypertension=1, previous_mi=1)


@pytest.fixture(autouse=True)
def fresh_db():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    limiter.reset()
    mail.OUTBOX.clear()
    get_settings().rate_limit_enabled = False
    yield


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


def csrf_headers(c: TestClient) -> dict:
    return {"X-CSRF-Token": c.cookies.get("csrf_token", "")}


def register(c: TestClient, email="alice@example.com", name="Alice Example", password=PASSWORD):
    r = c.post("/api/auth/register", json={"email": email, "password": password, "full_name": name, "accept_terms": True})
    assert r.status_code == 201, r.text
    return r


@pytest.fixture
def make_client():
    """Factory for independent logged-in clients (separate cookie jars)."""
    clients = []

    def _make(email="alice@example.com", name="Alice Example", admin=False):
        c = TestClient(app)
        c.__enter__()
        clients.append(c)
        register(c, email, name)
        if admin:
            with SessionLocal() as db:
                u = db.query(User).filter_by(email=email).one()
                u.role = Role.ADMIN
                u.token_version += 1
                db.commit()
            r = c.post("/api/auth/login", json={"email": email, "password": PASSWORD})
            assert r.status_code == 200
        return c

    yield _make
    for c in clients:
        c.__exit__(None, None, None)
