import logging
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api import deps
from app.api.deps import REFRESH_COOKIE, aware, check_csrf, clear_auth_cookies, get_current_user, user_to_out
from app.core.config import get_settings
from app.core.ratelimit import enforce
from app.core.security import hash_password, hash_token, needs_rehash, utcnow, verify_password
from app.db import get_db
from app.models import RefreshToken, Role, User
from app.schemas import (ChangePasswordIn, DeliveryOut, ForgotIn, LoginIn, Message, RegisterIn, RegisterOut, ResendPublicIn,
                         ResetIn, UserOut, VerifyIn)
from app.services import audit
from app.services.auth_service import (consume_email_token, deliver_email_token, issue_session, revoke_all_sessions,
                                       seconds_until_resend_allowed)

router = APIRouter(prefix="/auth", tags=["auth"])
log = logging.getLogger("auth")
GENERIC_LOGIN_ERROR = "Incorrect email or password."


@router.post("/register", response_model=RegisterOut, status_code=201)
def register(body: RegisterIn, request: Request, response: Response, db: Session = Depends(get_db)):
    s = get_settings()
    enforce(request, "register", s.auth_rate_limit, 60)
    if db.scalar(select(User).where(User.email == body.email)):
        raise HTTPException(status_code=409, detail="An account with this email already exists.")
    user = User(email=body.email, full_name=body.full_name, password_hash=hash_password(body.password),
                role=Role.USER, terms_accepted_at=utcnow())
    db.add(user)
    try:
        db.commit()
    except IntegrityError:  # two simultaneous sign-ups with the same address
        db.rollback()
        raise HTTPException(status_code=409, detail="An account with this email already exists.")
    audit.record(db, request, "register", user)
    # The account exists regardless, but we report truthfully whether the verification email was accepted by the provider.
    result = deliver_email_token(db, user, "verify")
    issue_session(db, request, response, user)
    return {**user_to_out(user), "verification_email": result.status}


@router.post("/login", response_model=UserOut)
def login(body: LoginIn, request: Request, response: Response, db: Session = Depends(get_db)):
    s = get_settings()
    enforce(request, "login", s.login_rate_limit, s.login_rate_window_seconds)
    enforce(request, "login-acct", s.login_rate_limit, s.login_rate_window_seconds, extra=body.email)
    user = db.scalar(select(User).where(User.email == body.email))
    now = utcnow()
    if user and user.locked_until and aware(user.locked_until) > now:
        audit.record(db, request, "login_blocked_locked", user, success=False)
        raise HTTPException(status_code=429, detail="Too many failed attempts. Try again later.",
                            headers={"Retry-After": str(int((aware(user.locked_until) - now).total_seconds()) + 1)})
    ok = verify_password(body.password, user.password_hash if user else None)
    if not user or not ok:
        if user:
            user.failed_logins += 1
            if user.failed_logins >= s.account_lockout_threshold:
                user.locked_until = now + timedelta(minutes=s.account_lockout_minutes)
                user.failed_logins = 0
            db.commit()
        audit.record(db, request, "login_failed", user, success=False)
        raise HTTPException(status_code=401, detail=GENERIC_LOGIN_ERROR)
    if not user.is_active:
        audit.record(db, request, "login_disabled_account", user, success=False)
        raise HTTPException(status_code=403, detail="This account has been disabled.")
    if s.require_email_verification and not user.email_verified:
        raise HTTPException(status_code=403, detail="Please verify your email address before signing in.",
                            headers={"X-Error-Code": "email_not_verified"})
    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(body.password)
    user.failed_logins, user.locked_until = 0, None
    issue_session(db, request, response, user)
    audit.record(db, request, "login", user)
    return user_to_out(user)


@router.post("/refresh", response_model=UserOut)
def refresh(request: Request, response: Response, db: Session = Depends(get_db)):
    token = request.cookies.get(REFRESH_COOKIE)
    if not token:
        raise HTTPException(status_code=401, detail="No session.")
    check_csrf(request)
    row = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == hash_token(token)))
    if not row:
        raise HTTPException(status_code=401, detail="Invalid session.")
    user = db.get(User, row.user_id)
    if row.revoked_at is not None:  # reuse of a rotated token: treat as theft, kill every session
        if user:
            revoke_all_sessions(db, user)
            audit.record(db, request, "refresh_token_reuse_detected", user, success=False)
        clear_auth_cookies(response)
        raise HTTPException(status_code=401, detail="Session expired. Please sign in again.")
    if aware(row.expires_at) < utcnow() or not user or not user.is_active:
        raise HTTPException(status_code=401, detail="Session expired. Please sign in again.")
    row.revoked_at = utcnow()
    db.commit()
    issue_session(db, request, response, user)
    return user_to_out(user)


