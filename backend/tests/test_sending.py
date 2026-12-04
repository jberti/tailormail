import datetime as dt
from datetime import timedelta

import pytest
from sqlalchemy import select

from app.models.base import utcnow
from app.models.campaigns import Campaign, Message, Run, Template
from app.models.recipients import Recipient, Segment
from app.models.system import AppSettings
from app.services import sending
from app.services.ratelimit import TokenBucket
from app.services.sending import FatalSendError, SmtpSender, deliver_due_messages
from tests.smtp_server import FakeSmtp

API = "/api/v1"


def smtp_settings(port, **kw):
    return AppSettings(
        smtp_host="127.0.0.1",
        smtp_port=port,
        smtp_security="none",
        smtp_username=kw.pop("username", ""),
        from_name="Acme Logistics",
        from_address="news@acme.example",
        **kw,
    )


def seed(db, n=2):
    t, s = Template(name="t", html_frame="x"), Segment(name="s", filter={})
    db.add_all([t, s])
    db.flush()
    c = Campaign(name="c", template_id=t.id, segment_id=s.id, weekday=0, send_time=dt.time(9), timezone="UTC")
    db.add(c)
    db.flush()
    run = Run(campaign_id=c.id, iso_year=2026, iso_week=50, scheduled_for=utcnow(), status="sending")
    db.add(run)
    db.flush()
    recipients = []
    for i in range(n):
        r = Recipient(email=f"r{i}@example.com", name=f"R{i}", type="client", fields={})
        db.add(r)
        db.flush()
        recipients.append(r)
        db.add(
            Message(
                run_id=run.id,
                campaign_id=c.id,
                recipient_id=r.id,
                recipient_email=r.email,
                iso_year=2026,
                iso_week=50,
                status="approved",
                subject=f"Subject {i}",
                body_html=f"<p>Hello {i}</p>",
                body_text=f"Hello {i}",
            )
        )
    db.commit()
    return run, recipients


def states(db):
    db.expire_all()
    return {m.recipient_email: m for m in db.scalars(select(Message))}


def test_messages_are_delivered_with_headers_and_recorded(db):
    run, recipients = seed(db, 2)
    with FakeSmtp() as smtp:
        waiting = deliver_due_messages(run.id, SmtpSender(smtp_settings(smtp.port), ""), None)
    assert waiting is False
    assert len(smtp.messages) == 2
    mail_from, rcpts, msg = smtp.messages[0]
    assert mail_from == "news@acme.example" and rcpts == ["r0@example.com"]
    assert msg["Subject"] == "Subject 0" and msg["From"] == "Acme Logistics <news@acme.example>"
    assert msg["List-Unsubscribe"].startswith("<http://testserver/u/")
    assert msg["List-Unsubscribe-Post"] == "List-Unsubscribe=One-Click"
    for m in states(db).values():
        assert m.status == "sent" and m.sent_at is not None and m.attempts == 1 and m.error is None


def test_rate_limiter_is_applied_per_message(db):
    run, _ = seed(db, 3)
    waits = []
    clock = [0.0]
    bucket = TokenBucket(
        60, clock=lambda: clock[0], sleep=lambda s: (waits.append(s), clock.__setitem__(0, clock[0] + s))
    )
    with FakeSmtp() as smtp:
        deliver_due_messages(run.id, SmtpSender(smtp_settings(smtp.port), ""), bucket)
    assert waits == [1.0, 1.0]


def test_inactive_recipient_is_skipped_not_sent(db):
    run, recipients = seed(db, 2)
    recipients[0].status = "unsubscribed"
    db.commit()
    with FakeSmtp() as smtp:
        deliver_due_messages(run.id, SmtpSender(smtp_settings(smtp.port), ""), None)
    assert [m[1] for m in smtp.messages] == [["r1@example.com"]]
    assert states(db)["r0@example.com"].status == "skipped"


def test_permanent_rejection_bounces_message_and_recipient(db):
    run, _ = seed(db, 2)
    with FakeSmtp() as smtp:
        smtp.handler.rcpt_replies["r0@example.com"] = "550 5.1.1 No such user"
        deliver_due_messages(run.id, SmtpSender(smtp_settings(smtp.port), ""), None)
    m = states(db)
    assert m["r0@example.com"].status == "bounced" and "550" in m["r0@example.com"].error
    assert m["r1@example.com"].status == "sent"
    db.expire_all()
    bad = db.scalar(select(Recipient).where(Recipient.email == "r0@example.com"))
    assert bad.status == "bounced" and bad.bounced_at is not None


def test_permanent_data_rejection_also_bounces(db):
    run, _ = seed(db, 1)
    with FakeSmtp() as smtp:
        smtp.handler.data_reply["r0@example.com"] = "554 5.7.1 Message rejected"
        deliver_due_messages(run.id, SmtpSender(smtp_settings(smtp.port), ""), None)
    assert states(db)["r0@example.com"].status == "bounced"


