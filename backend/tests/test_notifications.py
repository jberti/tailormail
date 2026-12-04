import httpx
from sqlalchemy import select

from app.models.system import DeviceToken, Notification
from app.services import notifications as notify

API = "/api/v1"
T1, T2, T3 = "ExponentPushToken[aaa111]", "ExponentPushToken[bbb222]", "ExpoPushToken[ccc333]"


class FakeExpo:
    def __init__(self, tickets=None, fail=False):
        self.requests = []
        self.tickets = tickets
        self.fail = fail

    def post(self, url, json=None, timeout=None, headers=None):
        self.requests.append((url, json))
        if self.fail:
            raise httpx.ConnectError("down")
        data = self.tickets or [{"status": "ok", "id": str(i)} for i, _ in enumerate(json)]
        return httpx.Response(200, json={"data": data}, request=httpx.Request("POST", url))


def test_device_registration_flow(make, client, db):
    h = make.operator_headers()
    assert (
        client.post(f"{API}/devices", headers=h, json={"expo_push_token": "not-a-token"}).status_code == 422
    )
    r = client.post(f"{API}/devices", headers=h, json={"expo_push_token": T1, "platform": "ios"})
    assert r.status_code == 201 and r.json() == {"expo_push_token": T1, "platform": "ios"}
    assert (
        client.post(f"{API}/devices", headers=h, json={"expo_push_token": T1, "platform": "ios"}).status_code
        == 201
    )
    assert len(db.scalars(select(DeviceToken)).all()) == 1  # idempotent
    other = make.admin_headers()
    # another user cannot delete it, but signing in on the same phone moves it to the new user
    assert client.delete(f"{API}/devices/{T1}", headers=other).status_code == 204
    assert len(db.scalars(select(DeviceToken)).all()) == 1
    assert (
        client.post(
            f"{API}/devices", headers=other, json={"expo_push_token": T1, "platform": "android"}
        ).status_code
        == 201
    )
    db.expire_all()
    owner = db.scalars(select(DeviceToken)).one()
    assert owner.platform == "android" and str(owner.user_id) != ""
    assert client.delete(f"{API}/devices/{T1}", headers=other).status_code == 204
    assert db.scalars(select(DeviceToken)).all() == []


def test_notify_all_targets_active_users_and_pushes(make, client, db, monkeypatch):
    admin = make.user("admin@example.com", "admin")
    op = make.user("op@example.com", "operator")
    gone = make.user("gone@example.com", "operator", is_active=False)
    db.add_all(
        [
            DeviceToken(user_id=admin.id, expo_push_token=T1, platform="ios"),
            DeviceToken(user_id=op.id, expo_push_token=T2, platform="android"),
            DeviceToken(user_id=gone.id, expo_push_token=T3, platform="ios"),
        ]
    )
    db.commit()
    expo = FakeExpo()
    monkeypatch.setattr(notify.httpx, "post", expo.post)
    import uuid

    run_id = uuid.uuid4()
    assert notify.notify_all(db, notify.DRAFTS_READY, run_id, "5 drafts are waiting") == 2
    db.commit()
    rows = db.scalars(select(Notification)).all()
    assert {str(r.user_id) for r in rows} == {str(admin.id), str(op.id)}
    ((url, payload),) = expo.requests
    assert sorted(p["to"] for p in payload) == [T1, T2]  # the deactivated user's device is not used
    assert (
        payload[0]["title"] == "Drafts waiting for approval" and payload[0]["body"] == "5 drafts are waiting"
    )
    assert payload[0]["data"] == {"kind": "drafts_ready", "run_id": str(run_id)}


def test_unregistered_tokens_are_removed(make, db, monkeypatch):
    admin = make.user("admin@example.com", "admin")
    db.add_all(
        [DeviceToken(user_id=admin.id, expo_push_token=T1), DeviceToken(user_id=admin.id, expo_push_token=T2)]
    )
    db.commit()
    tickets = [
        {"status": "ok"},
        {"status": "error", "message": "gone", "details": {"error": "DeviceNotRegistered"}},
    ]
    expo = FakeExpo()
    monkeypatch.setattr(
        notify.httpx,
        "post",
        lambda url, json=None, **k: FakeExpo(
            tickets=[tickets[0] if p["to"] == T1 else tickets[1] for p in json]
        ).post(url, json=json),
    )
    notify.notify_all(db, notify.RUN_FAILED, None, "failed")
    db.commit()
    assert [d.expo_push_token for d in db.scalars(select(DeviceToken))] == [T1]
    assert expo.requests == []


def test_push_failure_never_breaks_the_caller(make, db, monkeypatch):
    admin = make.user("admin@example.com", "admin")
    db.add(DeviceToken(user_id=admin.id, expo_push_token=T1))
    db.commit()
    monkeypatch.setattr(notify.httpx, "post", FakeExpo(fail=True).post)
    assert notify.notify_all(db, notify.RUN_FAILED, None, "failed") == 1
    db.commit()
    assert (
        len(db.scalars(select(Notification)).all()) == 1 and len(db.scalars(select(DeviceToken)).all()) == 1
    )


def test_push_is_batched_by_100(monkeypatch):
    expo = FakeExpo()
    monkeypatch.setattr(notify.httpx, "post", expo.post)
    tokens = [f"ExponentPushToken[t{i}]" for i in range(250)]
    assert notify.send_push(tokens, "t", "b", {}) == []
    assert [len(r[1]) for r in expo.requests] == [100, 100, 50]


def test_notification_list_and_read_are_per_user(make, client, db):
    a = make.user("a@example.com", "operator")
    b = make.user("b@example.com", "operator")
    for u in (a, b):
        db.add(Notification(user_id=u.id, kind="run_failed", message=f"for {u.email}"))
        db.add(Notification(user_id=u.id, kind="run_completed", message=f"done {u.email}"))
    db.commit()
    ha, hb = make.headers("a@example.com"), make.headers("b@example.com")
    mine = client.get(f"{API}/notifications", headers=ha).json()
    assert {n["message"] for n in mine} == {"for a@example.com", "done a@example.com"}
    first = mine[0]["id"]
    assert client.post(f"{API}/notifications/{first}/read", headers=hb).status_code == 404
    assert client.post(f"{API}/notifications/{first}/read", headers=ha).json()["read_at"] is not None
    assert len(client.get(f"{API}/notifications?unread=true", headers=ha).json()) == 1
    assert client.post(f"{API}/notifications/read-all", headers=ha).status_code == 204
    assert client.get(f"{API}/notifications?unread=true", headers=ha).json() == []
    assert len(client.get(f"{API}/notifications?unread=true", headers=hb).json()) == 2
