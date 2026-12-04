import uuid

from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session as DbSession

from app.models.campaigns import WeeklyContent


def resolve_content(
    db: DbSession, campaign_id: uuid.UUID, iso_year: int, iso_week: int, reuse_last: bool
) -> tuple[dict, tuple[int, int]] | None:
    """Content for the week, or the latest earlier week when ``reuse_last`` is on (R4.2, R4.3).

    Returns ``(values, (iso_year, iso_week) actually used)`` or ``None`` when there is nothing to use.
    """
    exact = db.scalar(
        select(WeeklyContent).where(
            WeeklyContent.campaign_id == campaign_id,
            WeeklyContent.iso_year == iso_year,
            WeeklyContent.iso_week == iso_week,
        )
    )
    if exact is not None:
        return dict(exact.values), (iso_year, iso_week)
    if not reuse_last:
        return None
    earlier = db.scalar(
        select(WeeklyContent)
        .where(
            WeeklyContent.campaign_id == campaign_id,
            or_(
                WeeklyContent.iso_year < iso_year,
                and_(WeeklyContent.iso_year == iso_year, WeeklyContent.iso_week < iso_week),
            ),
        )
        .order_by(WeeklyContent.iso_year.desc(), WeeklyContent.iso_week.desc())
        .limit(1)
    )
    if earlier is None:
        return None
    return dict(earlier.values), (earlier.iso_year, earlier.iso_week)
