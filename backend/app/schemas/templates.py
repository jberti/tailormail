import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class TemplateIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    subject_prefix: str | None = Field(default=None, max_length=100)
    html_frame: str = Field(min_length=1, max_length=200_000)


class TemplateOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    subject_prefix: str | None
    html_frame: str
    version: int
    created_at: datetime
    updated_at: datetime


class ValidateRequest(BaseModel):
    html_frame: str = Field(min_length=1, max_length=200_000)
    segment_id: uuid.UUID | None = None
    content: dict = Field(default_factory=dict)


class ValidateResponse(BaseModel):
    valid: bool
    errors: list[str]
    missing: list[dict]
