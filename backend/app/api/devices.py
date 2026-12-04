import re
import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select, update
from sqlalchemy.orm import Session as DbSession

from app.api.deps import require_capability, require_user
from app.db import get_db
from app.models.base import utcnow
from app.models.system import DeviceToken, Notification
from app.models.users import User

router = APIRouter(tags=["notifications"])
_TOKEN = re.compile(r"^Expo(nent)?PushToken\[[A-Za-z0-9_\-]+\]$")


class DeviceIn(BaseModel):
    expo_push_token: str = Field(max_length=255)
    platform: str = Field(default="", max_length=20)

    @field_validator("expo_push_token")
    @classmethod
    def _valid(cls, v: str) -> str:
        if not _TOKEN.match(v):
            raise ValueError("Not an Expo push token")
        return v


class DeviceOut(BaseModel):
    expo_push_token: str
    platform: str


class NotificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    kind: str
    run_id: uuid.UUID | None
    message: str
    read_at: datetime | None
    created_at: datetime


@router.post("/devices", response_model=DeviceOut, status_code=status.HTTP_201_CREATED)
def register_device(
    body: DeviceIn,
    user: User = Depends(require_capability("devices.manage")),
    db: DbSession = Depends(get_db),
):
    """Register (or move to this user) the device that should receive push notifications."""
    row = db.scalar(select(DeviceToken).where(DeviceToken.expo_push_token == body.expo_push_token))
    if row is None:
        row = DeviceToken(user_id=user.id, expo_push_token=body.expo_push_token, platform=body.platform)
        db.add(row)
    else:
        row.user_id = user.id
        row.platform = body.platform
    db.flush()
    return DeviceOut(expo_push_token=row.expo_push_token, platform=row.platform)


@router.delete("/devices/{token}", status_code=status.HTTP_204_NO_CONTENT)
def unregister_device(
    token: str, user: User = Depends(require_capability("devices.manage")), db: DbSession = Depends(get_db)
):
    row = db.scalar(
        select(DeviceToken).where(DeviceToken.expo_push_token == token, DeviceToken.user_id == user.id)
    )
    if row is not None:
        db.delete(row)


@router.get("/notifications", response_model=list[NotificationOut])
def list_notifications(
    unread: bool = False,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    user: User = Depends(require_user),
    db: DbSession = Depends(get_db),
):
    query = select(Notification).where(Notification.user_id == user.id)
    if unread:
        query = query.where(Notification.read_at.is_(None))
    return db.scalars(query.order_by(Notification.created_at.desc()).limit(limit).offset(offset)).all()


@router.post("/notifications/read-all", status_code=status.HTTP_204_NO_CONTENT)
def read_all(user: User = Depends(require_user), db: DbSession = Depends(get_db)):
    db.execute(
        update(Notification)
        .where(Notification.user_id == user.id, Notification.read_at.is_(None))
        .values(read_at=utcnow())
    )


@router.post("/notifications/{notification_id}/read", response_model=NotificationOut)
def read_one(notification_id: uuid.UUID, user: User = Depends(require_user), db: DbSession = Depends(get_db)):
    row = db.get(Notification, notification_id)
    if row is None or row.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Notification not found")
    if row.read_at is None:
        row.read_at = utcnow()
    return row
