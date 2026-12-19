from io import BytesIO

from openpyxl import load_workbook

from tests.conftest import HIGH, LOW, csrf_headers


def save(c, inputs):
    return c.post("/api/predictions", json={"inputs": inputs, "save": True, "consent_to_store": True}, headers=csrf_headers(c)).json()["id"]


def test_pdf_report(make_client):
    c = make_client()
    aid = save(c, HIGH)
    r = c.get(f"/api/reports/{aid}/pdf")
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf"
    assert r.content[:5] == b"%PDF-" and len(r.content) > 20_000
    assert "attachment" in r.headers["content-disposition"]
    try:
        from pypdf import PdfReader
    except ImportError:
        return
    text = " ".join(p.extract_text() for p in PdfReader(BytesIO(r.content)).pages)
    for needle in ("CardioInsight AI", "Medical disclaimer", "Important limitations", "Alice Example", "chest pain", "Model version"):
        assert needle in text


def test_excel_export(make_client):
    c = make_client()
    save(c, LOW), save(c, HIGH)
    r = c.get("/api/reports/export/excel")
    assert r.status_code == 200 and "spreadsheetml" in r.headers["content-type"]
    wb = load_workbook(BytesIO(r.content))
    assert wb.sheetnames == ["Summary", "Assessments", "Trend"]
    ws = wb["Assessments"]
    assert ws.max_row == 3 and ws["C2"].number_format == "0.0%" and ws.freeze_panes == "C2"
    assert ws["A1"].value == "Date (UTC)" and ws.max_column == 26


def test_excel_empty_history_and_formula_injection(make_client):
    c = make_client(name="Evil Name")
    assert c.get("/api/reports/export/excel").status_code == 200
    from app.services.reports import safe_text
    assert safe_text("=cmd|' /C calc'!A0").startswith("'") and safe_text("normal") == "normal"


def test_reports_require_auth():
    from fastapi.testclient import TestClient
    from app.main import app
    c = TestClient(app)
    assert c.get("/api/reports/export/excel").status_code == 401
    assert c.get("/api/reports/abc/pdf").status_code == 401
