from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession

from app.models.system import AppSettings


def get_app_settings(db: DbSession) -> AppSettings:
    """The singleton settings row, created with defaults on first use."""
    row = db.scalar(select(AppSettings).limit(1))
    if row is None:
        row = AppSettings()
        db.add(row)
        db.flush()
    return row
