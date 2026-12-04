import re
import uuid
from datetime import datetime, time
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, field_validator

ApprovalMode = Literal["review_first", "auto_send"]
_KEY = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,63}$")


def _timezone(value: str) -> str:
    try:
        ZoneInfo(value)
    except (ZoneInfoNotFoundError, ValueError):
        raise ValueError("Unknown time zone (use an IANA name such as America/Sao_Paulo)") from None
    return value


def _https(value: str | None) -> str | None:
    if value in (None, ""):
        return None
    if not value.startswith(("https://", "mailto:", "tel:")):
        raise ValueError("The call-to-action link must start with https://, mailto: or tel:")
    return value


class CampaignBase(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    template_id: uuid.UUID
    segment_id: uuid.UUID
    weekday: int = Field(ge=0, le=6, description="0 = Monday")
    send_time: time
    timezone: str = "UTC"
    reuse_last_content: bool = False
    agent_role_name: str = Field(default="Logistics expert", min_length=1, max_length=100)
    agent_instructions: str = Field(default="", max_length=8000)
    agent_tone: str = Field(default="professional and friendly", max_length=100)
    agent_language: str = Field(default="Brazilian Portuguese", max_length=50)
    agent_max_body_chars: int = Field(default=1500, ge=200, le=10000)
    services_profile: str = Field(default="", max_length=10000)
    cta_text: str = Field(default="", max_length=300)
    cta_url: str | None = Field(default=None, max_length=500)

    @field_validator("timezone")
    @classmethod
    def _tz(cls, v: str) -> str:
        return _timezone(v)

    @field_validator("cta_url")
    @classmethod
    def _cta(cls, v: str | None) -> str | None:
        return _https(v)

    @field_validator("send_time")
    @classmethod
    def _t(cls, v: time) -> time:
        return v.replace(second=0, microsecond=0, tzinfo=None)


class CampaignCreate(CampaignBase):
    approval_mode: ApprovalMode | None = None  # admin only; operators get "review_first"


class CampaignUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    template_id: uuid.UUID | None = None
    segment_id: uuid.UUID | None = None
    weekday: int | None = Field(default=None, ge=0, le=6)
    send_time: time | None = None
    timezone: str | None = None
    reuse_last_content: bool | None = None
    approval_mode: ApprovalMode | None = None
    agent_role_name: str | None = Field(default=None, min_length=1, max_length=100)
    agent_instructions: str | None = Field(default=None, max_length=8000)
    agent_tone: str | None = Field(default=None, max_length=100)
    agent_language: str | None = Field(default=None, max_length=50)
    agent_max_body_chars: int | None = Field(default=None, ge=200, le=10000)
    services_profile: str | None = Field(default=None, max_length=10000)
    cta_text: str | None = Field(default=None, max_length=300)
    cta_url: str | None = Field(default=None, max_length=500)

    @field_validator("timezone")
    @classmethod
    def _tz(cls, v: str | None) -> str | None:
        return None if v is None else _timezone(v)

    @field_validator("cta_url")
    @classmethod
    def _cta(cls, v: str | None) -> str | None:
        return _https(v)

    @field_validator("send_time")
    @classmethod
    def _t(cls, v: time | None) -> time | None:
        return None if v is None else v.replace(second=0, microsecond=0, tzinfo=None)


class CampaignOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    template_id: uuid.UUID
    segment_id: uuid.UUID
    weekday: int
    send_time: time
    timezone: str
    status: str
    reuse_last_content: bool
    approval_mode: str
    agent_role_name: str
    agent_instructions: str
    agent_tone: str
    agent_language: str
    agent_max_body_chars: int
    services_profile: str
    cta_text: str
    cta_url: str | None
    created_at: datetime


class ContentIn(BaseModel):
    values: dict = Field(default_factory=dict)

    @field_validator("values")
    @classmethod
    def _values(cls, v: dict) -> dict:
        out: dict[str, str] = {}
        for key, value in v.items():
            if not _KEY.match(str(key)):
                raise ValueError(
                    f"Invalid name '{key}': use letters, digits and underscore, starting with a letter"
                )
            text = "" if value is None else str(value)
            if len(text) > 5000:
                raise ValueError(f"Value of '{key}' is too long (max 5000 characters)")
            out[str(key)] = text
        if len(out) > 50:
            raise ValueError("At most 50 values per week")
        return out


class ContentOut(BaseModel):
    iso_year: int
    iso_week: int
    values: dict
    locked: bool
