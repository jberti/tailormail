"""Run executor (design 4.8): prepare, generate, approve, send, finish."""

import uuid
from collections.abc import Callable
from datetime import datetime

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session as DbSession

from app.db import session_scope
from app.logging_setup import get_logger
from app.models.base import utcnow
from app.models.campaigns import (
    APPROVAL_AUTO,
    APPROVAL_REVIEW,
    CAMPAIGN_ACTIVE,
    MSG_APPROVED,
    MSG_DRAFT,
    MSG_FAILED,
    MSG_FINAL,
    MSG_GENERATING,
    MSG_PENDING,
    RUN_AWAITING_APPROVAL,
    RUN_COMPLETED,
    RUN_FAILED,
    RUN_GENERATING,
    RUN_SCHEDULED,
    RUN_SENDING,
    RUN_SKIPPED,
    Campaign,
    Message,
    Run,
    Template,
)
from app.models.recipients import Segment
from app.services import notifications as notify
from app.services import rendering, sending
from app.services.agent.base import ProviderError
from app.services.agent.credentials import load_provider
from app.services.agent.generator import CallBudget, FatalProviderError, generate_pending_messages
from app.services.agent.prompt import AgentConfig
from app.services.app_settings import get_app_settings
from app.services.content import resolve_content
from app.services.ratelimit import TokenBucket
from app.services.runs import (
    Heartbeat,
    actionable_run_ids,
    claim_run,
    fail_run,
    message_counts,
    release_run,
    run_totals,
    scheduler_tick,
    week_label,
)
from app.services.segments import segment_recipients

log = get_logger("executor")


def _prepare(run_id: uuid.UUID) -> bool:
    """Resolve content, check credentials and template, snapshot everything, create the messages."""
    with session_scope() as db:
        run = db.get(Run, run_id)
        assert run is not None
        campaign = db.get(Campaign, run.campaign_id)
        if campaign is None:
            run.status, run.error = RUN_FAILED, "Campaign no longer exists"
            return True
        if campaign.status != CAMPAIGN_ACTIVE and run.trigger == "schedule":
            run.status, run.error = RUN_SKIPPED, "Campaign is paused"
            return True
        resolved = resolve_content(db, campaign.id, run.iso_year, run.iso_week, campaign.reuse_last_content)
        if resolved is None:
            run.status, run.error = RUN_SKIPPED, f"No weekly content for {week_label(run)}"
            notify.notify_all(
                db,
                notify.RUN_SKIPPED_NO_CONTENT,
                run.id,
                f"Campaign '{campaign.name}' was skipped: there is no weekly content for {week_label(run)}.",
            )
            return True
        if db.get(Template, campaign.template_id) is None or db.get(Segment, campaign.segment_id) is None:
            run.status, run.error = RUN_FAILED, "The campaign's template or segment no longer exists"
            return True
    # Credentials are checked before any message exists (R9.5).
    try:
        with session_scope() as db:
            provider = load_provider(db)
        provider.verify()
    except ProviderError as exc:
        fail_run(run_id, f"Agent credentials: {exc.message}")
        return True

    with session_scope() as db:
        run = db.get(Run, run_id)
        assert run is not None
        campaign = db.get(Campaign, run.campaign_id)
        assert campaign is not None
        template = db.get(Template, campaign.template_id)
        segment = db.get(Segment, campaign.segment_id)
        resolved = resolve_content(db, campaign.id, run.iso_year, run.iso_week, campaign.reuse_last_content)
        assert template is not None and segment is not None and resolved is not None
        content = resolved[0]
        recipients = segment_recipients(db, segment.filter)
        try:
            problems = rendering.validate_for_recipients(template.html_frame, recipients, content)
        except rendering.TemplateProblem as exc:
            _fail_in_session(db, run, campaign, f"Template: {exc}")
            return True
        content_problems = [p["variable"] for p in problems if p["source"] == "weekly content"]
        if content_problems:
            _fail_in_session(
                db,
                run,
                campaign,
                "The template needs weekly content values that are missing: " + ", ".join(content_problems),
            )
            return True
        # Recipients that cannot be rendered fail now, without spending agent calls on them (R7.2).
        gaps_by_recipient: dict[uuid.UUID, list[str]] = {}
        if any(p["source"] == "recipient" for p in problems):
            for recipient in recipients:
                gaps = rendering.missing_variables(
                    template.html_frame, recipient=rendering.recipient_context(recipient), content=content
                )
                if gaps:
                    gaps_by_recipient[recipient.id] = gaps
        settings = get_app_settings(db)
        run.content_snapshot = content
        run.agent_snapshot = {
            **AgentConfig.from_campaign(campaign).to_dict(),
            "approval_mode": campaign.approval_mode,
            "max_calls": settings.max_agent_calls_per_run,
        }
        run.template_snapshot = {
            "html_frame": template.html_frame,
            "subject_prefix": template.subject_prefix,
            "version": template.version,
        }
        run.status = RUN_GENERATING
        run.error = None
        now = utcnow()
        for recipient in recipients:
            recipient_gaps = gaps_by_recipient.get(recipient.id)
            db.execute(
                pg_insert(Message)
                .values(
                    id=uuid.uuid4(),
                    run_id=run.id,
                    campaign_id=campaign.id,
                    recipient_id=recipient.id,
                    recipient_email=recipient.email,
                    iso_year=run.iso_year,
                    iso_week=run.iso_week,
                    status=MSG_FAILED if recipient_gaps else MSG_PENDING,
                    error=("Missing value for " + ", ".join(recipient_gaps)) if recipient_gaps else None,
                    attempts=0,
                    created_at=now,
                    updated_at=now,
                )
                .on_conflict_do_nothing(constraint="uq_message_week")
            )
    return True


