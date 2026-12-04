import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import CursorResult, func, select, update
from sqlalchemy.orm import Session as DbSession

from app.api.deps import require_capability
from app.db import get_db
from app.models.base import utcnow
from app.models.campaigns import (
    MSG_APPROVED,
    MSG_DRAFT,
    MSG_FAILED,
    MSG_PENDING,
    MSG_REJECTED,
    RUN_FAILED,
    RUN_GENERATING,
    RUN_MISSED,
    RUN_SCHEDULED,
    RUN_SKIPPED,
    Campaign,
    Message,
    Run,
)
from app.models.recipients import Recipient
from app.models.users import User
from app.services import rendering
from app.services.audit import audit
from app.services.runs import message_counts, run_totals
from app.services.unsubscribe import unsubscribe_url

router = APIRouter(tags=["runs"])
view = Depends(require_capability("runs.view"))
review = Depends(require_capability("messages.review"))


class RunOut(BaseModel):
    id: uuid.UUID
    campaign_id: uuid.UUID
    campaign_name: str | None
    iso_year: int
    iso_week: int
    status: str
    trigger: str
    scheduled_for: datetime
    error: str | None
    agent_calls: int
    totals: dict


class MessageSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    run_id: uuid.UUID
    recipient_email: str
    status: str
    subject: str | None
    attempts: int
    error: str | None
    sent_at: datetime | None
    generated_at: datetime | None


class MessageDetail(MessageSummary):
    agent_body_html: str | None
    body_html: str | None
    body_text: str | None


class MessageEdit(BaseModel):
    subject: str | None = Field(default=None, min_length=1, max_length=300)
    agent_body_html: str | None = Field(default=None, min_length=1, max_length=50_000)


class BulkResult(BaseModel):
    changed: int


def _run_out(db: DbSession, run: Run) -> RunOut:
    campaign = db.get(Campaign, run.campaign_id)
    return RunOut(
        id=run.id,
        campaign_id=run.campaign_id,
        campaign_name=campaign.name if campaign else None,
        iso_year=run.iso_year,
        iso_week=run.iso_week,
        status=run.status,
        trigger=run.trigger,
        scheduled_for=run.scheduled_for,
        error=run.error,
        agent_calls=run.agent_calls,
        totals=run_totals(message_counts(db, run.id)),
    )


def _get_run(db: DbSession, run_id: uuid.UUID) -> Run:
    run = db.get(Run, run_id)
    if run is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Run not found")
    return run


def _get_message(db: DbSession, message_id: uuid.UUID) -> Message:
    message = db.get(Message, message_id)
    if message is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Message not found")
    return message


@router.get("/runs", response_model=list[RunOut])
def list_runs(
    campaign_id: uuid.UUID | None = None,
    status_: str | None = Query(None, alias="status"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    _: User = view,
    db: DbSession = Depends(get_db),
):
    query = select(Run)
    if campaign_id:
        query = query.where(Run.campaign_id == campaign_id)
    if status_:
        query = query.where(Run.status == status_)
    rows = db.scalars(query.order_by(Run.scheduled_for.desc()).limit(limit).offset(offset)).all()
    return [_run_out(db, r) for r in rows]


@router.get("/runs/{run_id}", response_model=RunOut)
def read_run(run_id: uuid.UUID, _: User = view, db: DbSession = Depends(get_db)):
    return _run_out(db, _get_run(db, run_id))


@router.get("/runs/{run_id}/messages", response_model=list[MessageSummary])
def list_run_messages(
    run_id: uuid.UUID,
    status_: str | None = Query(None, alias="status"),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    _: User = view,
    db: DbSession = Depends(get_db),
):
    _get_run(db, run_id)
    query = select(Message).where(Message.run_id == run_id)
    if status_:
        query = query.where(Message.status == status_)
    return db.scalars(query.order_by(Message.recipient_email).limit(limit).offset(offset)).all()


@router.post("/runs/{run_id}/approve-all", response_model=BulkResult)
def approve_all(run_id: uuid.UUID, actor: User = review, db: DbSession = Depends(get_db)):
    run = _get_run(db, run_id)
    result: CursorResult = db.execute(  # type: ignore[assignment]
        update(Message)
        .where(Message.run_id == run.id, Message.status == MSG_DRAFT)
        .values(status=MSG_APPROVED, approved_by=actor.id, updated_at=utcnow())
    )
    audit(db, actor, "run.approve_all", "run", run.id, {"approved": result.rowcount})
    return BulkResult(changed=result.rowcount)


@router.post("/runs/{run_id}/retry-failed", response_model=BulkResult)
def retry_failed(run_id: uuid.UUID, actor: User = review, db: DbSession = Depends(get_db)):
    """Re-queue failed messages of the same run. The unique message key prevents a second email for the
    same campaign and week; messages whose delivery state is unknown after a crash can be re-sent here by
    explicit choice."""
    run = _get_run(db, run_id)
    if run.locked_by is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "The run is being processed right now; try again soon")
    total = db.scalar(select(func.count()).select_from(Message).where(Message.run_id == run.id)) or 0
    if total == 0 and run.status in (RUN_FAILED, RUN_SKIPPED, RUN_MISSED):
        run.status, run.error, run.trigger = RUN_SCHEDULED, None, "manual_retry"
        audit(db, actor, "run.retry", "run", run.id, {"mode": "restart"})
        return BulkResult(changed=0)
    failed = db.scalars(select(Message).where(Message.run_id == run.id, Message.status == MSG_FAILED)).all()
    for message in failed:
        generated = message.body_html is not None
        message.status = MSG_APPROVED if generated else MSG_PENDING
        message.attempts = 0
        message.next_attempt_at = None
        message.error = None
    if failed:
        run.agent_calls = 0  # a manual retry gets a fresh call budget
        run.error = None
        db.flush()
        counts = message_counts(db, run.id)
        run.status = RUN_GENERATING if counts.get(MSG_PENDING) else "sending"
        audit(db, actor, "run.retry", "run", run.id, {"mode": "messages", "count": len(failed)})
    return BulkResult(changed=len(failed))


