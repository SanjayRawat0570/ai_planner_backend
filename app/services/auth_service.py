"""Authentication logic: registration, login, and refresh-token rotation."""
from __future__ import annotations

import hashlib
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import (
    create_access_token,
    create_refresh_token,
    hash_password,
    verify_password,
)
from app.models.refresh_token import RefreshToken
from app.models.user import User
from app.schemas.auth import TokenPair, UserCreate


class AuthError(Exception):
    """Raised for auth failures (bad credentials, duplicate email, etc.)."""


def _hash_token(token: str) -> str:
    """SHA-256 hash used to store refresh tokens without keeping the raw value."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def register_user(db: Session, payload: UserCreate) -> User:
    """Create a new user, rejecting duplicate emails."""
    email = payload.email.lower().strip()
    existing = db.execute(select(User).where(User.email == email)).scalar_one_or_none()
    if existing is not None:
        raise AuthError("An account with this email already exists.")

    user = User(
        email=email,
        hashed_password=hash_password(payload.password),
        display_name=payload.display_name,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def authenticate(db: Session, email: str, password: str) -> User:
    """Return the user if the email/password are valid, else raise AuthError."""
    email = email.lower().strip()
    user = db.execute(select(User).where(User.email == email)).scalar_one_or_none()
    if user is None or not verify_password(password, user.hashed_password):
        raise AuthError("Incorrect email or password.")
    return user


def issue_token_pair(db: Session, user: User) -> TokenPair:
    """Create a new access+refresh pair and persist the refresh token hash."""
    access = create_access_token(str(user.id))
    refresh = create_refresh_token(str(user.id))

    db.add(
        RefreshToken(
            user_id=user.id,
            token_hash=_hash_token(refresh),
            expires_at=datetime.now(timezone.utc)
            + timedelta(days=settings.refresh_token_expire_days),
        )
    )
    db.commit()
    return TokenPair(access_token=access, refresh_token=refresh)


def rotate_refresh_token(db: Session, user_id: uuid.UUID, raw_refresh: str) -> str:
    """Validate a refresh token against the DB and return a new access token.

    The refresh record must exist, be unrevoked, and unexpired.
    """
    token_hash = _hash_token(raw_refresh)
    record = db.execute(
        select(RefreshToken).where(
            RefreshToken.token_hash == token_hash,
            RefreshToken.user_id == user_id,
        )
    ).scalar_one_or_none()

    if record is None or record.revoked:
        raise AuthError("Refresh token is invalid or has been revoked.")

    # SQLite returns naive datetimes; treat stored values as UTC for comparison.
    expires_at = record.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at < datetime.now(timezone.utc):
        raise AuthError("Refresh token has expired. Please log in again.")

    return create_access_token(str(user_id))


def revoke_refresh_token(db: Session, raw_refresh: str) -> None:
    """Revoke a refresh token (logout). Silently ignores unknown tokens."""
    token_hash = _hash_token(raw_refresh)
    record = db.execute(
        select(RefreshToken).where(RefreshToken.token_hash == token_hash)
    ).scalar_one_or_none()
    if record is not None:
        record.revoked = True
        db.commit()