def _fail_in_session(db: DbSession, run: Run, campaign: Campaign, error: str) -> None:
    run.status, run.error = RUN_FAILED, error[:1000]
    notify.notify_all(
        db, notify.RUN_FAILED, run.id, f"Campaign '{campaign.name}' {week_label(run)} failed: {error}"[:900]
    )


def _generate(run_id: uuid.UUID, sleep: Callable[[float], None] | None) -> bool:
    with session_scope() as db:
        run = db.get(Run, run_id)
        assert run is not None and run.agent_snapshot and run.template_snapshot is not None
        snapshot = dict(run.agent_snapshot)
        content = dict(run.content_snapshot or {})
        template = dict(run.template_snapshot)
        used = run.agent_calls
        agent_rate = get_app_settings(db).agent_rate_per_minute
        try:
            provider = load_provider(db)
            credentials_error = None
        except ProviderError as exc:
            provider, credentials_error = None, exc.message
    if provider is None:
        fail_run(run_id, f"Agent credentials: {credentials_error}")
        return True
    approval_mode = snapshot.pop("approval_mode")
    max_calls = snapshot.pop("max_calls")
    budget = CallBudget(max_calls, used=used)
    try:
        generate_pending_messages(
            run_id,
            provider,
            AgentConfig.from_dict(snapshot),
            content,
            template,
            budget,
            TokenBucket(agent_rate),
            sleep=sleep,
        )
    except FatalProviderError as exc:
        with session_scope() as db:
            db.execute(update(Run).where(Run.id == run_id).values(agent_calls=budget.used))
        fail_run(run_id, f"Agent: {exc}")
        return True
    with session_scope() as db:
        run = db.get(Run, run_id)
        assert run is not None
        campaign = db.get(Campaign, run.campaign_id)
        run.agent_calls = budget.used
        drafts = message_counts(db, run_id).get(MSG_DRAFT, 0)
        capped = db.scalar(
            select(func.count())
            .select_from(Message)
            .where(Message.run_id == run_id, Message.error.like("%cap reached%"))
        )
        if capped:
            run.error = f"Agent call cap reached: {capped} message(s) were not generated."
        if approval_mode == APPROVAL_REVIEW and drafts:
            run.status = RUN_AWAITING_APPROVAL
            notify.notify_all(
                db,
                notify.DRAFTS_READY,
                run.id,
                f"Campaign '{campaign.name if campaign else '?'}' {week_label(run)}: {drafts} draft(s) are "
                f"waiting for approval.",
            )
        else:
            if approval_mode == APPROVAL_AUTO and drafts:
                db.execute(
                    update(Message)
                    .where(Message.run_id == run_id, Message.status == MSG_DRAFT)
                    .values(status=MSG_APPROVED)
                )
            run.status = RUN_SENDING
    return True


