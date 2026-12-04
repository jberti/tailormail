"""Scheduler, run claiming and shared helpers (design 4.7). The step logic is in ``executor.py``."""

import os
import socket
import threading
import uuid
from datetime import datetime, timedelta

from sqlalchemy import and_, exists, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session as DbSession

from app.db import session_scope
from app.logging_setup import get_logger
from app.models.base import utcnow
from app.models.campaigns import (
    CAMPAIGN_ACTIVE,
    MSG_DRAFT,
    MSG_FAILED,
    MSG_GENERATING,
    MSG_PENDING,
    MSG_SENDING,
    RUN_AWAITING_APPROVAL,
    RUN_FAILED,
    RUN_GENERATING,
    RUN_MISSED,
    RUN_SCHEDULED,
    RUN_SENDING,
    Campaign,
    Message,
    Run,
)
from app.services import notifications as notify
from app.services import scheduling

log = get_logger("runs")

MISSED_AFTER = timedelta(hours=24)
STALE_LOCK = timedelta(minutes=5)
HEARTBEAT_SECONDS = 60
CRASH_NOTE = "Delivery state unknown after a worker crash; not retried automatically to avoid a duplicate."


HEALTH_FILE = os.environ.get("WORKER_HEALTH_FILE", "/tmp/worker-health")  # noqa: S108


def touch_health_file() -> None:
    """Liveness signal for the container health check: refreshed every cycle and during long steps."""
    try:
        with open(HEALTH_FILE, "a"):
            os.utime(HEALTH_FILE, None)
    except OSError:
        pass


def make_worker_id() -> str:
    return f"{socket.gethostname()}:{os.getpid()}"


def week_label(run: Run) -> str:
    return f"{run.iso_year}-W{run.iso_week:02d}"


def scheduler_tick(now: datetime | None = None) -> list[uuid.UUID]:
    """Create the run of each active campaign whose scheduled time has passed. Safe to repeat."""
    now = now or utcnow()
    created: list[uuid.UUID] = []
    with session_scope() as db:
        for campaign in db.scalars(select(Campaign).where(Campaign.status == CAMPAIGN_ACTIVE)).all():
            occurrence = scheduling.latest_occurrence(
                campaign.weekday, campaign.send_time, campaign.timezone, now
            )
            if occurrence < campaign.schedule_from:
                continue
            year, week = scheduling.iso_week_of(occurrence, campaign.timezone)
            status = RUN_SCHEDULED if now - occurrence <= MISSED_AFTER else RUN_MISSED
            stmt = (
                pg_insert(Run)
                .values(
                    id=uuid.uuid4(),
                    campaign_id=campaign.id,
                    iso_year=year,
                    iso_week=week,
                    scheduled_for=occurrence,
                    status=status,
                    trigger="schedule",
                    agent_calls=0,
                    created_at=now,
                    updated_at=now,
                )
                .on_conflict_do_nothing(constraint="uq_run_week")
                .returning(Run.id)
            )
            run_id = db.execute(stmt).scalar()
            if run_id is None:
                continue
            created.append(run_id)
            if status == RUN_MISSED:
                notify.notify_all(
                    db,
                    notify.RUN_MISSED,
                    run_id,
                    f"Campaign '{campaign.name}' {year}-W{week:02d} was not sent: the system was down at "
                    f"the scheduled time for more than 24 hours.",
                )
    return created


def actionable_run_ids() -> list[uuid.UUID]:
    """Runs a worker can move forward now. A run awaiting approval waits until every draft is decided."""
    with session_scope() as db:
        undecided = exists().where(Message.run_id == Run.id, Message.status == MSG_DRAFT)
        return list(
            db.scalars(
                select(Run.id)
                .where(
                    or_(
                        Run.status.in_([RUN_SCHEDULED, RUN_GENERATING, RUN_SENDING]),
                        and_(Run.status == RUN_AWAITING_APPROVAL, ~undecided),
                    )
                )
                .order_by(Run.scheduled_for)
            ).all()
        )


def _recover_after_crash(db: DbSession, run: Run) -> None:
    db.execute(
        update(Message)
        .where(Message.run_id == run.id, Message.status == MSG_GENERATING)
        .values(status=MSG_PENDING)
    )
    db.execute(
        update(Message)
        .where(Message.run_id == run.id, Message.status == MSG_SENDING)
        .values(status=MSG_FAILED, error=CRASH_NOTE)
    )


def claim_run(run_id: uuid.UUID, worker_id: str, now: datetime | None = None) -> bool:
    now = now or utcnow()
    with session_scope() as db:
        run = db.scalar(select(Run).where(Run.id == run_id).with_for_update(skip_locked=True))
        if run is None:
            return False
        held = run.locked_by is not None and run.locked_at is not None and now - run.locked_at < STALE_LOCK
        if held and run.locked_by != worker_id:
            return False
        if run.locked_by is not None and run.locked_by != worker_id:
            _recover_after_crash(db, run)  # the previous owner died without releasing the lock
        run.locked_by = worker_id
        run.locked_at = now
        return True


def release_run(run_id: uuid.UUID) -> None:
    with session_scope() as db:
        db.execute(update(Run).where(Run.id == run_id).values(locked_by=None, locked_at=None))


class Heartbeat:
    """Refreshes ``locked_at`` while a long step (generation, sending) is running."""

    def __init__(self, run_id: uuid.UUID, interval: float = HEARTBEAT_SECONDS) -> None:
        self.run_id = run_id
        self.interval = interval
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._loop, daemon=True)

    def _loop(self) -> None:
        while not self._stop.wait(self.interval):
            touch_health_file()
            try:
                with session_scope() as db:
                    db.execute(update(Run).where(Run.id == self.run_id).values(locked_at=utcnow()))
            except Exception:  # noqa: BLE001
                log.warning("heartbeat_failed", run_id=str(self.run_id))

    def __enter__(self) -> "Heartbeat":
        self._thread.start()
        return self

    def __exit__(self, *exc) -> None:
        self._stop.set()
        self._thread.join(timeout=5)


def message_counts(db: DbSession, run_id: uuid.UUID) -> dict[str, int]:
    rows = db.execute(
        select(Message.status, func.count()).where(Message.run_id == run_id).group_by(Message.status)
    ).all()
    return {status: count for status, count in rows}


def run_totals(counts: dict[str, int]) -> dict[str, int]:
    return {
        "sent": counts.get("sent", 0),
        "failed": counts.get("failed", 0),
        "bounced": counts.get("bounced", 0),
        "skipped": counts.get("skipped", 0),
        "rejected": counts.get("rejected", 0),
        "total": sum(counts.values()),
    }


def fail_run(run_id: uuid.UUID, error: str) -> None:
    with session_scope() as db:
        run = db.get(Run, run_id)
        if run is None:
            return
        campaign = db.get(Campaign, run.campaign_id)
        run.status, run.error = RUN_FAILED, error[:1000]
        notify.notify_all(
            db,
            notify.RUN_FAILED,
            run.id,
            f"Campaign '{campaign.name if campaign else '?'}' {week_label(run)} failed: {error}"[:900],
        )