def test_temporary_errors_retry_with_backoff_then_fail(db):
    run, _ = seed(db, 1)
    clock = {"now": utcnow()}
    with FakeSmtp() as smtp:
        smtp.handler.rcpt_replies["r0@example.com"] = "451 4.7.1 Try again later"
        sender = SmtpSender(smtp_settings(smtp.port), "")
        expected_delays = [timedelta(minutes=1), timedelta(minutes=5), timedelta(minutes=15)]
        for attempt, delay in enumerate(expected_delays, start=1):
            waiting = deliver_due_messages(run.id, sender, None, now_fn=lambda: clock["now"])
            m = states(db)["r0@example.com"]
            assert waiting is True and m.status == "approved" and m.attempts == attempt
            assert m.next_attempt_at == clock["now"] + delay
            # not due yet: nothing is attempted
            assert deliver_due_messages(run.id, sender, None, now_fn=lambda: clock["now"]) is True
            assert states(db)["r0@example.com"].attempts == attempt
            clock["now"] += delay + timedelta(seconds=1)
        waiting = deliver_due_messages(run.id, sender, None, now_fn=lambda: clock["now"])
    m = states(db)["r0@example.com"]
    assert (
        waiting is False
        and m.status == "failed"
        and m.attempts == 4
        and "Gave up after 4 attempts" in m.error
    )
    assert smtp.messages == []


def test_temporary_error_then_success(db):
    run, _ = seed(db, 1)
    clock = {"now": utcnow()}
    with FakeSmtp() as smtp:
        smtp.handler.rcpt_replies["r0@example.com"] = "451 try later"
        sender = SmtpSender(smtp_settings(smtp.port), "")
        deliver_due_messages(run.id, sender, None, now_fn=lambda: clock["now"])
        del smtp.handler.rcpt_replies["r0@example.com"]
        clock["now"] += timedelta(minutes=2)
        deliver_due_messages(run.id, sender, None, now_fn=lambda: clock["now"])
    m = states(db)["r0@example.com"]
    assert m.status == "sent" and m.attempts == 2 and len(smtp.messages) == 1


def test_connection_refused_is_temporary(db):
    run, _ = seed(db, 1)
    from tests.smtp_server import free_port

    waiting = deliver_due_messages(run.id, SmtpSender(smtp_settings(free_port()), ""), None)
    m = states(db)["r0@example.com"]
    assert waiting is True and m.status == "approved" and "Cannot connect" in m.error


def test_authentication_failure_is_fatal_and_leaves_messages_unsent(db):
    run, _ = seed(db, 2)
    with FakeSmtp(username="user", password="right") as smtp:
        sender = SmtpSender(smtp_settings(smtp.port, username="user"), "wrong-password")
        with pytest.raises(FatalSendError, match="authentication failed"):
            deliver_due_messages(run.id, sender, None)
        m = states(db)
        assert {x.status for x in m.values()} == {"approved"} and {x.attempts for x in m.values()} == {0}
        ok = SmtpSender(smtp_settings(smtp.port, username="user"), "right")
        deliver_due_messages(run.id, ok, None)
    assert {x.status for x in states(db).values()} == {"sent"}


def test_sender_refused_is_fatal(db):
    run, _ = seed(db, 1)
    with FakeSmtp() as smtp:
        smtp.handler.mail_reply = "553 5.7.1 Sender not allowed"
        with pytest.raises(FatalSendError, match="Sender address refused"):
            deliver_due_messages(run.id, SmtpSender(smtp_settings(smtp.port), ""), None)
    assert states(db)["r0@example.com"].status == "approved"


def test_unconfigured_smtp_is_fatal():
    with pytest.raises(FatalSendError, match="not configured"):
        SmtpSender(AppSettings(smtp_host="", from_address=""), "")


def test_password_comes_from_environment_not_database(db, monkeypatch):
    from app.config import get_settings

    monkeypatch.setenv("SMTP_PASSWORD", "env-secret")
    get_settings.cache_clear()
    try:
        sender = sending.default_sender_factory(smtp_settings(2525))
        assert sender.password == "env-secret"
    finally:
        monkeypatch.delenv("SMTP_PASSWORD")
        get_settings.cache_clear()
    assert not hasattr(AppSettings, "smtp_password")


def test_settings_api(make, client, db):
    admin = make.admin_headers()
    default = client.get(f"{API}/settings", headers=admin).json()
    assert (
        default["smtp_port"] == 587
        and default["send_rate_per_minute"] == 60
        and default["smtp_password_configured"] is False
    )
    body = {
        "smtp_host": "smtp.example.com",
        "smtp_port": 465,
        "smtp_username": "u",
        "smtp_security": "tls",
        "from_name": "Acme",
        "from_address": "news@acme.example",
        "send_rate_per_minute": 30,
        "agent_rate_per_minute": 10,
        "max_agent_calls_per_run": 500,
    }
    saved = client.put(f"{API}/settings", headers=admin, json=body)
    assert saved.status_code == 200 and saved.json()["smtp_host"] == "smtp.example.com"
    assert client.get(f"{API}/settings", headers=admin).json()["max_agent_calls_per_run"] == 500
    assert client.put(f"{API}/settings", headers=admin, json={**body, "smtp_port": 0}).status_code == 422
    assert (
        client.put(f"{API}/settings", headers=admin, json={**body, "from_address": "nope"}).status_code == 422
    )
    assert (
        client.put(f"{API}/settings", headers=admin, json={**body, "smtp_security": "weird"}).status_code
        == 422
    )
    op = make.operator_headers()
    assert client.get(f"{API}/settings", headers=op).status_code == 403
    assert client.put(f"{API}/settings", headers=op, json=body).status_code == 403
