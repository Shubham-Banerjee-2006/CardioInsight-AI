"""Assessment persistence with ownership enforced in every query."""
from datetime import date, datetime, time, timezone

from fastapi import HTTPException
from sqlalchemy import String, and_, asc, cast, desc, func, select
from sqlalchemy.orm import Session

from app.models import Assessment, User


def get_owned(db: Session, user: User, assessment_id: str) -> Assessment:
    """Return the assessment only if it belongs to `user`; otherwise 404 (never reveals existence)."""
    row = db.scalar(select(Assessment).where(Assessment.id == assessment_id, Assessment.user_id == user.id))
    if row is None:
        raise HTTPException(status_code=404, detail="Assessment not found.")
    return row


def _day_bounds(d: date, end: bool):
    return datetime.combine(d, time.max if end else time.min, tzinfo=timezone.utc)


def filtered_query(user: User, *, q=None, date_from=None, date_to=None, prediction=None, min_probability=None,
                   max_probability=None):
    conds = [Assessment.user_id == user.id]
    if q:
        like = f"%{q.strip().lower()}%"
        conds.append(func.lower(Assessment.id).like(like) | func.lower(Assessment.prediction_label).like(like)
                     | func.lower(Assessment.model_version).like(like)
                     | func.lower(cast(Assessment.created_at, String)).like(like))
    if date_from:
        conds.append(Assessment.created_at >= _day_bounds(date_from, False))
    if date_to:
        conds.append(Assessment.created_at <= _day_bounds(date_to, True))
    if prediction is not None:
        conds.append(Assessment.prediction == prediction)
    if min_probability is not None:
        conds.append(Assessment.probability >= min_probability)
    if max_probability is not None:
        conds.append(Assessment.probability <= max_probability)
    return and_(*conds)


def to_prediction_out(a: Assessment) -> dict:
    from app.services.ml_service import DISCLAIMER, EMERGENCY, probability_display
    return {"id": a.id, "saved": True, "created_at": a.created_at, "probability": a.probability,
            "probability_display": probability_display(a.probability), "prediction": a.prediction,
            "prediction_label": a.prediction_label, "threshold": a.threshold, "model_version": a.model_version,
            "model_name": a.model_name, "inputs": a.inputs, "explanation": a.explanation,
            "disclaimer": DISCLAIMER, "emergency_notice": EMERGENCY}
