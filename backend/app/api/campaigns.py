import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, EmailStr
from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession

from app.api.deps import require_capability
from app.config import get_settings
from app.db import get_db
from app.models.campaigns import (
    APPROVAL_REVIEW,
    CAMPAIGN_ACTIVE,
    CAMPAIGN_PAUSED,
    Campaign,
    Run,
    Template,
    WeeklyContent,
)
from app.models.recipients import Segment
from app.models.users import ROLE_ADMIN, User
from app.schemas.campaigns import (
    CampaignCreate,
    CampaignOut,
    CampaignUpdate,
    ContentIn,
    ContentOut,
)
from app.services import preview as preview_service
from app.services import scheduling, sending
from app.services.audit import audit

router = APIRouter(prefix="/campaigns", tags=["campaigns"])
manage = Depends(require_capability("campaigns.manage"))
content_manage = Depends(require_capability("content.manage"))


def get_campaign(db: DbSession, campaign_id: uuid.UUID) -> Campaign:
    campaign = db.get(Campaign, campaign_id)
    if campaign is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Campaign not found")
    return campaign


def _check_refs(db: DbSession, template_id: uuid.UUID | None, segment_id: uuid.UUID | None) -> None:
    if template_id is not None and db.get(Template, template_id) is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Template not found")
    if segment_id is not None and db.get(Segment, segment_id) is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Segment not found")


def _forbid_approval_change(actor: User) -> None:
    if actor.role != ROLE_ADMIN:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only an admin can set the approval mode")


@router.get("", response_model=list[CampaignOut])
def list_campaigns(_: User = manage, db: DbSession = Depends(get_db)):
    return db.scalars(select(Campaign).order_by(Campaign.name)).all()


@router.post("", response_model=CampaignOut, status_code=status.HTTP_201_CREATED)
def create_campaign(body: CampaignCreate, actor: User = manage, db: DbSession = Depends(get_db)):
    _check_refs(db, body.template_id, body.segment_id)
    data = body.model_dump(exclude={"approval_mode"})
    if body.approval_mode is not None:
        _forbid_approval_change(actor)
    campaign = Campaign(**data, approval_mode=body.approval_mode or APPROVAL_REVIEW, status=CAMPAIGN_ACTIVE)
    db.add(campaign)
    db.flush()
    audit(db, actor, "campaign.create", "campaign", campaign.id, {"name": campaign.name})
    return campaign


@router.get("/{campaign_id}", response_model=CampaignOut)
def read_campaign(campaign_id: uuid.UUID, _: User = manage, db: DbSession = Depends(get_db)):
    return get_campaign(db, campaign_id)


@router.patch("/{campaign_id}", response_model=CampaignOut)
def update_campaign(
    campaign_id: uuid.UUID, body: CampaignUpdate, actor: User = manage, db: DbSession = Depends(get_db)
):
    campaign = get_campaign(db, campaign_id)
    changes = body.model_dump(exclude_unset=True)
    _check_refs(db, changes.get("template_id"), changes.get("segment_id"))
    if "approval_mode" in changes and changes["approval_mode"] != campaign.approval_mode:
        _forbid_approval_change(actor)
    for key, value in changes.items():
        if key in ("name", "template_id", "segment_id", "weekday", "send_time", "timezone") and value is None:
            continue
        setattr(campaign, key, value)
    audit(db, actor, "campaign.update", "campaign", campaign.id, {"fields": sorted(changes)})
    return campaign


@router.delete("/{campaign_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_campaign(
    campaign_id: uuid.UUID,
    actor: User = Depends(require_capability("campaigns.delete")),
    db: DbSession = Depends(get_db),
):
    campaign = get_campaign(db, campaign_id)
    audit(db, actor, "campaign.delete", "campaign", campaign.id, {"name": campaign.name})
    db.delete(campaign)


@router.post("/{campaign_id}/pause", response_model=CampaignOut)
def pause_campaign(campaign_id: uuid.UUID, actor: User = manage, db: DbSession = Depends(get_db)):
    campaign = get_campaign(db, campaign_id)
    campaign.status = CAMPAIGN_PAUSED
    audit(db, actor, "campaign.pause", "campaign", campaign.id)
    return campaign


@router.post("/{campaign_id}/resume", response_model=CampaignOut)
def resume_campaign(campaign_id: uuid.UUID, actor: User = manage, db: DbSession = Depends(get_db)):
    campaign = get_campaign(db, campaign_id)
    campaign.status = CAMPAIGN_ACTIVE
    campaign.schedule_from = datetime.now(UTC)  # occurrences during the pause are not back-filled
    audit(db, actor, "campaign.resume", "campaign", campaign.id)
    return campaign


def _run_started(db: DbSession, campaign_id: uuid.UUID, iso_year: int, iso_week: int) -> bool:
    """A run has started once it froze the week's content (a skipped or early-failed run has not)."""
    run = db.scalar(
        select(Run).where(Run.campaign_id == campaign_id, Run.iso_year == iso_year, Run.iso_week == iso_week)
    )
    return run is not None and run.content_snapshot is not None


