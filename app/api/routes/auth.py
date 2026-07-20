"""Authentication routes: register, login, refresh, logout, me."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from jose import JWTError
from sqlalchemy.orm import Session

from app.core.deps import get_current_user, get_db
from app.core.security import REFRESH_TOKEN_TYPE, decode_token
from app.models.user import User
from app.schemas.auth import (
    AccessTokenOut,
    RefreshRequest,
    TokenPair,
    UserCreate,
    UserOut,
)
from app.services import auth_service
from app.services.auth_service import AuthError

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/register", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def register(payload: UserCreate, db: Session = Depends(get_db)) -> User:
    """Register a new user account."""
    try:
        return auth_service.register_user(db, payload)
    except AuthError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc


@router.post("/login", response_model=TokenPair)
def login(
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db),
) -> TokenPair:
    """Log in with email (as username) + password; returns an access/refresh pair.

    Uses OAuth2PasswordRequestForm so Swagger's Authorize dialog works, and so
    the frontend can post standard form fields.
    """
    try:
        user = auth_service.authenticate(db, form_data.username, form_data.password)
    except AuthError as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, str(exc)) from exc
    return auth_service.issue_token_pair(db, user)


@router.post("/refresh", response_model=AccessTokenOut)
def refresh(payload: RefreshRequest, db: Session = Depends(get_db)) -> AccessTokenOut:
    """Exchange a valid refresh token for a new access token."""
    try:
        claims = decode_token(payload.refresh_token, expected_type=REFRESH_TOKEN_TYPE)
        import uuid

        user_id = uuid.UUID(str(claims["sub"]))
        access = auth_service.rotate_refresh_token(db, user_id, payload.refresh_token)
    except (JWTError, KeyError, ValueError) as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid refresh token") from exc
    except AuthError as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, str(exc)) from exc
    return AccessTokenOut(access_token=access)


@router.post("/logout")
def logout(payload: RefreshRequest, db: Session = Depends(get_db)) -> dict[str, str]:
    """Revoke the given refresh token."""
    auth_service.revoke_refresh_token(db, payload.refresh_token)
    return {"detail": "Logged out."}


@router.get("/me", response_model=UserOut)
def me(current_user: User = Depends(get_current_user)) -> User:
    """Return the currently authenticated user."""
    return current_user
