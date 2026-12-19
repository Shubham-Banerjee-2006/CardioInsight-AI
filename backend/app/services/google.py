"""Google OAuth (OpenID Connect) via Authlib. Active only when GOOGLE_CLIENT_ID/SECRET are set."""
from authlib.integrations.starlette_client import OAuth
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import utcnow
from app.models import Role, User

oauth = OAuth()
GOOGLE_METADATA_URL = "https://accounts.google.com/.well-known/openid-configuration"


def register_google(client_id: str, client_secret: str, metadata_url: str = GOOGLE_METADATA_URL, overwrite: bool = False) -> None:
    """Register the Google OpenID Connect client. Authlib then enforces, on every callback: the `state` we issued
    (CSRF), the `nonce` we issued (replay), PKCE S256 (code interception), and the ID token's signature (Google's JWKS),
    issuer, audience (our client id) and expiry. ``metadata_url`` is overridable only so tests can point at a local
    OpenID provider; production always uses Google's."""
    oauth.register(name="google", client_id=client_id, client_secret=client_secret, server_metadata_url=metadata_url,
                   client_kwargs={"scope": "openid email profile", "code_challenge_method": "S256"}, overwrite=overwrite)
    oauth._clients.pop("google", None)  # drop any cached client built from an earlier registration


_s = get_settings()
if _s.google_enabled:
    register_google(_s.google_client_id, _s.google_client_secret)


def verify_id_token_audience(info: dict, client_id: str) -> None:
    """OpenID Connect Core 3.1.3.7: the ID token must have been issued for THIS application. Authlib validates `azp`
    but does not by itself insist that `aud` contains our client id, so this is enforced explicitly (defense in depth)."""
    aud = info.get("aud")
    audiences = list(aud) if isinstance(aud, (list, tuple)) else [aud]
    azp = info.get("azp")
    if client_id not in audiences or (azp is not None and azp != client_id):
        raise HTTPException(status_code=401, detail="The ID token was not issued for this application.")


def upsert_google_user(db: Session, info: dict) -> User:
    """Find or create the user for a verified Google identity. Pure DB logic, unit-tested with fake claims."""
    sub, email = info.get("sub"), (info.get("email") or "").lower()
    if not sub or not email or not info.get("email_verified"):
        raise HTTPException(status_code=400, detail="Google account email is not verified.")
    user = db.scalar(select(User).where(User.google_sub == sub))
    if not user:
        user = db.scalar(select(User).where(User.email == email))
        if user:  # link only because Google asserts the same, verified email
            if not user.email_verified:
                # The password on an unverified account may have been set by someone who does not control
                # this mailbox (pre-registration hijack). Drop it and sign out any existing session.
                user.password_hash = None
                user.token_version += 1
            user.google_sub = sub
            user.email_verified = True
        else:
            name = (info.get("name") or email.split("@")[0])[:100]
            user = User(email=email, full_name=name, google_sub=sub, email_verified=True, role=Role.USER, is_active=True,
                        terms_accepted_at=utcnow())
            db.add(user)
    if not user.is_active:
        raise HTTPException(status_code=403, detail="This account has been disabled.")
    db.commit()
    return user
