from collections import Counter, defaultdict
from datetime import date, datetime, timezone
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import asc, desc, func, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.core.ratelimit import enforce
from app.core.security import utcnow
from app.db import get_db
from app.models import Assessment, PredictionEvent, User
from app.schemas import Message, Page, PredictionOut, PredictionRequest
from app.services import audit
from app.services.assessments import filtered_query, get_owned, to_prediction_out
from app.services.ml_service import DISCLAIMER, EMERGENCY, get_model_service

router = APIRouter(prefix="/predictions", tags=["predictions"])


@router.post("", response_model=PredictionOut, status_code=201)
def create_prediction(body: PredictionRequest, request: Request, user: User = Depends(get_current_user),
                      db: Session = Depends(get_db)):
    s = get_settings()
    enforce(request, "predict", s.predict_rate_limit, 60, extra=user.id)
    svc = get_model_service()
    if not svc.available:
        raise HTTPException(status_code=503, detail="The prediction model is currently unavailable.")
    inputs = body.inputs.model_dump()
    if body.save:
        n = db.scalar(select(func.count()).select_from(Assessment).where(Assessment.user_id == user.id))
        if n >= s.max_history_per_user:
            raise HTTPException(status_code=409, detail="Assessment history limit reached. Delete older assessments first.")
    try:
        result = svc.predict(inputs)
    except Exception as exc:  # noqa: BLE001
        import logging
        logging.getLogger("ml").exception("prediction failed")  # no inputs logged
        raise HTTPException(status_code=500, detail="The prediction could not be completed.") from exc
    now = utcnow()
    db.add(PredictionEvent(model_version=result["model_version"], probability=result["probability"],
                           prediction=result["prediction"], saved=body.save))
    out = {**result, "inputs": inputs, "created_at": now, "saved": False, "id": None,
           "disclaimer": DISCLAIMER, "emergency_notice": EMERGENCY}
    if body.save:
        if not user.store_assessments_consent_at:
            user.store_assessments_consent_at = now
            audit.record(db, request, "consent_granted", user, commit=False)
        a = Assessment(user_id=user.id, created_at=now, inputs=inputs, probability=result["probability"],
                       prediction=result["prediction"], prediction_label=result["prediction_label"],
                       threshold=result["threshold"], model_version=result["model_version"],
                       model_name=result["model_name"], explanation=result["explanation"])
        db.add(a)
        db.flush()
        out["id"], out["saved"] = a.id, True
        audit.record(db, request, "assessment_saved", user, resource="assessment", resource_id=a.id, commit=False)
    db.commit()
    return out


@router.get("", response_model=Page)
def list_predictions(
    q: Optional[str] = Query(None, max_length=60), date_from: Optional[date] = None, date_to: Optional[date] = None,
    prediction: Optional[int] = Query(None, ge=0, le=1), min_probability: Optional[float] = Query(None, ge=0, le=1),
    max_probability: Optional[float] = Query(None, ge=0, le=1),
    sort: Literal["created_at", "probability"] = "created_at", order: Literal["asc", "desc"] = "desc",
    page: int = Query(1, ge=1), page_size: int = Query(10, ge=1, le=100),
    user: User = Depends(get_current_user), db: Session = Depends(get_db),
):
    where = filtered_query(user, q=q, date_from=date_from, date_to=date_to, prediction=prediction,
                           min_probability=min_probability, max_probability=max_probability)
    total = db.scalar(select(func.count()).select_from(Assessment).where(where))
    col = Assessment.created_at if sort == "created_at" else Assessment.probability
    rows = db.scalars(select(Assessment).where(where).order_by(desc(col) if order == "desc" else asc(col))
                      .offset((page - 1) * page_size).limit(page_size)).all()
    return {"items": rows and [{"id": r.id, "created_at": r.created_at, "probability": r.probability,
                                "prediction": r.prediction, "prediction_label": r.prediction_label,
                                "model_version": r.model_version} for r in rows] or [],
            "total": total, "page": page, "page_size": page_size}


@router.get("/stats")
def my_stats(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Personal statistics. Probabilities are model outputs for the inputs entered at each time; they are not a
    measure of a change in clinical condition."""
    rows = db.scalars(select(Assessment).where(Assessment.user_id == user.id).order_by(Assessment.created_at)).all()
    total = len(rows)
    freq: Counter = Counter(r.created_at.strftime("%Y-%m") for r in rows)
    agg_abs, agg_signed = defaultdict(float), defaultdict(float)
    labels = {}
    for r in rows:
        for c in r.explanation.get("contributions", []):
            agg_abs[c["feature"]] += abs(c["shap"])
            agg_signed[c["feature"]] += c["shap"]
            labels[c["feature"]] = c["label"]
    contrib = sorted(({"feature": f, "label": labels[f], "mean_abs_contribution": round(agg_abs[f] / total, 4),
                       "mean_signed_contribution": round(agg_signed[f] / total, 4)} for f in agg_abs),
                     key=lambda r: -r["mean_abs_contribution"])[:10] if total else []
    latest = rows[-1] if rows else None
    return {
        "total_assessments": total,
        "positive_outputs": sum(r.prediction for r in rows),
        "average_probability": round(sum(r.probability for r in rows) / total, 4) if total else None,
        "first_assessment_at": rows[0].created_at if rows else None,
        "latest": to_prediction_out(latest) if latest else None,
        "trend": [{"id": r.id, "date": r.created_at, "probability": r.probability, "prediction": r.prediction,
                   "model_version": r.model_version} for r in rows[-100:]],
        "frequency": [{"period": k, "count": v} for k, v in sorted(freq.items())],
        "feature_contributions": contrib,
        "trend_note": ("Each point is the model's output for the values entered at that time. Changes between points "
                       "reflect changes in the entered values (and model version), not a measured change in health."),
    }


@router.get("/{assessment_id}", response_model=PredictionOut)
def get_prediction(assessment_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return to_prediction_out(get_owned(db, user, assessment_id))


@router.delete("/{assessment_id}", response_model=Message)
def delete_prediction(assessment_id: str, request: Request, user: User = Depends(get_current_user),
                      db: Session = Depends(get_db)):
    a = get_owned(db, user, assessment_id)
    db.delete(a)
    db.commit()
    audit.record(db, request, "assessment_deleted", user, resource="assessment", resource_id=assessment_id)
    return {"detail": "Assessment deleted."}


@router.delete("", response_model=Message)
def delete_all_predictions(request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    n = db.query(Assessment).filter(Assessment.user_id == user.id).delete()
    db.commit()
    audit.record(db, request, "assessments_deleted_all", user, detail=f"count={n}")
    return {"detail": f"Deleted {n} assessments."}
