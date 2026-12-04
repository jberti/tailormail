import uuid

from sqlalchemy.orm import Session as DbSession

from app.models.system import AuditLog
from app.models.users import User

_SECRET_KEYS = {"password", "token", "api_key", "secret", "token_encrypted", "new_password"}


def _clean(details: dict) -> dict:
    return {k: ("[REDACTED]" if k.lower() in _SECRET_KEYS else v) for k, v in details.items()}


def audit(
    db: DbSession,
    user: User | None,
    action: str,
    entity_type: str,
    entity_id: uuid.UUID | str | None = None,
    details: dict | None = None,
) -> None:
    """Record a change in the same transaction as the change itself."""
    db.add(
        AuditLog(
            user_id=user.id if user else None,
            action=action,
            entity_type=entity_type,
            entity_id=str(entity_id) if entity_id is not None else None,
            details=_clean(details or {}),
        )
    )
