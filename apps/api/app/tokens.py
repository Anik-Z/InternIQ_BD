"""Refresh-token issuing, rotation and revocation (stored hashed)."""
import base64
import hashlib
import os
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from .matching import ensure_utc
from .models import RefreshToken, User

REFRESH_DAYS = int(os.getenv("REFRESH_TOKEN_DAYS", "7"))


def _hash(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


def issue_refresh_token(db: Session, user: User) -> str:
    raw = base64.urlsafe_b64encode(os.urandom(32)).decode().rstrip("=")
    db.add(RefreshToken(
        user_id=user.id,
        token_hash=_hash(raw),
        expires_at=datetime.now(timezone.utc) + timedelta(days=REFRESH_DAYS),
    ))
    db.flush()
    return raw


def rotate_refresh_token(db: Session, raw: str) -> tuple[User, str]:
    if not raw or len(raw) > 512:
        raise HTTPException(401, "Invalid refresh token")
    row = db.scalar(select(RefreshToken).where(
        RefreshToken.token_hash == _hash(raw),
        RefreshToken.revoked_at.is_(None),
    ))
    if not row or ensure_utc(row.expires_at) <= datetime.now(timezone.utc):
        raise HTTPException(401, "Invalid or expired refresh token")
    user = db.get(User, row.user_id)
    if not user or not user.is_active:
        raise HTTPException(401, "Account unavailable")
    new_raw = issue_refresh_token(db, user)
    row.revoked_at = datetime.now(timezone.utc)
    row.replaced_by_token_hash = _hash(new_raw)
    db.commit()
    return user, new_raw


def revoke_all_sessions(db: Session, user: User) -> int:
    rows = db.scalars(select(RefreshToken).where(
        RefreshToken.user_id == user.id,
        RefreshToken.revoked_at.is_(None),
    )).all()
    now = datetime.now(timezone.utc)
    for row in rows:
        row.revoked_at = now
    db.commit()
    return len(rows)
