from fastapi import APIRouter, Depends, HTTPException

from app.api.deps import get_current_user
from app.services.ml_service import DISCLAIMER, EMERGENCY, get_model_service
from ml import config as C

router = APIRouter(prefix="/model", tags=["model"])


@router.get("/info")
def model_info():
    return {**get_model_service().info(), "disclaimer": DISCLAIMER, "emergency_notice": EMERGENCY}


@router.get("/schema")
def form_schema():
    """Feature metadata and form steps: the single source of truth for the assessment form."""
    return {"steps": C.FORM_STEPS, "features": C.FEATURE_METADATA}


@router.get("/metrics", dependencies=[Depends(get_current_user)])
def model_metrics():
    svc = get_model_service()
    if not svc.available:
        raise HTTPException(status_code=503, detail="Model unavailable.")
    m = svc.metrics
    keep = ("roc_auc", "pr_auc", "accuracy", "precision", "recall", "specificity", "f1", "brier", "log_loss", "threshold")
    return {"version": m["version"], "model": m["selected_model"], "test": {k: m["test"][k] for k in keep},
            "test_roc_auc_95ci": m["test_roc_auc_95ci"], "caveat": m["caveat"],
            "evaluation": "Held-out 20% split of the original dataset; not clinical validation."}


@router.get("/explainability", dependencies=[Depends(get_current_user)])
def explainability():
    """Global SHAP importance and dependence samples (aggregate, from the model's test data - no user data)."""
    svc = get_model_service()
    if not svc.available:
        raise HTTPException(status_code=503, detail="Model unavailable.")
    g = svc.shap_global
    return {"units": g["units"], "base_value": g["base_value"], "importance": g["importance"],
            "samples": g["samples"],
            "features": {f: {k: v for k, v in C.FEATURE_METADATA[f].items()} for f in C.ALL_FEATURES},
            "note": "SHAP values show how the model used each input on its own test data. They are not causal."}