@router.post("/logout", response_model=Message)
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    token = request.cookies.get(REFRESH_COOKIE)
    if token:
        check_csrf(request)
        row = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == hash_token(token)))
        if row and row.revoked_at is None:
            row.revoked_at = utcnow()
            db.commit()
            u = db.get(User, row.user_id)
            if u:
                audit.record(db, request, "logout", u)
    clear_auth_cookies(response)
    return {"detail": "Signed out."}


@router.get("/csrf", response_model=Message)
def csrf(response: Response, request: Request):
    """Re-issue the CSRF cookie (readable by the SPA) without touching the session."""
    from app.core.security import new_csrf_token
    s = get_settings()
    response.set_cookie(deps.CSRF_COOKIE, new_csrf_token(), max_age=s.refresh_token_days * 86400, httponly=False,
                        secure=s.cookie_secure, samesite=s.cookie_samesite, path="/", domain=s.cookie_domain)
    return {"detail": "ok"}


@router.post("/forgot-password", response_model=Message, status_code=202)
def forgot_password(body: ForgotIn, request: Request, db: Session = Depends(get_db)):
    enforce(request, "forgot", get_settings().auth_rate_limit, 60)
    if get_settings().email_provider == "none":  # account-independent condition, so reporting it leaks nothing
        raise HTTPException(status_code=503, detail="Email delivery is not configured on this server. Please contact the administrator.")
    user = db.scalar(select(User).where(User.email == body.email.lower()))
    if user and user.is_active:
        deliver_email_token(db, user, "reset")  # failures are logged; the response stays generic (no account enumeration)
        audit.record(db, request, "password_reset_requested", user)
    return {"detail": "If an account exists for that email, a reset link has been sent."}


@router.post("/reset-password", response_model=Message)
def reset_password(body: ResetIn, request: Request, db: Session = Depends(get_db)):
    enforce(request, "reset", get_settings().auth_rate_limit, 60)
    user = consume_email_token(db, body.token, "reset")
    user.password_hash = hash_password(body.new_password)
    user.email_verified = True  # possession of the mailbox was proven
    user.failed_logins, user.locked_until = 0, None
    revoke_all_sessions(db, user)
    audit.record(db, request, "password_reset", user)
    return {"detail": "Password updated. You can now sign in."}


@router.post("/verify-email", response_model=Message)
def verify_email(body: VerifyIn, request: Request, db: Session = Depends(get_db)):
    enforce(request, "verify", get_settings().auth_rate_limit * 3, 60)
    user = consume_email_token(db, body.token, "verify")
    user.email_verified = True
    db.commit()
    audit.record(db, request, "email_verified", user)
    return {"detail": "Email verified."}


@router.post("/resend-verification", response_model=DeliveryOut, status_code=202)
def resend_verification(request: Request, response: Response, user: User = Depends(get_current_user),
                        db: Session = Depends(get_db)):
    """Send a fresh verification link. The response reflects what the email provider actually did."""
    enforce(request, "resend", 3, 300, extra=user.id)
    if user.email_verified:
        response.status_code = 200
        return {"detail": "Your email address is already verified.", "delivery": "already_verified"}
    if get_settings().email_provider == "none":  # check first: a missing provider is the real problem, not a cooldown
        raise HTTPException(status_code=503, detail="Email delivery is not configured on this server. Please contact the administrator.")
    wait = seconds_until_resend_allowed(db, user)
    if wait > 0:
        raise HTTPException(status_code=429, detail=f"A verification email was sent recently. Please wait {wait} seconds before requesting another.",
                            headers={"Retry-After": str(wait)})
    result = deliver_email_token(db, user, "verify")
    audit.record(db, request, "verification_email_" + result.status, user, success=result.status in ("sent", "console"))
    if result.status == "sent":
        return {"detail": "Verification email sent. Check your inbox (and spam folder).", "delivery": "sent"}
    if result.status == "console":
        return {"detail": "Development mode: no email provider is configured, so nothing was actually sent. "
                          "The link was printed in the backend console.", "delivery": "console"}
    if result.status == "not_configured":
        raise HTTPException(status_code=503, detail="Email delivery is not configured on this server. Please contact the administrator.")
    raise HTTPException(status_code=502, detail="We could not send the verification email right now. Please try again in a few minutes.")


