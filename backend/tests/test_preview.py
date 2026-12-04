import datetime as dt
from datetime import UTC, datetime

import pytest
from sqlalchemy import func, select

from app.models.campaigns import Campaign, Message, Template, WeeklyContent
from app.models.recipients import Recipient, Segment
from app.models.system import AgentCredential, AppSettings
from app.services import crypto
from app.services.agent import registry
from app.services.agent.base import ProviderError
from tests.fakes import FakeProvider
from tests.smtp_server import FakeSmtp

API = "/api/v1"
FRAME = (
    "<h1>{{ content.headline }}</h1>{{ agent.body }}<p><a href='{{ unsubscribe_url }}'>unsubscribe</a></p>"
)


@pytest.fixture(autouse=True)
def _no_rate_limit_waits(monkeypatch):
    from app.services import preview
    from app.services.ratelimit import TokenBucket

    monkeypatch.setattr(
        preview, "shared_bucket", lambda name, per_minute: TokenBucket(60_000, sleep=lambda s: None)
    )


@pytest.fixture
def provider():
    p = FakeProvider()
    registry.register_provider("fake", lambda token, model: p)
    yield p
    registry.unregister_provider("fake")


def setup_campaign(db, with_credentials=True, with_content=True):
    t = Template(name="t", html_frame=FRAME, subject_prefix="[Acme] ")
    s = Segment(name="s", filter={})
    db.add_all([t, s])
    db.flush()
    c = Campaign(
        name="c",
        template_id=t.id,
        segment_id=s.id,
        weekday=0,
        send_time=dt.time(9),
        timezone="UTC",
        services_profile="FCL/LCL ocean freight",
        cta_text="Request a quote",
    )
    r = Recipient(
        email="ana@example.com", name="Ana", type="client", fields={"trade_lane": "Santos-Rotterdam"}
    )
    db.add_all([c, r])
    db.flush()
    year, week, _ = datetime.now(UTC).isocalendar()
    if with_content:
        db.add(
            WeeklyContent(
                campaign_id=c.id, iso_year=year, iso_week=week, values={"headline": "Port congestion"}
            )
        )
    if with_credentials:
        db.add(
            AgentCredential(
                provider="fake", token_encrypted=crypto.encrypt("tok-12345678"), token_last4="5678"
            )
        )
    db.commit()
    return c, r


def test_preview_returns_generated_email_and_stores_nothing(make, client, db, provider):
    c, r = setup_campaign(db)
    op = make.operator_headers()
    res = client.post(f"{API}/campaigns/{c.id}/preview", headers=op, json={"recipient_id": str(r.id)})
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["subject"] == "[Acme] Opportunity for Ana"
    assert "<h1>Port congestion</h1>" in body["html"] and "Hello Ana" in body["html"]
    assert "/u/preview" in body["html"]  # a preview link never unsubscribes anyone
    call = provider.calls[0]
    assert call["payload"]["weekly_content"] == {"headline": "Port congestion"}
    assert call["payload"]["recipient"]["fields"] == {"trade_lane": "Santos-Rotterdam"}
    assert "FCL/LCL ocean freight" in call["system"]
    assert db.scalar(select(func.count()).select_from(Message)) == 0


def test_preview_with_unsaved_content_and_explicit_week(make, client, db, provider):
    c, r = setup_campaign(db, with_content=False)
    op = make.operator_headers()
    no_content = client.post(f"{API}/campaigns/{c.id}/preview", headers=op, json={"recipient_id": str(r.id)})
    assert no_content.status_code == 422 and "no weekly content" in no_content.json()["error"]["message"]
    ok = client.post(
        f"{API}/campaigns/{c.id}/preview",
        headers=op,
        json={"recipient_id": str(r.id), "content": {"headline": "Draft idea"}},
    )
    assert ok.status_code == 200 and "Draft idea" in ok.json()["html"]


def test_preview_errors(make, client, db, provider, monkeypatch):
    c, r = setup_campaign(db, with_credentials=False)
    op = make.operator_headers()
    url = f"{API}/campaigns/{c.id}/preview"
    r1 = client.post(url, headers=op, json={"recipient_id": str(r.id)})
    assert r1.status_code == 409 and "No agent credentials" in r1.json()["error"]["message"]
    db.add(
        AgentCredential(provider="fake", token_encrypted=crypto.encrypt("tok-12345678"), token_last4="5678")
    )
    db.commit()
    import uuid

    assert client.post(url, headers=op, json={"recipient_id": str(uuid.uuid4())}).status_code == 404
    provider.script = [ProviderError("token revoked", retryable=False)]
    r2 = client.post(url, headers=op, json={"recipient_id": str(r.id)})
    assert r2.status_code == 409 and "token revoked" in r2.json()["error"]["message"]
    provider.default = ProviderError("flaky")
    import app.services.agent.generator as gen

    gen.time.sleep = lambda s: None  # no real waiting in the retry loop
    r3 = client.post(url, headers=op, json={"recipient_id": str(r.id)})
    assert r3.status_code == 502 and "3 attempts" in r3.json()["error"]["message"]


def test_send_test_goes_only_to_the_given_address(make, client, db, provider):
    c, r = setup_campaign(db)
    db.add(
        AppSettings(
            smtp_host="127.0.0.1",
            smtp_port=1,
            smtp_security="none",
            from_name="Acme",
            from_address="news@acme.example",
        )
    )
    db.commit()
    op = make.operator_headers()
    with FakeSmtp() as smtp:
        row = db.scalar(select(AppSettings))
        row.smtp_port = smtp.port
        db.commit()
        res = client.post(
            f"{API}/campaigns/{c.id}/send-test",
            headers=op,
            json={"recipient_id": str(r.id), "to_address": "me@example.com"},
        )
        assert res.status_code == 200, res.text
        assert res.json() == {"sent_to": "me@example.com", "subject": "[TEST] [Acme] Opportunity for Ana"}
    assert len(smtp.messages) == 1
    _, rcpts, msg = smtp.messages[0]
    assert rcpts == ["me@example.com"] and msg["To"] == "me@example.com"
    assert msg["Subject"].startswith("[TEST]")
    assert "ana@example.com" not in msg.as_string()  # the real recipient is never contacted
    assert "/u/test-message" in msg["List-Unsubscribe"]
    db.expire_all()
    assert db.scalar(select(func.count()).select_from(Message)) == 0
    assert db.get(Recipient, r.id).status == "active"


def test_send_test_reports_smtp_problems(make, client, db, provider):
    c, r = setup_campaign(db)
    op = make.operator_headers()
    res = client.post(
        f"{API}/campaigns/{c.id}/send-test",
        headers=op,
        json={"recipient_id": str(r.id), "to_address": "me@example.com"},
    )
    assert res.status_code == 502 and "SMTP is not configured" in res.json()["error"]["message"]
    assert (
        client.post(
            f"{API}/campaigns/{c.id}/send-test",
            headers=op,
            json={"recipient_id": str(r.id), "to_address": "bad"},
        ).status_code
        == 422
    )
