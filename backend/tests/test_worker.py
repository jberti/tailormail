"""Scheduler and run executor tests (R6, R7, R9) with a fake LLM provider and a local SMTP server."""

import datetime as dt
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from app.models.base import utcnow
from app.models.campaigns import Campaign, Message, Run, Template, WeeklyContent
from app.models.recipients import Recipient, Segment
from app.models.system import AgentCredential, AppSettings, Notification
from app.services import crypto, executor
from app.services.agent import registry
from app.services.agent.base import ProviderError
from app.services.runs import scheduler_tick
from app.services.unsubscribe import make_token
from tests.fakes import FakeProvider
from tests.smtp_server import FakeSmtp

API = "/api/v1"
NOW = datetime(2026, 12, 7, 9, 30, tzinfo=UTC)  # Monday 2026-W50, 30 minutes after the 09:00 schedule
FRAME = (
    "<h1>{{ content.headline }}</h1>{{ agent.body }}<p><a href='{{ unsubscribe_url }}'>unsubscribe</a></p>"
)
NO_SLEEP = lambda s: None  # noqa: E731


@pytest.fixture
def provider():
    p = FakeProvider()
    registry.register_provider("fake", lambda token, model: p)
    yield p
    registry.unregister_provider("fake")


class World:
    def __init__(self, db, smtp_port, n=3, approval="review_first", frame=FRAME):
        self.db = db
        self.template = Template(name="t", html_frame=frame, subject_prefix="")
        self.segment = Segment(name="all", filter={})
        db.add_all([self.template, self.segment])
        db.flush()
        self.campaign = Campaign(
            name="Weekly",
            template_id=self.template.id,
            segment_id=self.segment.id,
            weekday=0,
            send_time=dt.time(9, 0),
            timezone="UTC",
            approval_mode=approval,
            services_profile="FCL freight",
            cta_text="Request a quote",
            schedule_from=datetime(2026, 1, 1, tzinfo=UTC),
        )
        db.add(self.campaign)
        db.flush()
        db.add(
            WeeklyContent(
                campaign_id=self.campaign.id, iso_year=2026, iso_week=50, values={"headline": "Port news"}
            )
        )
        db.add(
            AgentCredential(
                provider="fake", token_encrypted=crypto.encrypt("tok-12345678"), token_last4="5678"
            )
        )
        db.add(
            AppSettings(
                smtp_host="127.0.0.1",
                smtp_port=smtp_port,
                smtp_security="none",
                from_name="Acme",
                from_address="news@acme.example",
                send_rate_per_minute=60000,
                agent_rate_per_minute=60000,
            )
        )
        self.recipients = []
        for i in range(n):
            r = Recipient(
                email=f"r{i}@example.com",
                name=f"R{i}",
                type="client",
                fields={"trade_lane": "Santos-Rotterdam"},
            )
            db.add(r)
            self.recipients.append(r)
        db.commit()

    def run_cycle(self, now=NOW):
        executor.process_once("test-worker", now_fn=lambda: now, sleep=NO_SLEEP)
        self.db.expire_all()

    @property
    def run(self) -> Run:
        return self.db.scalar(select(Run))

    def messages(self):
        self.db.expire_all()
        return {m.recipient_email: m for m in self.db.scalars(select(Message))}

    def statuses(self):
        return {e: m.status for e, m in self.messages().items()}

    def notifications(self, kind=None):
        q = select(Notification)
        if kind:
            q = q.where(Notification.kind == kind)
        return self.db.scalars(q).all()


@pytest.fixture
def smtp():
    with FakeSmtp() as server:
        yield server


def world(db, smtp, make=None, **kw):
    if make is not None:
        make.user("admin@example.com", "admin")
    return World(db, smtp.port, **kw)


# ---- scheduler (9.1) ---------------------------------------------------------------------------------


def test_repeated_ticks_create_exactly_one_run(db, smtp):
    w = world(db, smtp)
    assert len(scheduler_tick(NOW)) == 1
    assert scheduler_tick(NOW) == [] and scheduler_tick(NOW + timedelta(hours=3)) == []
    runs = db.scalars(select(Run)).all()
    assert len(runs) == 1 and (runs[0].iso_year, runs[0].iso_week, runs[0].status) == (2026, 50, "scheduled")
    assert runs[0].scheduled_for == datetime(2026, 12, 7, 9, 0, tzinfo=UTC)
    assert w.campaign.id == runs[0].campaign_id


