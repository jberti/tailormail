import uuid

from sqlalchemy import select

from app.models.campaigns import Message, Run
from app.models.recipients import Recipient
from app.services.unsubscribe import make_token

API = "/api/v1"


def make_recipient(db, email, type="client", status="active", **fields):
    r = Recipient(email=email, name=email.split("@")[0], type=type, status=status, fields=fields)
    db.add(r)
    db.commit()
    return r


def test_create_edit_delete_recipient(make, client, db):
    h = make.operator_headers()
    r = client.post(
        f"{API}/recipients",
        headers=h,
        json={
            "email": "Ana@Example.com",
            "name": "Ana",
            "type": "client",
            "fields": {"products": "coffee", "monthly_volume": 12},
        },
    )
    assert r.status_code == 201
    body = r.json()
    assert body["email"] == "ana@example.com" and body["fields"] == {
        "products": "coffee",
        "monthly_volume": "12",
    }
    assert client.post(f"{API}/recipients", headers=h, json={"email": "ana@example.com"}).status_code == 409
    assert client.post(f"{API}/recipients", headers=h, json={"email": "not-an-email"}).status_code == 422
    rid = body["id"]
    p = client.patch(
        f"{API}/recipients/{rid}", headers=h, json={"name": "Ana B", "fields": {"direction": "export"}}
    )
    assert p.json()["name"] == "Ana B" and p.json()["fields"] == {"direction": "export"}
    assert client.get(f"{API}/recipients?q=ana", headers=h).json()["total"] == 1
    assert client.delete(f"{API}/recipients/{rid}", headers=h).status_code == 204
    assert client.get(f"{API}/recipients/{rid}", headers=h).status_code == 404


def test_status_is_not_writable_through_the_api(make, client, db):
    h = make.operator_headers()
    r = make_recipient(db, "gone@example.com", status="unsubscribed")
    client.patch(f"{API}/recipients/{r.id}", headers=h, json={"status": "active", "name": "X"})
    db.expire_all()
    assert db.get(Recipient, r.id).status == "unsubscribed"


def test_delete_keeps_message_history(make, client, db):
    import datetime as dt

    from app.models.campaigns import Campaign, Template
    from app.models.recipients import Segment

    h = make.operator_headers()
    r = make_recipient(db, "hist@example.com")
    t, s = Template(name="t", html_frame="x"), Segment(name="s", filter={})
    db.add_all([t, s])
    db.flush()
    c = Campaign(name="c", template_id=t.id, segment_id=s.id, weekday=0, send_time=dt.time(9), timezone="UTC")
    db.add(c)
    db.flush()
    run = Run(campaign_id=c.id, iso_year=2026, iso_week=50, scheduled_for=dt.datetime.now(dt.UTC))
    db.add(run)
    db.flush()
    db.add(
        Message(
            run_id=run.id,
            campaign_id=c.id,
            recipient_id=r.id,
            recipient_email=r.email,
            iso_year=2026,
            iso_week=50,
            status="sent",
        )
    )
    db.commit()
    assert client.delete(f"{API}/recipients/{r.id}", headers=h).status_code == 204
    db.expire_all()
    msg = db.scalars(select(Message)).one()
    assert msg.recipient_id is None and msg.recipient_email == "hist@example.com"


CSV = """email,name,type,products,trade_lane
ana@example.com,Ana,client,coffee,Santos-Rotterdam
bad-email,Bad,client,x,y
ana@example.com,Ana Again,client,x,y
bob@example.com,Bob,vip,x,y
carl@example.com,Carl,,steel,Shanghai-Santos
existing@example.com,New Name,prospect,,
"""


def test_csv_import_report_and_partial_success(make, client, db):
    h = make.operator_headers()
    make_recipient(db, "existing@example.com", type="client", sector="old")
    r = client.post(
        f"{API}/recipients/import", headers=h, files={"file": ("r.csv", CSV.encode(), "text/csv")}
    )
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["created"] == 2 and out["updated"] == 1
    reasons = {x["row"]: x["reason"] for x in out["rejected"]}
    assert reasons[3] == "Invalid email address"
    assert reasons[4] == "Duplicate email in file"
    assert "Invalid type" in reasons[5]
    db.expire_all()
    ana = db.scalar(select(Recipient).where(Recipient.email == "ana@example.com"))
    assert ana.fields == {"products": "coffee", "trade_lane": "Santos-Rotterdam"}
    carl = db.scalar(select(Recipient).where(Recipient.email == "carl@example.com"))
    assert carl.type == "prospect"
    ex = db.scalar(select(Recipient).where(Recipient.email == "existing@example.com"))
    assert ex.name == "New Name" and ex.type == "prospect" and ex.fields == {"sector": "old"}


