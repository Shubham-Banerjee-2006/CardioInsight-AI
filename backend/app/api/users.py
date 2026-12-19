from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import clear_auth_cookies, get_current_user, user_to_out
from app.core.ratelimit import enforce
from app.core.security import utcnow, verify_password
from app.db import get_db
from app.models import Assessment, Role, User
from app.schemas import ConsentIn, DeleteAccountIn, Message, ProfileUpdateIn, UserOut
from app.services import audit

router = APIRouter(prefix="/users", tags=["users"])


@router.get("/profile", response_model=UserOut)
def get_profile(user: User = Depends(get_current_user)):
    return user_to_out(user)


@router.put("/profile", response_model=UserOut)
def update_profile(body: ProfileUpdateIn, request: Request, user: User = Depends(get_current_user),
                   db: Session = Depends(get_db)):
    user.full_name = body.full_name
    db.commit()
    audit.record(db, request, "profile_updated", user)
    return user_to_out(user)


@router.put("/consent", response_model=UserOut)
def set_consent(body: ConsentIn, request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Grant or withdraw consent to store assessments. Withdrawing does not delete history; delete it explicitly."""
    user.store_assessments_consent_at = utcnow() if body.store_assessments else None
    db.commit()
    audit.record(db, request, "consent_granted" if body.store_assessments else "consent_withdrawn", user)
    return user_to_out(user)


@router.get("/data-export")
def export_my_data(request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Right of access: everything stored about the signed-in user, as JSON."""
    rows = db.scalars(select(Assessment).where(Assessment.user_id == user.id).order_by(Assessment.created_at)).all()
    audit.record(db, request, "data_export", user)
    return {"profile": user_to_out(user), "assessments": [
        {"id": a.id, "created_at": a.created_at, "inputs": a.inputs, "probability": a.probability,
         "prediction": a.prediction, "prediction_label": a.prediction_label, "threshold": a.threshold,
         "model_version": a.model_version, "explanation": a.explanation} for a in rows]}


@router.delete("/account", response_model=Message)
def delete_account(body: DeleteAccountIn, request: Request, response: Response,
                   user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    enforce(request, "delete-account", 5, 300, extra=user.id)
    if user.password_hash and not (body.password and verify_password(body.password, user.password_hash)):
        audit.record(db, request, "account_delete_failed", user, success=False)
        raise HTTPException(status_code=400, detail="Password is incorrect.")
    if user.role == Role.ADMIN:
        admins = db.scalar(select(func.count()).select_from(User).where(User.role == Role.ADMIN, User.is_active.is_(True)))
        if admins <= 1:
            raise HTTPException(status_code=409, detail="You are the only administrator; promote another admin first.")
    uid = user.id
    db.delete(user)  # cascades: assessments, sessions, tokens
    db.commit()
    audit.record(db, request, "account_deleted", user_id=uid)  # pseudonymous id only
    clear_auth_cookies(response)
    return {"detail": "Your account and all stored assessments have been permanently deleted."}