def test_paused_campaign_creates_no_run_and_resume_does_not_backfill(db, smtp, make, client):
    w = world(db, smtp, make)
    h = make.headers("admin@example.com")
    client.post(f"{API}/campaigns/{w.campaign.id}/pause", headers=h)
    assert scheduler_tick(NOW) == [] and db.scalars(select(Run)).all() == []
    client.post(f"{API}/campaigns/{w.campaign.id}/resume", headers=h)
    db.expire_all()
    resumed_at = db.get(Campaign, w.campaign.id).schedule_from
    assert resumed_at > datetime(2026, 12, 1, tzinfo=UTC)  # moved forward to the moment of the resume
    # an occurrence that fell inside the pause (before schedule_from) is not created afterwards
    assert scheduler_tick(resumed_at - timedelta(days=3)) == []


def test_occurrences_before_the_campaign_existed_are_ignored(db, smtp):
    w = world(db, smtp)
    w.campaign.schedule_from = NOW  # created after the 09:00 occurrence
    db.commit()
    assert scheduler_tick(NOW) == []


def test_restart_within_24h_still_runs_but_after_24h_is_missed(db, smtp, make):
    w = world(db, smtp, make)
    assert len(scheduler_tick(NOW + timedelta(hours=2))) == 1
    assert w.run.status == "scheduled"
    db.execute(Run.__table__.delete())
    db.commit()
    scheduler_tick(datetime(2026, 12, 8, 15, 0, tzinfo=UTC))  # 30h after the occurrence
    run = w.run
    assert run.status == "missed" and (run.iso_year, run.iso_week) == (2026, 50)
    assert [n.kind for n in w.notifications()] == ["run_missed"]
    w.run_cycle(datetime(2026, 12, 8, 15, 0, tzinfo=UTC))
    assert w.run.status == "missed"  # a missed run is never executed on its own


# ---- full runs (9.3 to 9.6, 9.8) ---------------------------------------------------------------------


def test_review_first_flow(db, smtp, make, client, provider):
    w = world(db, smtp, make)
    h = make.headers("admin@example.com")
    w.run_cycle()
    assert w.run.status == "awaiting_approval" and set(w.statuses().values()) == {"draft"}
    assert smtp.messages == [] and len(w.notifications("drafts_ready")) == 1
    snap = w.run
    assert (
        snap.content_snapshot == {"headline": "Port news"}
        and snap.agent_snapshot["approval_mode"] == "review_first"
    )
    assert "FCL freight" in provider.calls[0]["system"]
    msgs = w.messages()
    # review: edit one draft, approve one, reject one, leave one undecided
    r0, r1, r2 = (msgs[f"r{i}@example.com"] for i in range(3))
    edit = client.patch(
        f"{API}/messages/{r0.id}",
        headers=h,
        json={"subject": "Edited subject", "agent_body_html": "<p>Edited <b>body</b></p>"},
    )
    assert edit.status_code == 200 and edit.json()["subject"] == "Edited subject"
    assert (
        "Edited body" in edit.json()["body_text"]
        and "<b>" not in edit.json()["body_html"]
        and "<h1>Port news</h1>" in edit.json()["body_html"]
    )
    assert client.post(f"{API}/messages/{r0.id}/approve", headers=h).json()["status"] == "approved"
    assert client.post(f"{API}/messages/{r1.id}/reject", headers=h).json()["status"] == "rejected"
    assert (
        client.patch(f"{API}/messages/{r0.id}", headers=h, json={"subject": "late"}).status_code == 409
    )  # not a draft any more
    w.run_cycle()
    assert w.run.status == "awaiting_approval" and smtp.messages == []  # one draft is still undecided
    assert client.post(f"{API}/runs/{w.run.id}/approve-all", headers=h).json() == {"changed": 1}
    w.run_cycle()
    run = w.run
    assert run.status == "completed" and run.totals == {
        "sent": 2,
        "failed": 0,
        "bounced": 0,
        "skipped": 0,
        "rejected": 1,
        "total": 3,
    }
    assert sorted(m[1][0] for m in smtp.messages) == ["r0@example.com", "r2@example.com"]
    first = next(m for m in smtp.messages if m[1] == ["r0@example.com"])[2]
    assert first["Subject"] == "Edited subject"
    assert len(w.notifications("run_completed")) == 1
    detail = client.get(f"{API}/runs/{run.id}", headers=h).json()
    assert (
        detail["status"] == "completed"
        and detail["totals"]["sent"] == 2
        and detail["campaign_name"] == "Weekly"
    )
    failed_list = client.get(f"{API}/runs/{run.id}/messages?status=rejected", headers=h).json()
    assert [m["recipient_email"] for m in failed_list] == ["r1@example.com"]


