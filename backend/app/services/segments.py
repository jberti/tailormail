from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session as DbSession

from app.models.recipients import STATUS_ACTIVE, Recipient


def segment_query(filter_: dict) -> Select:
    """Active recipients matching the segment (unsubscribed and bounced are always excluded)."""
    query = select(Recipient).where(Recipient.status == STATUS_ACTIVE)
    if filter_.get("type"):
        query = query.where(Recipient.type == filter_["type"])
    wanted = {k: str(v) for k, v in (filter_.get("fields") or {}).items()}
    if wanted:
        query = query.where(Recipient.fields.contains(wanted))
    return query.order_by(Recipient.email)


def segment_recipients(db: DbSession, filter_: dict) -> list[Recipient]:
    return list(db.scalars(segment_query(filter_)).all())


def segment_count(db: DbSession, filter_: dict) -> int:
    sub = segment_query(filter_).subquery()
    return db.scalar(select(func.count()).select_from(sub)) or 0
