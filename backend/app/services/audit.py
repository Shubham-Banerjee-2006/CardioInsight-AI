import logging

from fastapi import Request
from sqlalchemy.orm import Session

from app.core.ratelimit import client_ip, hash_key
from app.models import AuditLog, User

log = logging.getLogger("audit")


def record(db: Session, request: Request | None, action: str, user: User | None = None, *, user_id: str | None = None,
           resource: str | None = None, resource_id: str | None = None, success: bool = True, detail: str | None = None,
           commit: bool = True) -> None:
    """Append an audit entry. Never include passwords, tokens or health values in `detail`."""
    entry = AuditLog(
        user_id=user.id if user else user_id, actor_role=user.role.value if user else None, action=action,
        resource=resource, resource_id=resource_id, success=success,
        ip_hash=hash_key(client_ip(request)) if request is not None else None, detail=(detail or None))
    db.add(entry)
    if commit:
        db.commit()
    log.info("audit", extra={"event": action})
