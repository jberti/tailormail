import secrets
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as DbSession

from app.api.deps import require_capability
from app.db import get_db
from app.models.system import DeviceToken
from app.models.users import ROLE_ADMIN, User
from app.schemas.auth import TemporaryPassword, UserCreate, UserOut, UserUpdate
from app.services import auth as auth_service
from app.services.audit import audit

router = APIRouter(prefix="/users", tags=["users"])
admin = Depends(require_capability("users.manage"))


@router.get("", response_model=list[UserOut])
def list_users(_: User = admin, db: DbSession = Depends(get_db)):
    return db.scalars(select(User).order_by(User.email)).all()


@router.post("", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def create_user(body: UserCreate, actor: User = admin, db: DbSession = Depends(get_db)):
    user = User(
        email=str(body.email).lower(),
        password_hash=auth_service.hash_password(body.password),
        role=body.role,
        must_change_password=True,
    )
    db.add(user)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "A user with this email already exists") from None
    audit(db, actor, "user.create", "user", user.id, {"email": user.email, "role": user.role})
    return user


def _lock_admins(db: DbSession) -> list[User]:
    return list(
        db.scalars(
            select(User).where(User.role == ROLE_ADMIN, User.is_active.is_(True)).with_for_update()
        ).all()
    )


@router.patch("/{user_id}", response_model=UserOut)
def update_user(user_id: uuid.UUID, body: UserUpdate, actor: User = admin, db: DbSession = Depends(get_db)):
    # Lock every active admin first so concurrent demotions are serialised (design 4.1).
    admins = _lock_admins(db)
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")
    new_role = body.role if body.role is not None else user.role
    new_active = body.is_active if body.is_active is not None else user.is_active
    was_active_admin = user.role == ROLE_ADMIN and user.is_active
    stays_active_admin = new_role == ROLE_ADMIN and new_active
    if was_active_admin and not stays_active_admin:
        remaining = [a for a in admins if a.id != user.id]
        if not remaining:
            raise HTTPException(status.HTTP_409_CONFLICT, "At least one active admin is required")
    changes: dict = {}
    if new_role != user.role:
        changes["role"] = new_role
    if new_active != user.is_active:
        changes["is_active"] = new_active
    user.role = new_role
    user.is_active = new_active
    if not new_active:
        auth_service.revoke_user_sessions(db, user)
        db.execute(delete(DeviceToken).where(DeviceToken.user_id == user.id))
    audit(db, actor, "user.update", "user", user.id, changes)
    return user


@router.post("/{user_id}/reset-password", response_model=TemporaryPassword)
def reset_password(user_id: uuid.UUID, actor: User = admin, db: DbSession = Depends(get_db)):
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")
    temporary = secrets.token_urlsafe(12)
    user.password_hash = auth_service.hash_password(temporary)
    user.must_change_password = True
    auth_service.revoke_user_sessions(db, user)
    audit(db, actor, "user.reset_password", "user", user.id)
    return TemporaryPassword(temporary_password=temporary)
