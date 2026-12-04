import datetime as dt
import uuid
from datetime import UTC, datetime, time

import pytest

from app.models.campaigns import Campaign, Run, Template, WeeklyContent
from app.models.recipients import Segment
from app.services import scheduling
from app.services.content import resolve_content

API = "/api/v1"
FRAME = "{{ agent.body }}<a href='{{ unsubscribe_url }}'>u</a>"


def utc(*a):
    return datetime(*a, tzinfo=UTC)


# ---- scheduling maths -------------------------------------------------------------------------


def test_latest_occurrence_basic():
    # Monday 09:00 in Sao Paulo (UTC-3), now is Wednesday 2026-12-02 12:00 UTC
    occ = scheduling.latest_occurrence(0, time(9, 0), "America/Sao_Paulo", utc(2026, 12, 2, 12))
    assert occ == utc(2026, 11, 30, 12)


def test_latest_occurrence_same_day_before_and_after_time():
    before = scheduling.latest_occurrence(0, time(9, 0), "UTC", utc(2026, 11, 30, 8, 59))
    after = scheduling.latest_occurrence(0, time(9, 0), "UTC", utc(2026, 11, 30, 9, 0))
    assert before == utc(2026, 11, 23, 9)
    assert after == utc(2026, 11, 30, 9)


def test_dst_gap_moves_after_the_gap():
    # US clocks jump 02:00 -> 03:00 on Sunday 2026-03-08; 02:30 does not exist.
    occ = scheduling.latest_occurrence(6, time(2, 30), "America/New_York", utc(2026, 3, 8, 12))
    local = occ.astimezone(scheduling.zone("America/New_York"))
    assert local.hour == 3 and local.minute == 30 and local.date() == dt.date(2026, 3, 8)


def test_dst_fall_back_uses_first_occurrence_once():
    # 01:30 happens twice on Sunday 2026-11-01 in New York; the first (EDT, UTC-4) is used.
    occ = scheduling.latest_occurrence(6, time(1, 30), "America/New_York", utc(2026, 11, 1, 12))
    assert occ == utc(2026, 11, 1, 5, 30)


def test_dst_changes_keep_wall_clock_time():
    winter = scheduling.latest_occurrence(0, time(9, 0), "America/New_York", utc(2026, 3, 3, 0))
    summer = scheduling.latest_occurrence(0, time(9, 0), "America/New_York", utc(2026, 3, 10, 0))
    assert winter == utc(2026, 3, 2, 14) and summer == utc(2026, 3, 9, 13)


@pytest.mark.parametrize(
    "instant,tz,expected",
    [
        (utc(2026, 12, 28, 12), "UTC", (2026, 53)),
        (utc(2027, 1, 3, 12), "UTC", (2026, 53)),  # Sunday still belongs to week 53 of 2026
        (utc(2027, 1, 4, 12), "UTC", (2027, 1)),
        (utc(2026, 12, 31, 12), "UTC", (2026, 53)),
        (utc(2025, 12, 29, 12), "UTC", (2026, 1)),  # ISO year ahead of the calendar year
        (utc(2027, 1, 4, 1, 0), "America/Sao_Paulo", (2026, 53)),  # still Sunday night in Brazil
    ],
)
def test_iso_week_boundaries(instant, tz, expected):
    assert scheduling.iso_week_of(instant, tz) == expected


def test_valid_iso_week():
    assert scheduling.valid_iso_week(2026, 53)
    assert not scheduling.valid_iso_week(2027, 53)
    assert not scheduling.valid_iso_week(2026, 0)


# ---- content resolution -------------------------------------------------------------------------


def seed(db):
    t, s = Template(name="t", html_frame=FRAME), Segment(name="s", filter={})
    db.add_all([t, s])
    db.flush()
    c = Campaign(name="c", template_id=t.id, segment_id=s.id, weekday=0, send_time=time(9), timezone="UTC")
    db.add(c)
    db.commit()
    return t, s, c


def test_resolve_content_cases(db):
    _, _, c = seed(db)
    db.add_all(
        [
            WeeklyContent(campaign_id=c.id, iso_year=2026, iso_week=50, values={"headline": "w50"}),
            WeeklyContent(campaign_id=c.id, iso_year=2026, iso_week=48, values={"headline": "w48"}),
            WeeklyContent(campaign_id=c.id, iso_year=2025, iso_week=52, values={"headline": "old"}),
        ]
    )
    db.commit()
    assert resolve_content(db, c.id, 2026, 50, False) == ({"headline": "w50"}, (2026, 50))
    assert resolve_content(db, c.id, 2026, 49, False) is None
    assert resolve_content(db, c.id, 2026, 49, True) == ({"headline": "w48"}, (2026, 48))
    assert resolve_content(db, c.id, 2026, 1, True) == ({"headline": "old"}, (2025, 52))
    assert resolve_content(db, c.id, 2025, 1, True) is None  # nothing earlier
    assert resolve_content(db, c.id, 2026, 47, True) == ({"headline": "old"}, (2025, 52))


# ---- API -----------------------------------------------------------------------------------------


def campaign_payload(t, s, **kw):
    return {
        "name": "Weekly",
        "template_id": str(t.id),
        "segment_id": str(s.id),
        "weekday": 0,
        "send_time": "09:00",
        "timezone": "America/Sao_Paulo",
        "services_profile": "FCL and LCL ocean freight",
        "cta_text": "Request a quote",
        "cta_url": "https://example.com/quote",
        **kw,
    }


