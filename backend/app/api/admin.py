import platform
import time
from datetime import timedelta
from typing import Optional

import sklearn
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app import __version__
from app.api.deps import require_admin
from app.core.config import get_settings
from app.core.security import utcnow
from app.db import get_db
from app.models import Assessment, AuditLog, PredictionEvent, Role, User
from app.schemas import AdminUserOut, AdminUserUpdate
from app.services import audit
from app.services.auth_service import revoke_all_sessions
from app.services.ml_service import get_model_service
from app.services.monitoring import drift_report, prediction_stream
from ml import config as C

router = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(require_admin)])
STARTED = time.time()


@router.get("/dashboard")
def dashboard(db: Session = Depends(get_db)):
    """Aggregate counts only. No individual health information is exposed here."""
    now = utcnow()
    since = now - timedelta(days=30)
    total_users = db.scalar(select(func.count()).select_from(User))
    active_users = db.scalar(select(func.count()).select_from(User).where(User.is_active.is_(True)))
    saved = db.scalar(select(func.count()).select_from(Assessment))
    preds = db.scalar(select(func.count()).select_from(PredictionEvent))
    new_users_30d = db.scalar(select(func.count()).select_from(User).where(User.created_at >= since))
    daily_users = {}
    for (ts,) in db.execute(select(User.created_at).where(User.created_at >= since)):
        daily_users[ts.strftime("%Y-%m-%d")] = daily_users.get(ts.strftime("%Y-%m-%d"), 0) + 1
    stream = prediction_stream(db, 30)
    svc = get_model_service()
    return {"total_users": total_users, "active_users": active_users, "new_users_30d": new_users_30d,
            "total_predictions": preds, "saved_assessments": saved,
            "daily_assessments": [{"date": s["date"], "count": s["count"]} for s in stream],
            "daily_signups": [{"date": k, "count": v} for k, v in sorted(daily_users.items())],
            "model": {"version": svc.metadata.get("version"), "name": svc.metadata.get("model_name"), "available": svc.available}}


@router.get("/users")
def list_users(q: Optional[str] = Query(None, max_length=100), role: Optional[str] = None,
               is_active: Optional[bool] = None, page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100),
               db: Session = Depends(get_db)):
    conds = []
    if q:
        like = f"%{q.lower()}%"
        conds.append(func.lower(User.email).like(like) | func.lower(User.full_name).like(like))
    if role in ("USER", "ADMIN"):
        conds.append(User.role == Role(role))
    if is_active is not None:
        conds.append(User.is_active.is_(is_active))
    total = db.scalar(select(func.count()).select_from(User).where(*conds))
    counts = dict(db.execute(select(Assessment.user_id, func.count()).group_by(Assessment.user_id)).all())
    users = db.scalars(select(User).where(*conds).order_by(User.created_at.desc()).offset((page - 1) * page_size).limit(page_size)).all()
    items = [AdminUserOut.model_validate({**{k: getattr(u, k) for k in ("id", "email", "full_name", "is_active", "email_verified", "created_at", "last_login_at")},
                                          "role": u.role.value, "assessment_count": counts.get(u.id, 0)}) for u in users]
    return {"items": items, "total": total, "page": page, "page_size": page_size}


@router.patch("/users/{user_id}", response_model=AdminUserOut)
def update_user(user_id: str, body: AdminUserUpdate, request: Request, admin: User = Depends(require_admin),
                db: Session = Depends(get_db)):
    target = db.get(User, user_id)
    if not target:
        raise HTTPException(status_code=404, detail="User not found.")
    if target.id == admin.id and (body.is_active is False or (body.role == "USER")):
        raise HTTPException(status_code=409, detail="You cannot deactivate or demote your own account.")
    if body.is_active is not None and body.is_active != target.is_active:
        target.is_active = body.is_active
        if not body.is_active:
            revoke_all_sessions(db, target)
        audit.record(db, request, "admin_user_activated" if body.is_active else "admin_user_deactivated", admin,
                     resource="user", resource_id=target.id, commit=False)
    if body.role is not None and Role(body.role) != target.role:
        target.role = Role(body.role)
        revoke_all_sessions(db, target)  # role is embedded in tokens: force re-login
        audit.record(db, request, "admin_role_changed", admin, resource="user", resource_id=target.id,
                     detail=f"role={body.role}", commit=False)
    db.commit()
    count = db.scalar(select(func.count()).select_from(Assessment).where(Assessment.user_id == target.id))
    return AdminUserOut.model_validate({**{k: getattr(target, k) for k in ("id", "email", "full_name", "is_active", "email_verified", "created_at", "last_login_at")},
                                        "role": target.role.value, "assessment_count": count})