@router.get("/{campaign_id}/content", response_model=list[ContentOut])
def list_content(campaign_id: uuid.UUID, _: User = content_manage, db: DbSession = Depends(get_db)):
    get_campaign(db, campaign_id)
    rows = db.scalars(
        select(WeeklyContent)
        .where(WeeklyContent.campaign_id == campaign_id)
        .order_by(WeeklyContent.iso_year.desc(), WeeklyContent.iso_week.desc())
    ).all()
    return [
        ContentOut(
            iso_year=r.iso_year,
            iso_week=r.iso_week,
            values=r.values,
            locked=_run_started(db, campaign_id, r.iso_year, r.iso_week),
        )
        for r in rows
    ]


@router.put("/{campaign_id}/content/{iso_year}/{iso_week}", response_model=ContentOut)
def put_content(
    campaign_id: uuid.UUID,
    iso_year: int,
    iso_week: int,
    body: ContentIn,
    actor: User = content_manage,
    db: DbSession = Depends(get_db),
):
    campaign = get_campaign(db, campaign_id)
    if not scheduling.valid_iso_week(iso_year, iso_week):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Invalid ISO year or week")
    if (iso_year, iso_week) < scheduling.current_iso_week(campaign.timezone, datetime.now(UTC)):
        raise HTTPException(status.HTTP_409_CONFLICT, "Content of past weeks cannot be edited")
    if _run_started(db, campaign_id, iso_year, iso_week):
        raise HTTPException(status.HTTP_409_CONFLICT, "The run for this week has started; content is frozen")
    row = db.scalar(
        select(WeeklyContent).where(
            WeeklyContent.campaign_id == campaign_id,
            WeeklyContent.iso_year == iso_year,
            WeeklyContent.iso_week == iso_week,
        )
    )
    if row is None:
        row = WeeklyContent(campaign_id=campaign_id, iso_year=iso_year, iso_week=iso_week, values=body.values)
        db.add(row)
    else:
        row.values = body.values
    db.flush()
    audit(db, actor, "content.put", "campaign", campaign_id, {"iso_year": iso_year, "iso_week": iso_week})
    return ContentOut(iso_year=iso_year, iso_week=iso_week, values=row.values, locked=False)


class PreviewIn(BaseModel):
    recipient_id: uuid.UUID
    iso_year: int | None = None
    iso_week: int | None = None
    content: dict | None = None  # try unsaved content


class PreviewOut(BaseModel):
    subject: str
    html: str
    text: str


class SendTestIn(PreviewIn):
    to_address: EmailStr


class SendTestOut(BaseModel):
    sent_to: str
    subject: str


def _preview(db: DbSession, campaign: Campaign, body: PreviewIn, unsubscribe_url: str):
    try:
        return preview_service.generate_preview(
            db,
            campaign,
            body.recipient_id,
            iso_year=body.iso_year,
            iso_week=body.iso_week,
            content=body.content,
            unsubscribe_url=unsubscribe_url,
        )
    except preview_service.PreviewError as exc:
        raise HTTPException(exc.status_code, exc.message) from None


@router.post("/{campaign_id}/preview", response_model=PreviewOut)
def preview_campaign(
    campaign_id: uuid.UUID,
    body: PreviewIn,
    _: User = Depends(require_capability("campaigns.preview")),
    db: DbSession = Depends(get_db),
):
    """Generate the email with the agent for one recipient. Nothing is stored or sent."""
    campaign = get_campaign(db, campaign_id)
    base = get_settings().public_base_url.rstrip("/")
    result = _preview(db, campaign, body, f"{base}/u/preview")
    return PreviewOut(subject=result.subject, html=result.html, text=result.text)


@router.post("/{campaign_id}/send-test", response_model=SendTestOut)
def send_test(
    campaign_id: uuid.UUID,
    body: SendTestIn,
    actor: User = Depends(require_capability("campaigns.preview")),
    db: DbSession = Depends(get_db),
):
    """Send the generated email only to ``to_address``. It is not stored and unsubscribes nobody."""
    campaign = get_campaign(db, campaign_id)
    base = get_settings().public_base_url.rstrip("/")
    unsubscribe_url = f"{base}/u/test-message"
    result = _preview(db, campaign, body, unsubscribe_url)
    settings = sending.get_app_settings(db)
    subject = f"[TEST] {result.subject}"
    mime = sending.build_mime(
        subject=subject,
        html=result.html,
        text=result.text,
        from_name=settings.from_name,
        from_address=settings.from_address,
        to_address=str(body.to_address),
        unsubscribe_url=unsubscribe_url,
    )
    try:
        sender = sending.make_sender(db)
        try:
            sender.send(mime)
        finally:
            sender.close()
    except sending.SendError as exc:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, str(exc)) from None
    audit(db, actor, "campaign.send_test", "campaign", campaign.id, {"to": str(body.to_address)})
    return SendTestOut(sent_to=str(body.to_address), subject=subject)