def test_campaign_crud_and_validation(make, client, db):
    t, s, _ = seed(db)
    op = make.operator_headers()
    r = client.post(f"{API}/campaigns", headers=op, json=campaign_payload(t, s))
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["approval_mode"] == "review_first" and body["status"] == "active"
    assert body["agent_role_name"] == "Logistics expert" and body["cta_url"] == "https://example.com/quote"
    cid = body["id"]
    bad = [
        campaign_payload(t, s, timezone="Mars/Olympus"),
        campaign_payload(t, s, weekday=7),
        campaign_payload(t, s, cta_url="http://insecure.example"),
        campaign_payload(t, s, template_id=str(uuid.uuid4())),
        campaign_payload(t, s, segment_id=str(uuid.uuid4())),
    ]
    for payload in bad:
        assert client.post(f"{API}/campaigns", headers=op, json=payload).status_code == 422
    up = client.patch(
        f"{API}/campaigns/{cid}",
        headers=op,
        json={"weekday": 2, "agent_tone": "formal", "reuse_last_content": True},
    )
    assert up.json()["weekday"] == 2 and up.json()["reuse_last_content"] is True
    assert client.post(f"{API}/campaigns/{cid}/pause", headers=op).json()["status"] == "paused"
    assert client.post(f"{API}/campaigns/{cid}/resume", headers=op).json()["status"] == "active"
    assert client.delete(f"{API}/campaigns/{cid}", headers=op).status_code == 403
    assert client.delete(f"{API}/campaigns/{cid}", headers=make.admin_headers()).status_code == 204


def test_operator_cannot_set_approval_mode_admin_can(make, client, db):
    t, s, _ = seed(db)
    op = make.operator_headers()
    assert (
        client.post(
            f"{API}/campaigns", headers=op, json=campaign_payload(t, s, approval_mode="auto_send")
        ).status_code
        == 403
    )
    cid = client.post(f"{API}/campaigns", headers=op, json=campaign_payload(t, s)).json()["id"]
    assert (
        client.patch(f"{API}/campaigns/{cid}", headers=op, json={"approval_mode": "auto_send"}).status_code
        == 403
    )
    # sending the unchanged value is not a change
    assert (
        client.patch(
            f"{API}/campaigns/{cid}", headers=op, json={"approval_mode": "review_first", "name": "n"}
        ).status_code
        == 200
    )
    admin = make.admin_headers()
    r = client.patch(f"{API}/campaigns/{cid}", headers=admin, json={"approval_mode": "auto_send"})
    assert r.status_code == 200 and r.json()["approval_mode"] == "auto_send"
    created = client.post(
        f"{API}/campaigns", headers=admin, json=campaign_payload(t, s, approval_mode="auto_send")
    )
    assert created.json()["approval_mode"] == "auto_send"


def test_weekly_content_rules(make, client, db):
    t, s, c = seed(db)
    op = make.operator_headers()
    now = datetime.now(UTC).isocalendar()
    future_year, future_week = now.year + 1, 10
    ok = client.put(
        f"{API}/campaigns/{c.id}/content/{future_year}/{future_week}",
        headers=op,
        json={"values": {"headline": "Port strike", "offer": 7}},
    )
    assert ok.status_code == 200 and ok.json()["values"] == {"headline": "Port strike", "offer": "7"}
    again = client.put(
        f"{API}/campaigns/{c.id}/content/{future_year}/{future_week}",
        headers=op,
        json={"values": {"headline": "Changed"}},
    )
    assert again.json()["values"] == {"headline": "Changed"}
    assert (
        client.put(
            f"{API}/campaigns/{c.id}/content/{now.year - 1}/10", headers=op, json={"values": {"a": "b"}}
        ).status_code
        == 409
    )
    assert (
        client.put(
            f"{API}/campaigns/{c.id}/content/{future_year}/54", headers=op, json={"values": {}}
        ).status_code
        == 422
    )
    assert (
        client.put(
            f"{API}/campaigns/{c.id}/content/{future_year}/11", headers=op, json={"values": {"bad key": "x"}}
        ).status_code
        == 422
    )
    listing = client.get(f"{API}/campaigns/{c.id}/content", headers=op).json()
    assert listing[0]["iso_week"] == future_week and listing[0]["locked"] is False
    # once the run has started, content is frozen
    db.add(
        Run(
            campaign_id=c.id,
            iso_year=future_year,
            iso_week=future_week,
            scheduled_for=datetime.now(UTC),
            status="generating",
            content_snapshot={"headline": "x"},
        )
    )
    db.commit()
    assert (
        client.put(
            f"{API}/campaigns/{c.id}/content/{future_year}/{future_week}",
            headers=op,
            json={"values": {"headline": "late"}},
        ).status_code
        == 409
    )
    assert client.get(f"{API}/campaigns/{c.id}/content", headers=op).json()[0]["locked"] is True


def test_content_editable_while_run_is_only_scheduled(make, client, db):
    t, s, c = seed(db)
    op = make.operator_headers()
    year, week, _ = datetime.now(UTC).isocalendar()
    db.add(
        Run(
            campaign_id=c.id,
            iso_year=year,
            iso_week=week,
            scheduled_for=datetime.now(UTC),
            status="scheduled",
        )
    )
    db.commit()
    r = client.put(
        f"{API}/campaigns/{c.id}/content/{year}/{week}", headers=op, json={"values": {"headline": "ok"}}
    )
    assert r.status_code == 200


def test_content_editable_after_a_skipped_run(make, client, db):
    t, s, c = seed(db)
    op = make.operator_headers()
    year, week, _ = datetime.now(UTC).isocalendar()
    db.add(
        Run(campaign_id=c.id, iso_year=year, iso_week=week, scheduled_for=datetime.now(UTC), status="skipped")
    )
    db.commit()
    r = client.put(
        f"{API}/campaigns/{c.id}/content/{year}/{week}",
        headers=op,
        json={"values": {"headline": "late but ok"}},
    )
    assert r.status_code == 200