def test_csv_import_never_reactivates(make, client, db):
    h = make.operator_headers()
    make_recipient(db, "stop@example.com", status="unsubscribed")
    make_recipient(db, "bounce@example.com", status="bounced")
    csv_data = "email,name\nstop@example.com,Stop\nbounce@example.com,Bounce\n"
    assert (
        client.post(
            f"{API}/recipients/import", headers=h, files={"file": ("r.csv", csv_data.encode())}
        ).json()["updated"]
        == 2
    )
    db.expire_all()
    assert {r.email: r.status for r in db.scalars(select(Recipient))} == {
        "stop@example.com": "unsubscribed",
        "bounce@example.com": "bounced",
    }


def test_csv_import_errors(make, client):
    h = make.operator_headers()
    r = client.post(f"{API}/recipients/import", headers=h, files={"file": ("r.csv", b"name\nAna\n")})
    assert r.status_code == 400 and "email" in r.json()["error"]["message"]
    too_big = "email\n" + "\n".join(f"u{i}@example.com" for i in range(10_001))
    r = client.post(f"{API}/recipients/import", headers=h, files={"file": ("r.csv", too_big.encode())})
    assert r.status_code == 400 and "10000" in r.json()["error"]["message"]
    r = client.post(
        f"{API}/recipients/import",
        headers=h,
        files={"file": ("r.csv", b"email\n" + b"a" * (5 * 1024 * 1024))},
    )
    assert r.status_code == 400


def test_segments_filter_and_exclusions(make, client, db):
    h = make.operator_headers()
    make_recipient(db, "a@example.com", "client", direction="export")
    make_recipient(db, "b@example.com", "client", direction="import")
    make_recipient(db, "c@example.com", "prospect", direction="export")
    make_recipient(db, "d@example.com", "client", status="unsubscribed", direction="export")
    make_recipient(db, "e@example.com", "client", status="bounced", direction="export")
    seg = client.post(
        f"{API}/segments",
        headers=h,
        json={"name": "export clients", "filter": {"type": "client", "fields": {"direction": "export"}}},
    )
    assert seg.status_code == 201
    assert client.get(f"{API}/segments/{seg.json()['id']}/count", headers=h).json() == {"count": 1}
    everyone = client.post(f"{API}/segments", headers=h, json={"name": "all", "filter": {}}).json()
    assert client.get(f"{API}/segments/{everyone['id']}/count", headers=h).json() == {"count": 3}


def test_only_admin_deletes_segments_and_not_when_used(make, client, db):
    import datetime as dt

    from app.models.campaigns import Campaign, Template

    op = make.operator_headers()
    seg = client.post(f"{API}/segments", headers=op, json={"name": "s"}).json()
    assert client.delete(f"{API}/segments/{seg['id']}", headers=op).status_code == 403
    admin = make.admin_headers()
    t = Template(name="t", html_frame="x")
    db.add(t)
    db.flush()
    db.add(
        Campaign(
            name="c",
            template_id=t.id,
            segment_id=uuid.UUID(seg["id"]),
            weekday=0,
            send_time=dt.time(9),
            timezone="UTC",
        )
    )
    db.commit()
    assert client.delete(f"{API}/segments/{seg['id']}", headers=admin).status_code == 409


def test_unsubscribe_requires_post_and_skips_pending(make, client, db):
    import datetime as dt

    from app.models.campaigns import Campaign, Template
    from app.models.recipients import Segment

    r = make_recipient(db, "x@example.com")
    other = make_recipient(db, "y@example.com")
    t, s = Template(name="t", html_frame="x"), Segment(name="s", filter={})
    db.add_all([t, s])
    db.flush()
    c = Campaign(name="c", template_id=t.id, segment_id=s.id, weekday=0, send_time=dt.time(9), timezone="UTC")
    db.add(c)
    db.flush()
    run = Run(campaign_id=c.id, iso_year=2026, iso_week=50, scheduled_for=dt.datetime.now(dt.UTC))
    db.add(run)
    db.flush()
    for rec, st in ((r, "draft"), (r, "sent"), (other, "draft")):
        yr_week = 50 if st == "draft" else 49
        db.add(
            Message(
                run_id=run.id,
                campaign_id=c.id,
                recipient_id=rec.id,
                recipient_email=rec.email,
                iso_year=2026,
                iso_week=yr_week,
                status=st,
            )
        )
    db.commit()
    token = make_token(r.id)
    page = client.get(f"/u/{token}")
    assert page.status_code == 200 and "Confirmar" in page.text
    db.expire_all()
    assert db.get(Recipient, r.id).status == "active"  # a GET alone never unsubscribes
    done = client.post(f"/u/{token}")
    assert done.status_code == 200
    db.expire_all()
    rec = db.get(Recipient, r.id)
    assert rec.status == "unsubscribed" and rec.unsubscribed_at is not None
    statuses = {(m.recipient_email, m.iso_week): m.status for m in db.scalars(select(Message))}
    assert statuses[("x@example.com", 50)] == "skipped"
    assert statuses[("x@example.com", 49)] == "sent"
    assert statuses[("y@example.com", 50)] == "draft"
    assert client.post(f"/u/{token}").status_code == 200  # idempotent
    assert client.get("/u/not-a-valid-token").status_code == 404
    assert client.post(f"/u/{make_token(uuid.uuid4())}").status_code == 404