def test_auto_send_flow_in_one_cycle(db, smtp, make, provider):
    w = world(db, smtp, make, approval="auto_send")
    w.run_cycle()
    assert w.run.status == "completed" and set(w.statuses().values()) == {"sent"}
    assert len(smtp.messages) == 3 and len(provider.calls) == 3
    assert w.run.agent_calls == 3
    body = smtp.messages[0][2].get_payload()[1].get_payload(decode=True).decode()
    assert "Port news" in body and "/u/" in body


def test_unsubscribe_between_generation_and_sending(db, smtp, make, client, provider):
    w = world(db, smtp, make)
    h = make.headers("admin@example.com")
    w.run_cycle()
    gone, also_gone = w.recipients[0], w.recipients[1]
    assert client.post(f"/u/{make_token(gone.id)}").status_code == 200  # draft becomes skipped at once
    client.post(f"{API}/runs/{w.run.id}/approve-all", headers=h)
    assert (
        client.post(f"/u/{make_token(also_gone.id)}").status_code == 200
    )  # approved message becomes skipped
    w.run_cycle()
    assert w.run.status == "completed"
    assert [m[1][0] for m in smtp.messages] == ["r2@example.com"]
    assert w.statuses()["r0@example.com"] == "skipped" and w.statuses()["r1@example.com"] == "skipped"
    assert w.run.totals["skipped"] == 2 and w.run.totals["sent"] == 1


def test_unsubscribe_after_approval_is_rechecked_at_send_time(db, smtp, make, provider):
    w = world(db, smtp, make, approval="auto_send")
    w.run_cycle()  # everything already sent here; build a fresh approved-but-unsent message instead
    db.execute(Message.__table__.update().values(status="approved", sent_at=None))
    db.execute(Run.__table__.update().values(status="sending"))
    db.execute(
        Recipient.__table__.update().where(Recipient.email == "r1@example.com").values(status="unsubscribed")
    )
    db.commit()
    smtp.messages.clear()
    w.run_cycle()
    assert sorted(m[1][0] for m in smtp.messages) == ["r0@example.com", "r2@example.com"]
    assert w.statuses()["r1@example.com"] == "skipped"


def test_one_recipient_with_a_missing_value_fails_alone(db, smtp, make, provider):
    frame = FRAME + "<p>{{ recipient.trade_lane }}</p>"
    w = world(db, smtp, make, approval="auto_send", frame=frame)
    w.recipients[1].fields = {}
    db.commit()
    w.run_cycle()
    statuses = w.statuses()
    assert statuses == {"r0@example.com": "sent", "r1@example.com": "failed", "r2@example.com": "sent"}
    assert "recipient.trade_lane" in w.messages()["r1@example.com"].error
    assert len(provider.calls) == 2  # no agent call was spent on the recipient that cannot be rendered
    assert w.run.status == "completed" and w.run.totals["failed"] == 1


def test_agent_failure_for_one_recipient_does_not_stop_the_run(db, smtp, make, provider):
    w = world(db, smtp, make, approval="auto_send")
    provider.default = lambda payload: ProviderError("boom") if payload["recipient"]["name"] == "R1" else None
    w.run_cycle()
    assert w.statuses() == {"r0@example.com": "sent", "r1@example.com": "failed", "r2@example.com": "sent"}
    assert "3 attempts" in w.messages()["r1@example.com"].error


def test_agent_call_cap(db, smtp, make, provider):
    w = world(db, smtp, make, approval="auto_send")
    db.execute(AppSettings.__table__.update().values(max_agent_calls_per_run=2))
    db.commit()
    w.run_cycle()
    assert sorted(w.statuses().values()) == ["failed", "sent", "sent"]
    assert "cap reached" in w.run.error and w.run.agent_calls == 2 and len(provider.calls) == 2


def test_invalid_credentials_fail_the_run_before_any_message_exists(db, smtp, make, client, provider):
    w = world(db, smtp, make, approval="auto_send")
    h = make.headers("admin@example.com")
    provider.verify_error = ProviderError(
        "Anthropic rejected the access token (invalid or revoked).", retryable=False
    )
    w.run_cycle()
    run = w.run
    assert run.status == "failed" and "rejected the access token" in run.error
    assert db.scalars(select(Message)).all() == [] and smtp.messages == []
    assert len(w.notifications("run_failed")) == 1
    # fix the credentials and restart the run from the API
    provider.verify_error = None
    assert client.post(f"{API}/runs/{run.id}/retry-failed", headers=h).status_code == 200
    w.run_cycle()
    assert w.run.status == "completed" and len(smtp.messages) == 3


