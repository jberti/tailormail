from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session as DbSession

from app.api.deps import current_user
from app.db import get_db
from app.models.users import User
from app.schemas.auth import (
    ChangePasswordRequest,
    LoginRequest,
    RefreshRequest,
    TokenResponse,
    UserOut,
)
from app.services import auth as auth_service
from app.services.audit import audit

router = APIRouter(prefix="/auth", tags=["auth"])


def _tokens(db: DbSession, user: User, refresh: str) -> TokenResponse:
    return TokenResponse(
        access_token=auth_service.create_access_token(user),
        refresh_token=refresh,
        user=UserOut.model_validate(user),
    )


@router.post("/login", response_model=TokenResponse)
def login(body: LoginRequest, request: Request, db: DbSession = Depends(get_db)):
    ip = request.client.host if request.client else "unknown"
    keys = (f"ip:{ip}", f"email:{body.email.strip().lower()}")
    limiter = auth_service.login_limiter
    if limiter.blocked(*keys):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Too many failed attempts, try again later")
    try:
        user = auth_service.authenticate(db, body.email, body.password)
    except auth_service.AuthError:
        limiter.record_failure(*keys)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid credentials") from None
    limiter.reset(*keys)
    refresh = auth_service.issue_refresh_token(db, user, request.headers.get("user-agent", "")[:100])
    return _tokens(db, user, refresh)


@router.post("/refresh", response_model=TokenResponse)
def refresh(body: RefreshRequest, db: DbSession = Depends(get_db)):
    try:
        user, token = auth_service.rotate_refresh_token(db, body.refresh_token)
    except auth_service.AuthError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid refresh token") from None
    return _tokens(db, user, token)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(body: RefreshRequest, user: User = Depends(current_user), db: DbSession = Depends(get_db)):
    auth_service.revoke_refresh_token(db, body.refresh_token)


@router.post("/change-password", response_model=TokenResponse)
def change_password(
    body: ChangePasswordRequest, user: User = Depends(current_user), db: DbSession = Depends(get_db)
):
    if not auth_service.verify_password(user.password_hash, body.current_password):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Current password is incorrect")
    user.password_hash = auth_service.hash_password(body.new_password)
    user.must_change_password = False
    auth_service.revoke_user_sessions(db, user)
    refresh_token = auth_service.issue_refresh_token(db, user)
    audit(db, user, "user.change_password", "user", user.id)
    return _tokens(db, user, refresh_token)


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(current_user)):
    return user
