import uuid

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as DbSession

from app.api.deps import require_capability
from app.db import get_db
from app.models.recipients import Recipient
from app.models.users import User
from app.schemas.recipients import (
    ImportResult,
    RecipientCreate,
    RecipientOut,
    RecipientPage,
    RecipientUpdate,
)
from app.services import csv_import
from app.services.audit import audit

router = APIRouter(prefix="/recipients", tags=["recipients"])
manage = Depends(require_capability("recipients.manage"))


@router.get("", response_model=RecipientPage)
def list_recipients(
    q: str | None = None,
    type: str | None = None,
    status_: str | None = Query(None, alias="status"),
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    _: User = manage,
    db: DbSession = Depends(get_db),
):
    query = select(Recipient)
    if q:
        like = f"%{q.lower()}%"
        query = query.where(
            or_(func.lower(Recipient.email).like(like), func.lower(Recipient.name).like(like))
        )
    if type:
        query = query.where(Recipient.type == type)
    if status_:
        query = query.where(Recipient.status == status_)
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    items = db.scalars(query.order_by(Recipient.email).limit(limit).offset(offset)).all()
    return RecipientPage(items=[RecipientOut.model_validate(i) for i in items], total=total)


@router.post("", response_model=RecipientOut, status_code=status.HTTP_201_CREATED)
def create_recipient(body: RecipientCreate, actor: User = manage, db: DbSession = Depends(get_db)):
    recipient = Recipient(email=str(body.email).lower(), name=body.name, type=body.type, fields=body.fields)
    db.add(recipient)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "A recipient with this email already exists") from None
    return recipient


@router.post("/import", response_model=ImportResult)
def import_csv(file: UploadFile = File(...), actor: User = manage, db: DbSession = Depends(get_db)):
    data = file.file.read(csv_import.MAX_BYTES + 1)
    try:
        result = csv_import.import_recipients(db, data)
    except csv_import.ImportError_ as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from None
    audit(
        db,
        actor,
        "recipients.import",
        "recipient",
        None,
        {"created": result["created"], "updated": result["updated"], "rejected": len(result["rejected"])},
    )
    return result


def _get(db: DbSession, recipient_id: uuid.UUID) -> Recipient:
    recipient = db.get(Recipient, recipient_id)
    if recipient is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Recipient not found")
    return recipient


@router.get("/{recipient_id}", response_model=RecipientOut)
def get_recipient(recipient_id: uuid.UUID, _: User = manage, db: DbSession = Depends(get_db)):
    return _get(db, recipient_id)


@router.patch("/{recipient_id}", response_model=RecipientOut)
def update_recipient(
    recipient_id: uuid.UUID, body: RecipientUpdate, _: User = manage, db: DbSession = Depends(get_db)
):
    recipient = _get(db, recipient_id)
    if body.email is not None:
        recipient.email = str(body.email).lower()
    if body.name is not None:
        recipient.name = body.name
    if body.type is not None:
        recipient.type = body.type
    if body.fields is not None:
        recipient.fields = body.fields
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "A recipient with this email already exists") from None
    return recipient


@router.delete("/{recipient_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_recipient(recipient_id: uuid.UUID, _: User = manage, db: DbSession = Depends(get_db)):
    db.delete(_get(db, recipient_id))