def test_missing_credentials_fail_the_run(db, smtp, make, provider):
    w = world(db, smtp, make)
    db.execute(AgentCredential.__table__.delete())
    db.commit()
    w.run_cycle()
    assert (
        w.run.status == "failed"
        and "No agent credentials" in w.run.error
        and db.scalars(select(Message)).all() == []
    )


def test_revoked_token_in_the_middle_stops_generation(db, smtp, make, provider):
    w = world(db, smtp, make, approval="auto_send")
    provider.script = [None, ProviderError("revoked", retryable=False)]
    provider.default = ProviderError("revoked", retryable=False)
    w.run_cycle()
    assert w.run.status == "failed" and "revoked" in w.run.error and smtp.messages == []
    assert "pending" in set(w.statuses().values())  # not lost: a retry can continue


def test_no_content_skips_the_run_and_notifies(db, smtp, make, client, provider):
    w = world(db, smtp, make, approval="auto_send")
    h = make.headers("admin@example.com")
    db.execute(WeeklyContent.__table__.delete())
    db.commit()
    w.run_cycle()
    assert w.run.status == "skipped" and "No weekly content for 2026-W50" in w.run.error
    assert len(w.notifications("run_skipped_no_content")) == 1 and provider.calls == []
    # the skipped run froze nothing, so the content can still be added and the run restarted
    put = client.put(
        f"{API}/campaigns/{w.campaign.id}/content/2026/50",
        headers=h,
        json={"values": {"headline": "Late news"}},
    )
    assert put.status_code == 200
    assert client.post(f"{API}/runs/{w.run.id}/retry-failed", headers=h).status_code == 200
    w.run_cycle()
    assert w.run.status == "completed" and len(smtp.messages) == 3


def test_reuse_last_content(db, smtp, make, provider):
    w = world(db, smtp, make, approval="auto_send")
    db.execute(WeeklyContent.__table__.update().values(iso_week=48))
    w.campaign.reuse_last_content = True
    db.commit()
    w.run_cycle()
    assert w.run.status == "completed" and w.run.content_snapshot == {"headline": "Port news"}


def test_template_needing_missing_content_fails_the_run(db, smtp, make, provider):
    w = world(db, smtp, make, frame=FRAME + "{{ content.offer }}")
    w.run_cycle()
    assert (
        w.run.status == "failed"
        and "content.offer" in w.run.error
        and db.scalars(select(Message)).all() == []
    )


def test_scheduled_run_of_a_campaign_paused_in_the_meantime_is_skipped(db, smtp, make, provider):
    w = world(db, smtp, make)
    scheduler_tick(NOW)
    w.campaign.status = "paused"
    db.commit()
    w.run_cycle()
    assert w.run.status == "skipped" and w.run.error == "Campaign is paused" and provider.calls == []


def test_unconfigured_smtp_fails_the_run_and_keeps_messages_approved(db, smtp, make, provider):
    w = world(db, smtp, make, approval="auto_send")
    db.execute(AppSettings.__table__.update().values(smtp_host=""))
    db.commit()
    w.run_cycle()
    assert w.run.status == "failed" and "SMTP is not configured" in w.run.error
    assert set(w.statuses().values()) == {"approved"}


# ---- sending retries and recovery (8.3, 9.2, 9.8) ------------------------------------------------------


def test_temporary_smtp_failure_is_retried_by_later_cycles_without_duplicates(db, smtp, make, provider):
    w = world(db, smtp, make, approval="auto_send")
    smtp.handler.rcpt_replies["r1@example.com"] = "451 try later"
    w.run_cycle()
    assert w.run.status == "sending" and w.statuses()["r1@example.com"] == "approved"
    assert sorted(m[1][0] for m in smtp.messages) == ["r0@example.com", "r2@example.com"]
    del smtp.handler.rcpt_replies["r1@example.com"]
    w.run_cycle(NOW + timedelta(seconds=30))  # not due yet (1 minute backoff)
    assert w.run.status == "sending" and len(smtp.messages) == 2
    w.run_cycle(NOW + timedelta(minutes=2))
    assert w.run.status == "completed" and len(smtp.messages) == 3
    assert sorted(m[1][0] for m in smtp.messages) == ["r0@example.com", "r1@example.com", "r2@example.com"]


