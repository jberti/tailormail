import uuid

from itsdangerous import BadSignature, URLSafeSerializer
from sqlalchemy import update
from sqlalchemy.orm import Session as DbSession

from app.config import get_settings
from app.models.base import utcnow
from app.models.campaigns import MSG_APPROVED, MSG_DRAFT, MSG_GENERATING, MSG_PENDING, MSG_SKIPPED, Message
from app.models.recipients import STATUS_UNSUBSCRIBED, Recipient

_SALT = "tailormail-unsubscribe"


def _serializer() -> URLSafeSerializer:
    return URLSafeSerializer(get_settings().unsubscribe_secret, salt=_SALT)


def make_token(recipient_id: uuid.UUID) -> str:
    return _serializer().dumps(str(recipient_id))


def read_token(token: str) -> uuid.UUID | None:
    try:
        return uuid.UUID(_serializer().loads(token))
    except (BadSignature, ValueError):
        return None


def unsubscribe_url(recipient_id: uuid.UUID) -> str:
    return f"{get_settings().public_base_url.rstrip('/')}/u/{make_token(recipient_id)}"


def unsubscribe(db: DbSession, recipient: Recipient) -> None:
    if recipient.status != STATUS_UNSUBSCRIBED:
        recipient.status = STATUS_UNSUBSCRIBED
        recipient.unsubscribed_at = utcnow()
    db.execute(
        update(Message)
        .where(
            Message.recipient_id == recipient.id,
            Message.status.in_([MSG_PENDING, MSG_GENERATING, MSG_DRAFT, MSG_APPROVED]),
        )
        .values(status=MSG_SKIPPED, error="Recipient unsubscribed")
    )
