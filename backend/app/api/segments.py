import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession

from app.api.deps import require_capability
from app.db import get_db
from app.models.campaigns import Campaign
from app.models.recipients import Segment
from app.models.users import User
from app.schemas.recipients import SegmentCount, SegmentIn, SegmentOut
from app.services import segments as segment_service
from app.services.audit import audit

router = APIRouter(prefix="/segments", tags=["segments"])
manage = Depends(require_capability("segments.manage"))


def _get(db: DbSession, segment_id: uuid.UUID) -> Segment:
    segment = db.get(Segment, segment_id)
    if segment is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Segment not found")
    return segment


@router.get("", response_model=list[SegmentOut])
def list_segments(_: User = manage, db: DbSession = Depends(get_db)):
    return db.scalars(select(Segment).order_by(Segment.name)).all()


@router.post("", response_model=SegmentOut, status_code=status.HTTP_201_CREATED)
def create_segment(body: SegmentIn, actor: User = manage, db: DbSession = Depends(get_db)):
    segment = Segment(name=body.name, filter=body.filter.model_dump())
    db.add(segment)
    db.flush()
    audit(db, actor, "segment.create", "segment", segment.id, {"name": segment.name})
    return segment


@router.patch("/{segment_id}", response_model=SegmentOut)
def update_segment(
    segment_id: uuid.UUID, body: SegmentIn, actor: User = manage, db: DbSession = Depends(get_db)
):
    segment = _get(db, segment_id)
    segment.name = body.name
    segment.filter = body.filter.model_dump()
    audit(db, actor, "segment.update", "segment", segment.id, {"name": segment.name})
    return segment


@router.delete("/{segment_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_segment(
    segment_id: uuid.UUID,
    actor: User = Depends(require_capability("segments.delete")),
    db: DbSession = Depends(get_db),
):
    segment = _get(db, segment_id)
    if db.scalar(select(Campaign.id).where(Campaign.segment_id == segment.id).limit(1)):
        raise HTTPException(status.HTTP_409_CONFLICT, "Segment is used by a campaign")
    audit(db, actor, "segment.delete", "segment", segment.id, {"name": segment.name})
    db.delete(segment)


@router.get("/{segment_id}/count", response_model=SegmentCount)
def count_segment(segment_id: uuid.UUID, _: User = manage, db: DbSession = Depends(get_db)):
    return SegmentCount(count=segment_service.segment_count(db, _get(db, segment_id).filter))
