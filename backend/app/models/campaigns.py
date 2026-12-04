import uuid
from datetime import datetime, time

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    Time,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.models.base import IdMixin, TimestampMixin, utcnow

CAMPAIGN_ACTIVE = "active"
CAMPAIGN_PAUSED = "paused"
APPROVAL_REVIEW = "review_first"
APPROVAL_AUTO = "auto_send"

DEFAULT_ROLE_NAME = "Logistics expert"


class Template(Base, IdMixin, TimestampMixin):
    __tablename__ = "templates"

    name: Mapped[str] = mapped_column(String(200))
    subject_prefix: Mapped[str | None] = mapped_column(String(100), nullable=True)
    html_frame: Mapped[str] = mapped_column(Text)
    version: Mapped[int] = mapped_column(Integer, default=1)


class Campaign(Base, IdMixin, TimestampMixin):
    __tablename__ = "campaigns"

    name: Mapped[str] = mapped_column(String(200))
    template_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("templates.id"))
    segment_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("segments.id"))
    weekday: Mapped[int] = mapped_column(Integer)  # 0 = Monday
    send_time: Mapped[time] = mapped_column(Time)
    timezone: Mapped[str] = mapped_column(String(64), default="UTC")
    status: Mapped[str] = mapped_column(String(20), default=CAMPAIGN_ACTIVE)
    reuse_last_content: Mapped[bool] = mapped_column(Boolean, default=False)
    approval_mode: Mapped[str] = mapped_column(String(20), default=APPROVAL_REVIEW)
    agent_role_name: Mapped[str] = mapped_column(String(100), default=DEFAULT_ROLE_NAME)
    agent_instructions: Mapped[str] = mapped_column(Text, default="")
    agent_tone: Mapped[str] = mapped_column(String(100), default="professional and friendly")
    agent_language: Mapped[str] = mapped_column(String(50), default="Brazilian Portuguese")
    agent_max_body_chars: Mapped[int] = mapped_column(Integer, default=1500)
    services_profile: Mapped[str] = mapped_column(Text, default="")
    cta_text: Mapped[str] = mapped_column(String(300), default="")
    cta_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    # Occurrences before this instant never create runs: set when the campaign is created and on resume.
    schedule_from: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class WeeklyContent(Base, IdMixin, TimestampMixin):
    __tablename__ = "weekly_contents"
    __table_args__ = (UniqueConstraint("campaign_id", "iso_year", "iso_week", name="uq_content_week"),)

    campaign_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("campaigns.id", ondelete="CASCADE"), index=True
    )
    iso_year: Mapped[int] = mapped_column(Integer)
    iso_week: Mapped[int] = mapped_column(Integer)
    values: Mapped[dict] = mapped_column(JSONB, default=dict)


RUN_SCHEDULED = "scheduled"
RUN_GENERATING = "generating"
RUN_AWAITING_APPROVAL = "awaiting_approval"
RUN_SENDING = "sending"
RUN_COMPLETED = "completed"
RUN_FAILED = "failed"
RUN_SKIPPED = "skipped"
RUN_MISSED = "missed"


class Run(Base, IdMixin, TimestampMixin):
    __tablename__ = "runs"
    __table_args__ = (UniqueConstraint("campaign_id", "iso_year", "iso_week", name="uq_run_week"),)

    campaign_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("campaigns.id", ondelete="CASCADE"), index=True
    )
    iso_year: Mapped[int] = mapped_column(Integer)
    iso_week: Mapped[int] = mapped_column(Integer)
    scheduled_for: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(30), default=RUN_SCHEDULED, index=True)
    trigger: Mapped[str] = mapped_column(String(20), default="schedule")
    content_snapshot: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    agent_snapshot: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    template_snapshot: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    totals: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    agent_calls: Mapped[int] = mapped_column(Integer, default=0)
    locked_by: Mapped[str | None] = mapped_column(String(100), nullable=True)
    locked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


MSG_PENDING = "pending"
MSG_GENERATING = "generating"
MSG_DRAFT = "draft"
MSG_APPROVED = "approved"
MSG_SENDING = "sending"
MSG_SENT = "sent"
MSG_FAILED = "failed"
MSG_BOUNCED = "bounced"
MSG_REJECTED = "rejected"
MSG_SKIPPED = "skipped"
MSG_FINAL = (MSG_SENT, MSG_FAILED, MSG_BOUNCED, MSG_REJECTED, MSG_SKIPPED)


class Message(Base, IdMixin, TimestampMixin):
    __tablename__ = "messages"
    __table_args__ = (
        UniqueConstraint("campaign_id", "recipient_id", "iso_year", "iso_week", name="uq_message_week"),
    )

    run_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("runs.id", ondelete="CASCADE"), index=True
    )
    campaign_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("campaigns.id", ondelete="CASCADE")
    )
    recipient_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("recipients.id", ondelete="SET NULL"), nullable=True, index=True
    )
    recipient_email: Mapped[str] = mapped_column(String(320))
    iso_year: Mapped[int] = mapped_column(Integer)
    iso_week: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(20), default=MSG_PENDING, index=True)
    subject: Mapped[str | None] = mapped_column(String(300), nullable=True)
    agent_body_html: Mapped[str | None] = mapped_column(Text, nullable=True)  # editable part of the body
    body_html: Mapped[str | None] = mapped_column(Text, nullable=True)
    body_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    next_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    generated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    approved_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
