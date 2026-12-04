from datetime import datetime

from sqlalchemy import DateTime, Index, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.models.base import IdMixin, TimestampMixin

TYPE_CLIENT = "client"
TYPE_PROSPECT = "prospect"
RECIPIENT_TYPES = (TYPE_CLIENT, TYPE_PROSPECT)

STATUS_ACTIVE = "active"
STATUS_UNSUBSCRIBED = "unsubscribed"
STATUS_BOUNCED = "bounced"


class Recipient(Base, IdMixin, TimestampMixin):
    __tablename__ = "recipients"
    __table_args__ = (
        Index("ix_recipients_status_type", "status", "type"),
        Index("ix_recipients_fields", "fields", postgresql_using="gin"),
    )

    email: Mapped[str] = mapped_column(String(320), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(200), default="")
    type: Mapped[str] = mapped_column(String(20), default=TYPE_PROSPECT)
    fields: Mapped[dict] = mapped_column(JSONB, default=dict)
    status: Mapped[str] = mapped_column(String(20), default=STATUS_ACTIVE)
    unsubscribed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    bounced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Segment(Base, IdMixin, TimestampMixin):
    __tablename__ = "segments"

    name: Mapped[str] = mapped_column(String(200))
    filter: Mapped[dict] = mapped_column(JSONB, default=dict)