def test_retry_failed_resends_only_the_failed_message(db, smtp, make, client, provider):
    w = world(db, smtp, make, approval="auto_send")
    h = make.headers("admin@example.com")
    smtp.handler.rcpt_replies["r1@example.com"] = "451 try later"
    now = NOW
    w.run_cycle(now)
    for step in (2, 8, 25):  # walk through the three retry delays
        now += timedelta(minutes=step)
        w.run_cycle(now)
    assert w.run.status == "completed" and w.statuses()["r1@example.com"] == "failed"
    assert len(smtp.messages) == 2
    del smtp.handler.rcpt_replies["r1@example.com"]
    res = client.post(f"{API}/runs/{w.run.id}/retry-failed", headers=h)
    assert res.json() == {"changed": 1}
    w.run_cycle(now + timedelta(minutes=1))
    assert w.run.status == "completed" and w.statuses() == {f"r{i}@example.com": "sent" for i in range(3)}
    sent_to = sorted(m[1][0] for m in smtp.messages)
    assert sent_to == ["r0@example.com", "r1@example.com", "r2@example.com"]  # nobody got two emails


def test_worker_crash_during_sending_never_sends_twice(db, smtp, make, provider):
    w = world(db, smtp, make, approval="auto_send")
    w.run_cycle()  # everything is delivered once
    assert len(smtp.messages) == 3
    # Simulate a worker that died after SMTP accepted r1 but before it could record "sent",
    # and left two messages not yet processed.
    db.execute(
        Message.__table__.update()
        .where(Message.recipient_email == "r1@example.com")
        .values(status="sending", sent_at=None)
    )
    db.execute(
        Message.__table__.update()
        .where(Message.recipient_email == "r2@example.com")
        .values(status="approved", sent_at=None)
    )
    db.execute(
        Run.__table__.update().values(
            status="sending", locked_by="dead-worker:1", locked_at=NOW - timedelta(minutes=10)
        )
    )
    db.commit()
    smtp.messages.clear()
    w.run_cycle(NOW)
    assert [m[1][0] for m in smtp.messages] == ["r2@example.com"]  # r1 is NOT re-sent
    unknown = w.messages()["r1@example.com"]
    assert unknown.status == "failed" and "not retried automatically" in unknown.error
    assert w.run.status == "completed" and w.run.locked_by is None


def test_fresh_lock_of_another_worker_is_respected(db, smtp, make, provider):
    w = world(db, smtp, make, approval="auto_send")
    scheduler_tick(NOW)
    db.execute(Run.__table__.update().values(locked_by="other:1", locked_at=NOW))
    db.commit()
    w.run_cycle(NOW + timedelta(minutes=1))
    assert w.run.status == "scheduled" and provider.calls == []
    w.run_cycle(NOW + timedelta(minutes=6))  # lock is stale after 5 minutes
    assert w.run.status == "completed"


def test_worker_crash_during_generation_resumes_pending(db, smtp, make, provider):
    w = world(db, smtp, make, approval="auto_send")
    w.run_cycle(NOW)
    db.execute(
        Message.__table__.update()
        .where(Message.recipient_email == "r0@example.com")
        .values(status="generating", subject=None, body_html=None, body_text=None, sent_at=None)
    )
    db.execute(
        Run.__table__.update().values(
            status="generating", locked_by="dead-worker:2", locked_at=NOW - timedelta(hours=1)
        )
    )
    db.commit()
    smtp.messages.clear()
    w.run_cycle(NOW)
    assert w.run.status == "completed" and [m[1][0] for m in smtp.messages].count("r0@example.com") == 1


def test_unexpected_exception_marks_the_run_failed_instead_of_looping(db, smtp, make, provider, monkeypatch):
    w = world(db, smtp, make, approval="auto_send")

    def boom(*a, **k):
        raise RuntimeError("bug")

    monkeypatch.setattr(executor, "generate_pending_messages", boom)
    w.run_cycle()
    assert (
        w.run.status == "failed"
        and "Internal error (RuntimeError)" in w.run.error
        and w.run.locked_by is None
    )
    assert len(w.notifications("run_failed")) == 1


def test_retry_is_refused_while_a_worker_holds_the_run(db, smtp, make, client, provider):
    w = world(db, smtp, make)
    h = make.headers("admin@example.com")
    scheduler_tick(NOW)
    db.execute(Run.__table__.update().values(locked_by="busy:1", locked_at=utcnow()))
    db.commit()
    assert client.post(f"{API}/runs/{w.run.id}/retry-failed", headers=h).status_code == 409
    assert client.get(f"{API}/runs/{uuid.uuid4()}", headers=h).status_code == 404