@router.post("/resend-verification/public", response_model=Message, status_code=202)
def resend_verification_public(body: ResendPublicIn, request: Request, db: Session = Depends(get_db)):
    """For people who cannot sign in until they verify (REQUIRE_EMAIL_VERIFICATION=true). Account-enumeration safe:
    the answer is the same whether or not the address belongs to an unverified account."""
    enforce(request, "resend-pub", 5, 600)
    enforce(request, "resend-pub-acct", 3, 600, extra=body.email)
    if get_settings().email_provider == "none":
        raise HTTPException(status_code=503, detail="Email delivery is not configured on this server. Please contact the administrator.")
    user = db.scalar(select(User).where(User.email == body.email.lower()))
    if user and user.is_active and not user.email_verified and seconds_until_resend_allowed(db, user) == 0:
        deliver_email_token(db, user, "verify")
    return {"detail": "If that address belongs to an account that still needs verification, a new link has been sent."}


@router.post("/change-password", response_model=UserOut)
def change_password(body: ChangePasswordIn, request: Request, response: Response,
                    user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    enforce(request, "chpw", 5, 300, extra=user.id)
    if not user.password_hash or not verify_password(body.current_password, user.password_hash):
        audit.record(db, request, "password_change_failed", user, success=False)
        raise HTTPException(status_code=400, detail="Current password is incorrect.")
    user.password_hash = hash_password(body.new_password)
    revoke_all_sessions(db, user)       # signs out every other device
    issue_session(db, request, response, user)  # keep this one
    audit.record(db, request, "password_changed", user)
    return user_to_out(user)


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return user_to_out(user)


# ------------------------------------------------------------------ Google OAuth 2.0 / OpenID Connect
def _google_error(code: str):
    from fastapi.responses import RedirectResponse
    return RedirectResponse(f"{get_settings().frontend_url}/login?error={code}", status_code=302)


@router.get("/google/login")
async def google_login(request: Request):
    """Start the authorization-code flow. State + nonce are generated by Authlib and kept in a signed,
    short-lived cookie; they are verified in the callback."""
    s = get_settings()
    if not s.google_enabled:
        return _google_error("google_not_configured")
    from app.services.google import oauth
    redirect_uri = s.effective_google_redirect_uri
    try:
        # select_account: always let the person choose which Google account to use (avoids silent wrong-account sign-in)
        return await oauth.google.authorize_redirect(request, redirect_uri, prompt="select_account")
    except Exception:  # noqa: BLE001  (e.g. Google discovery document unreachable)
        log.exception("google authorize_redirect failed")
        return _google_error("google_unavailable")


@router.get("/google/callback", name="google_callback")
async def google_callback(request: Request, db: Session = Depends(get_db)):
    from fastapi.responses import RedirectResponse
    s = get_settings()
    if not s.google_enabled:
        return _google_error("google_not_configured")
    q = request.query_params
    if q.get("error"):  # user pressed Cancel / denied consent
        return _google_error("google_cancelled" if q.get("error") == "access_denied" else "google_failed")
    from authlib.integrations.base_client import OAuthError
    from app.services.google import oauth, upsert_google_user, verify_id_token_audience
    try:
        token = await oauth.google.authorize_access_token(request)  # checks state, exchanges code, verifies ID token
        info = token.get("userinfo")
        if not info:
            return _google_error("google_failed")
        verify_id_token_audience(dict(info), s.google_client_id)
        user = upsert_google_user(db, dict(info))
    except OAuthError as exc:
        err = exc.error or ""
        if err in ("invalid_client", "unauthorized_client"):  # operator problem: wrong/rotated client id or secret
            log.error("google rejected the OAuth client credentials (%s): check GOOGLE_CLIENT_ID / GOOGLE_CLIENT_SECRET", err)
            return _google_error("google_invalid_credentials")
        log.warning("google oauth rejected: %s", err)  # error code only: never tokens or secrets
        if err == "mismatching_state":
            return _google_error("google_invalid_state")      # state cookie missing/expired (10 min) or tampered with
        if err == "invalid_grant":
            return _google_error("google_expired")            # authorization code expired or already used
        return _google_error("google_failed")
    except HTTPException as exc:
        return _google_error({400: "google_email_unverified", 403: "account_disabled"}.get(exc.status_code, "google_failed"))
    except Exception:  # noqa: BLE001
        log.exception("google oauth failed")
        return _google_error("google_failed")
    resp = RedirectResponse(f"{s.frontend_url}/dashboard", status_code=302)
    issue_session(db, request, resp, user)
    audit.record(db, request, "login_google", user)
    return resp
