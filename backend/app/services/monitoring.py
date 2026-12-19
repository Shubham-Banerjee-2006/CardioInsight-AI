"""Aggregate model monitoring: prediction stream stats and input drift (PSI). No per-user data is returned."""
from collections import defaultdict
from datetime import timedelta

import numpy as np
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.security import utcnow
from app.models import Assessment, PredictionEvent
from ml import config as C

MIN_DRIFT_SAMPLES = 30


def psi(expected: np.ndarray, actual: np.ndarray) -> float:
    e, a = np.clip(expected, 1e-4, None), np.clip(actual, 1e-4, None)
    return float(np.sum((a - e) * np.log(a / e)))


def drift_report(db: Session, reference: dict, days: int = 30) -> dict:
    since = utcnow() - timedelta(days=days)
    rows = db.scalars(select(Assessment.inputs).where(Assessment.created_at >= since)).all()
    n = len(rows)
    out = {"window_days": days, "samples": n, "min_samples": MIN_DRIFT_SAMPLES, "features": [],
           "note": "Computed only from users' saved assessments, in aggregate. PSI < 0.1 stable, 0.1-0.25 moderate shift, > 0.25 large shift."}
    if n < MIN_DRIFT_SAMPLES:
        out["status"] = "insufficient_data"
        return out
    worst = 0.0
    for f, ref in reference["numeric"].items():
        vals = np.array([r[f] for r in rows], dtype=float)
        edges = [-np.inf if e is None and i == 0 else (np.inf if e is None else e) for i, e in enumerate(ref["edges"])]
        counts = np.histogram(vals, bins=edges)[0]
        score = psi(np.array(ref["proportions"]), counts / counts.sum())
        out["features"].append({"feature": f, "psi": round(score, 4), "recent_mean": round(float(vals.mean()), 3),
                                "reference_mean": round(ref["mean"], 3)})
        worst = max(worst, score)
    for f, ref in reference["categorical"].items():
        keys = sorted(ref)
        exp = np.array([ref[k] for k in keys])
        act = np.array([sum(1 for r in rows if str(int(r[f])) == k) for k in keys], dtype=float)
        score = psi(exp, act / act.sum())
        out["features"].append({"feature": f, "psi": round(score, 4)})
        worst = max(worst, score)
    out["features"].sort(key=lambda r: -r["psi"])
    out["max_psi"] = round(worst, 4)
    out["status"] = "alert" if worst > 0.25 else ("watch" if worst > 0.1 else "stable")
    return out


def prediction_stream(db: Session, days: int = 30) -> list[dict]:
    since = utcnow() - timedelta(days=days)
    rows = db.execute(select(PredictionEvent.created_at, PredictionEvent.probability, PredictionEvent.prediction)
                      .where(PredictionEvent.created_at >= since)).all()
    by_day = defaultdict(list)
    for ts, p, pred in rows:
        by_day[ts.strftime("%Y-%m-%d")].append((p, pred))
    return [{"date": d, "count": len(v), "mean_probability": round(float(np.mean([x[0] for x in v])), 4),
             "positive_rate": round(float(np.mean([x[1] for x in v])), 4)} for d, v in sorted(by_day.items())]
