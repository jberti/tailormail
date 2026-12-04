from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.orm import Session as DbSession

from app.api.deps import require_capability
from app.config import get_settings
from app.db import get_db
from app.models.users import User
from app.services.app_settings import get_app_settings
from app.services.audit import audit

router = APIRouter(prefix="/settings", tags=["settings"])
admin = Depends(require_capability("settings.manage"))


class SettingsIn(BaseModel):
    smtp_host: str = Field(default="", max_length=255)
    smtp_port: int = Field(default=587, ge=1, le=65535)
    smtp_username: str = Field(default="", max_length=255)
    smtp_security: Literal["starttls", "tls", "none"] = "starttls"
    from_name: str = Field(default="", max_length=200)
    from_address: EmailStr | Literal[""] = ""
    send_rate_per_minute: int = Field(default=60, ge=1, le=6000)
    agent_rate_per_minute: int = Field(default=30, ge=1, le=6000)
    max_agent_calls_per_run: int = Field(default=2000, ge=1, le=1_000_000)


class SettingsOut(SettingsIn):
    smtp_password_configured: bool


def _out(row) -> SettingsOut:
    return SettingsOut(
        smtp_host=row.smtp_host,
        smtp_port=row.smtp_port,
        smtp_username=row.smtp_username,
        smtp_security=row.smtp_security,
        from_name=row.from_name,
        from_address=row.from_address,
        send_rate_per_minute=row.send_rate_per_minute,
        agent_rate_per_minute=row.agent_rate_per_minute,
        max_agent_calls_per_run=row.max_agent_calls_per_run,
        smtp_password_configured=bool(get_settings().smtp_password),
    )


@router.get("", response_model=SettingsOut)
def read_settings(_: User = admin, db: DbSession = Depends(get_db)):
    return _out(get_app_settings(db))


@router.put("", response_model=SettingsOut)
def save_settings(body: SettingsIn, actor: User = admin, db: DbSession = Depends(get_db)):
    row = get_app_settings(db)
    for key, value in body.model_dump().items():
        setattr(row, key, str(value) if key == "from_address" else value)
    audit(
        db,
        actor,
        "settings.update",
        "settings",
        row.id,
        {"smtp_host": row.smtp_host, "from_address": row.from_address},
    )
    return _out(row)