def _approval(run_id: uuid.UUID) -> bool:
    with session_scope() as db:
        if message_counts(db, run_id).get(MSG_DRAFT, 0):
            return False
        db.execute(update(Run).where(Run.id == run_id).values(status=RUN_SENDING, updated_at=utcnow()))
    return True


def _send(run_id: uuid.UUID, now_fn: Callable[[], datetime]) -> bool:
    with session_scope() as db:
        rate = get_app_settings(db).send_rate_per_minute
        try:
            sender = sending.make_sender(db)
            sender_error = None
        except sending.FatalSendError as exc:
            sender, sender_error = None, str(exc)
    if sender is None:
        fail_run(run_id, f"Email delivery: {sender_error}")
        return True
    try:
        waiting = sending.deliver_due_messages(run_id, sender, TokenBucket(rate), now_fn=now_fn)
    except sending.FatalSendError as exc:
        fail_run(run_id, f"Email delivery: {exc}")
        return True
    finally:
        sender.close()
    if waiting:
        return False  # some messages wait for a retry; a later cycle picks the run up again
    with session_scope() as db:
        run = db.get(Run, run_id)
        assert run is not None
        campaign = db.get(Campaign, run.campaign_id)
        counts = message_counts(db, run_id)
        open_states = {s: c for s, c in counts.items() if s not in MSG_FINAL}
        if open_states:
            # Work remains in an earlier stage, for example messages re-queued by a manual retry.
            if open_states.get(MSG_PENDING) or open_states.get(MSG_GENERATING):
                run.status = RUN_GENERATING
                return True
            if open_states.get(MSG_DRAFT):
                run.status = RUN_AWAITING_APPROVAL
                return True
            return False
        run.totals = run_totals(counts)
        run.status = RUN_COMPLETED
        totals = run.totals
        notify.notify_all(
            db,
            notify.RUN_COMPLETED,
            run.id,
            f"Campaign '{campaign.name if campaign else '?'}' {week_label(run)}: {totals['sent']} sent, "
            f"{totals['failed']} failed, {totals['bounced']} bounced, {totals['skipped']} skipped.",
        )
    return False


def advance_run(
    run_id: uuid.UUID,
    worker_id: str,
    *,
    now_fn: Callable[[], datetime] = utcnow,
    sleep: Callable[[float], None] | None = None,
) -> None:
    """Move one run as far as it can go right now. Every step is safe to repeat."""
    if not claim_run(run_id, worker_id, now_fn()):
        return
    try:
        with Heartbeat(run_id):
            for _ in range(12):
                with session_scope() as db:
                    run = db.get(Run, run_id)
                    status = run.status if run else None
                if status == RUN_SCHEDULED:
                    progressed = _prepare(run_id)
                elif status == RUN_GENERATING:
                    progressed = _generate(run_id, sleep)
                elif status == RUN_AWAITING_APPROVAL:
                    progressed = _approval(run_id)
                elif status == RUN_SENDING:
                    progressed = _send(run_id, now_fn)
                else:
                    break
                if not progressed:
                    break
    except Exception as exc:  # noqa: BLE001
        log.error("run_crashed", run_id=str(run_id), error=type(exc).__name__)
        fail_run(run_id, f"Internal error ({type(exc).__name__}). See the worker log.")
    finally:
        release_run(run_id)


def process_once(
    worker_id: str, *, now_fn: Callable[[], datetime] = utcnow, sleep: Callable[[float], None] | None = None
) -> None:
    """One worker cycle: create due runs, then advance every actionable run."""
    scheduler_tick(now_fn())
    for run_id in actionable_run_ids():
        advance_run(run_id, worker_id, now_fn=now_fn, sleep=sleep)
