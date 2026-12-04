"""In-app notifications plus Expo push (design 4.10)."""

import uuid

import httpx
from sqlalchemy import delete, select
from sqlalchemy.orm import Session as DbSession

from app.config import get_settings
from app.logging_setup import get_logger
from app.models.system import DeviceToken, Notification
from app.models.users import User

log = get_logger("notifications")

DRAFTS_READY = "drafts_ready"
RUN_FAILED = "run_failed"
RUN_SKIPPED_NO_CONTENT = "run_skipped_no_content"
RUN_COMPLETED = "run_completed"
RUN_MISSED = "run_missed"

TITLES = {
    DRAFTS_READY: "Drafts waiting for approval",
    RUN_FAILED: "Run failed",
    RUN_SKIPPED_NO_CONTENT: "Run skipped: no weekly content",
    RUN_COMPLETED: "Run completed",
    RUN_MISSED: "Run missed",
}

PUSH_BATCH = 100


def notify_all(db: DbSession, kind: str, run_id: uuid.UUID | None, message: str) -> int:
    """Create a notification for every active user and push it to their registered devices."""
    users = list(db.scalars(select(User.id).where(User.is_active.is_(True))).all())
    for user_id in users:
        db.add(Notification(user_id=user_id, kind=kind, run_id=run_id, message=message[:1000]))
    db.flush()
    if not users:
        return 0
    tokens = list(db.scalars(select(DeviceToken.expo_push_token).where(DeviceToken.user_id.in_(users))).all())
    if tokens:
        data = {"kind": kind, "run_id": str(run_id) if run_id else None}
        invalid = send_push(tokens, TITLES.get(kind, "TailorMail"), message, data)
        if invalid:
            db.execute(delete(DeviceToken).where(DeviceToken.expo_push_token.in_(invalid)))
    return len(users)


def send_push(tokens: list[str], title: str, body: str, data: dict) -> list[str]:
    """Post to the Expo push API. Returns tokens Expo reports as no longer registered. Never raises."""
    invalid: list[str] = []
    url = get_settings().expo_push_url
    for start in range(0, len(tokens), PUSH_BATCH):
        chunk = tokens[start : start + PUSH_BATCH]
        payload = [
            {"to": t, "title": title, "body": body[:200], "data": data, "sound": "default"} for t in chunk
        ]
        try:
            response = httpx.post(url, json=payload, timeout=10.0, headers={"Accept": "application/json"})
            response.raise_for_status()
            tickets = response.json().get("data", [])
        except (httpx.HTTPError, ValueError) as exc:
            log.warning("push_failed", error=type(exc).__name__)
            continue
        for token, ticket in zip(chunk, tickets, strict=False):
            error = (ticket.get("details") or {}).get("error")
            if ticket.get("status") == "error" and error == "DeviceNotRegistered":
                invalid.append(token)
    return invalid