@router.get("/messages/{message_id}", response_model=MessageDetail)
def read_message(message_id: uuid.UUID, _: User = view, db: DbSession = Depends(get_db)):
    return _get_message(db, message_id)


@router.patch("/messages/{message_id}", response_model=MessageDetail)
def edit_message(
    message_id: uuid.UUID, body: MessageEdit, actor: User = review, db: DbSession = Depends(get_db)
):
    message = _get_message(db, message_id)
    if message.status != MSG_DRAFT:
        raise HTTPException(status.HTTP_409_CONFLICT, "Only drafts can be edited")
    if body.subject is not None:
        subject = body.subject.strip()
        if "\n" in subject or "\r" in subject:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "The subject must be a single line")
        message.subject = subject
    if body.agent_body_html is not None:
        run = _get_run(db, message.run_id)
        recipient = db.get(Recipient, message.recipient_id) if message.recipient_id else None
        if recipient is None or run.template_snapshot is None:
            raise HTTPException(status.HTTP_409_CONFLICT, "The recipient no longer exists")
        try:
            rendered = rendering.render_frame(
                run.template_snapshot["html_frame"],
                recipient=rendering.recipient_context(recipient),
                content=run.content_snapshot or {},
                agent_subject=message.subject or "",
                agent_body_html=body.agent_body_html,
                unsubscribe_url=unsubscribe_url(recipient.id),
            )
        except rendering.TemplateProblem as exc:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
        message.agent_body_html = rendering.sanitize_html(body.agent_body_html)
        message.body_html = rendered.html
        message.body_text = rendered.text
    audit(db, actor, "message.edit", "message", message.id)
    return message


def _decide(db: DbSession, message_id: uuid.UUID, actor: User, new_status: str, action: str) -> Message:
    message = _get_message(db, message_id)
    if message.status != MSG_DRAFT:
        raise HTTPException(status.HTTP_409_CONFLICT, "Only drafts can be approved or rejected")
    message.status = new_status
    message.approved_by = actor.id if new_status == MSG_APPROVED else None
    audit(db, actor, action, "message", message.id, {"recipient": message.recipient_email})
    return message


@router.post("/messages/{message_id}/approve", response_model=MessageDetail)
def approve_message(message_id: uuid.UUID, actor: User = review, db: DbSession = Depends(get_db)):
    return _decide(db, message_id, actor, MSG_APPROVED, "message.approve")


@router.post("/messages/{message_id}/reject", response_model=MessageDetail)
def reject_message(message_id: uuid.UUID, actor: User = review, db: DbSession = Depends(get_db)):
    return _decide(db, message_id, actor, MSG_REJECTED, "message.reject")
