import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

RecipientType = Literal["client", "prospect"]


def _clean_fields(value: dict) -> dict[str, str]:
    out: dict[str, str] = {}
    for k, v in (value or {}).items():
        key = str(k).strip()
        if not key:
            continue
        if len(key) > 64:
            raise ValueError("Field names must have at most 64 characters")
        text = "" if v is None else str(v).strip()
        if len(text) > 1000:
            raise ValueError(f"Field '{key}' is too long (max 1000 characters)")
        out[key] = text
    return out


class RecipientCreate(BaseModel):
    email: EmailStr
    name: str = Field(default="", max_length=200)
    type: RecipientType = "prospect"
    fields: dict = Field(default_factory=dict)

    @field_validator("fields")
    @classmethod
    def _fields(cls, v: dict) -> dict:
        return _clean_fields(v)


class RecipientUpdate(BaseModel):
    email: EmailStr | None = None
    name: str | None = Field(default=None, max_length=200)
    type: RecipientType | None = None
    fields: dict | None = None

    @field_validator("fields")
    @classmethod
    def _fields(cls, v: dict | None) -> dict | None:
        return None if v is None else _clean_fields(v)


class RecipientOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    name: str
    type: str
    fields: dict
    status: str
    unsubscribed_at: datetime | None
    bounced_at: datetime | None
    created_at: datetime


class RecipientPage(BaseModel):
    items: list[RecipientOut]
    total: int


class RejectedRow(BaseModel):
    row: int
    reason: str


class ImportResult(BaseModel):
    created: int
    updated: int
    rejected: list[RejectedRow]


class SegmentFilter(BaseModel):
    type: RecipientType | None = None
    fields: dict = Field(default_factory=dict)

    @field_validator("fields")
    @classmethod
    def _fields(cls, v: dict) -> dict:
        return _clean_fields(v)


class SegmentIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    filter: SegmentFilter = Field(default_factory=SegmentFilter)


class SegmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    filter: dict
    created_at: datetime


class SegmentCount(BaseModel):
    count: int
