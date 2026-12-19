from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, Request
from fastapi.responses import Response
from sqlalchemy import asc, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.ratelimit import enforce
from app.db import get_db
from app.models import Assessment, User
from app.services import audit
from app.services.assessments import filtered_query, get_owned
from app.services.ml_service import get_model_service
from app.services.reports import build_assessment_pdf, build_history_workbook

router = APIRouter(prefix="/reports", tags=["reports"])
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


@router.get("/export/excel")
def export_excel(request: Request, date_from: Optional[date] = None, date_to: Optional[date] = None,
                 user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    enforce(request, "export", 20, 60, extra=user.id)
    rows = db.scalars(select(Assessment).where(filtered_query(user, date_from=date_from, date_to=date_to))
                      .order_by(asc(Assessment.created_at))).all()
    data = build_history_workbook(user, list(rows))
    audit.record(db, request, "history_exported", user, detail=f"rows={len(rows)}")
    return Response(data, media_type=XLSX, headers={
        "Content-Disposition": 'attachment; filename="cardioinsight-history.xlsx"', "Cache-Control": "no-store"})


@router.get("/{assessment_id}/pdf")
def assessment_pdf(assessment_id: str, request: Request, user: User = Depends(get_current_user),
                   db: Session = Depends(get_db)):
    enforce(request, "export", 20, 60, extra=user.id)
    a = get_owned(db, user, assessment_id)
    data = build_assessment_pdf(a, user, get_model_service().metrics or None)
    audit.record(db, request, "report_downloaded", user, resource="assessment", resource_id=a.id)
    return Response(data, media_type="application/pdf", headers={
        "Content-Disposition": f'attachment; filename="cardioinsight-report-{a.id[:8]}.pdf"', "Cache-Control": "no-store"})
