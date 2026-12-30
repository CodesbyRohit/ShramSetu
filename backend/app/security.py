import hashlib
import secrets
import uuid
from dataclasses import dataclass
from datetime import timedelta

from fastapi import Cookie, Depends, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.errors import AppError
from app.models import AuditEvent, AuthSession, now

COOKIE = "shramsetu_session"


def digest(secret: str) -> str:
    """All our secrets are random and high-entropy, so a plain SHA-256 is enough."""
    return hashlib.sha256(secret.encode()).hexdigest()


def start_session(db: Session, response: Response, *, worker_id=None, employer_id=None) -> None:
    settings = get_settings()
    token = secrets.token_urlsafe(32)
    lifetime = timedelta(days=settings.session_days)
    db.add(AuthSession(
        token_hash=digest(token), worker_id=worker_id, employer_id=employer_id, expires_at=now() + lifetime,
    ))
    response.set_cookie(
        COOKIE, token, max_age=int(lifetime.total_seconds()), httponly=True, samesite="lax",
        secure=settings.cookie_secure, path="/",
    )


@dataclass(frozen=True)
class Principal:
    role: str  # "worker" | "employer"
    id: uuid.UUID


def current_principal(
    db: Session = Depends(get_db), token: str | None = Cookie(default=None, alias=COOKIE),
) -> Principal:
    row = token and db.scalar(
        select(AuthSession).where(AuthSession.token_hash == digest(token), AuthSession.expires_at > now())
    )
    if not row:
        raise AppError(401, "not_signed_in", "Start or sign in first.")
    return Principal("worker", row.worker_id) if row.worker_id else Principal("employer", row.employer_id)


def require_worker(who: Principal = Depends(current_principal)) -> Principal:
    if who.role != "worker":
        raise AppError(403, "wrong_role", "Only the worker can do this.")
    return who


def require_employer(who: Principal = Depends(current_principal)) -> Principal:
    if who.role != "employer":
        raise AppError(403, "wrong_role", "Only an employer can do this.")
    return who


def audit(db: Session, who: Principal, worker_id: uuid.UUID, action: str, **detail) -> None:
    db.add(AuditEvent(actor_role=who.role, actor_id=who.id, worker_id=worker_id, action=action, detail=detail))