@router.get("/audit-logs")
def audit_logs(action: Optional[str] = Query(None, max_length=60), success: Optional[bool] = None,
               page: int = Query(1, ge=1), page_size: int = Query(25, ge=1, le=100), db: Session = Depends(get_db)):
    conds = []
    if action:
        conds.append(AuditLog.action == action)
    if success is not None:
        conds.append(AuditLog.success.is_(success))
    total = db.scalar(select(func.count()).select_from(AuditLog).where(*conds))
    rows = db.scalars(select(AuditLog).where(*conds).order_by(AuditLog.id.desc()).offset((page - 1) * page_size).limit(page_size)).all()
    return {"total": total, "page": page, "page_size": page_size,
            "items": [{"id": r.id, "created_at": r.created_at, "user_id": r.user_id, "actor_role": r.actor_role,
                       "action": r.action, "resource": r.resource, "resource_id": r.resource_id, "success": r.success,
                       "detail": r.detail} for r in rows]}


@router.get("/model-performance")
def model_performance():
    svc = get_model_service()
    if not svc.available:
        raise HTTPException(status_code=503, detail="Model unavailable.")
    m = svc.metrics
    return {"metadata": svc.metadata, "metrics": m, "registry": svc.registry}


@router.get("/model-monitoring")
def model_monitoring(days: int = Query(30, ge=1, le=365), db: Session = Depends(get_db)):
    svc = get_model_service()
    return {"prediction_stream": prediction_stream(db, days),
            "drift": drift_report(db, svc.drift_reference, days) if svc.available else {"status": "model_unavailable"}}


@router.get("/dataset-info")
def dataset_info():
    svc = get_model_service()
    audit_path = svc.vdir / "data_audit.json" if svc.available else None
    import json
    return {"audit": json.load(open(audit_path)) if audit_path and audit_path.exists() else None,
            "note": C.DATASET_NOTE, "dictionary": {f: {k: v for k, v in m.items() if k != "help"} for f, m in C.FEATURE_METADATA.items()}}


@router.get("/system-health")
def system_health(db: Session = Depends(get_db)):
    t0 = time.perf_counter()
    try:
        db.execute(text("SELECT 1"))
        db_ok, db_ms = True, round((time.perf_counter() - t0) * 1000, 1)
    except Exception:  # noqa: BLE001
        db_ok, db_ms = False, None
    s, svc = get_settings(), get_model_service()
    return {"status": "ok" if db_ok and svc.available else "degraded", "uptime_seconds": int(time.time() - STARTED),
            "api_version": __version__, "environment": s.environment,
            "components": {"database": {"ok": db_ok, "latency_ms": db_ms, "dialect": db.bind.dialect.name},
                           "model": {"ok": svc.available, "version": svc.metadata.get("version"), "error": svc.error},
                           "email": {"configured": s.email_provider in ("resend", "smtp"), "provider": s.email_provider}, "google_oauth": {"configured": s.google_enabled}},
            "runtime": {"python": platform.python_version(), "scikit_learn": sklearn.__version__}}


@router.get("/system-config")
def system_config():
    """Non-secret configuration only."""
    s = get_settings()
    return {"environment": s.environment, "access_token_minutes": s.access_token_minutes,
            "refresh_token_days": s.refresh_token_days, "cookie_secure": s.cookie_secure,
            "cors_origins": s.cors_origin_list, "require_email_verification": s.require_email_verification,
            "rate_limit_enabled": s.rate_limit_enabled, "login_rate_limit": s.login_rate_limit,
            "account_lockout_threshold": s.account_lockout_threshold, "max_history_per_user": s.max_history_per_user,
            "smtp_configured": bool(s.smtp_host), "email_provider": s.email_provider, "google_oauth_configured": s.google_enabled}
