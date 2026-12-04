import os
from datetime import timedelta

from sqlalchemy import select

from app.models.base import utcnow
from app.models.system import AuditLog, DeviceToken
from app.models.users import Session, User

API = "/api/v1"


def test_login_ok_and_wrong_password(make, client):
    make.user("a@example.com", "operator")
    ok = client.post(f"{API}/auth/login", json={"email": "A@Example.com", "password": "correct-horse-1"})
    assert ok.status_code == 200
    body = ok.json()
    assert body["user"]["email"] == "a@example.com" and body["access_token"] and body["refresh_token"]
    bad = client.post(f"{API}/auth/login", json={"email": "a@example.com", "password": "nope"})
    assert bad.status_code == 401
    assert bad.json()["error"]["code"] == 401


def test_login_rate_limit(make, client):
    make.user("a@example.com", "operator")
    for _ in range(5):
        assert (
            client.post(f"{API}/auth/login", json={"email": "a@example.com", "password": "x"}).status_code
            == 401
        )
    r = client.post(f"{API}/auth/login", json={"email": "a@example.com", "password": "correct-horse-1"})
    assert r.status_code == 429


def test_refresh_rotation_and_reuse_detection(make, client, db):
    make.user("a@example.com", "operator")
    first = make.login("a@example.com")
    second = client.post(f"{API}/auth/refresh", json={"refresh_token": first["refresh_token"]})
    assert second.status_code == 200
    new_refresh = second.json()["refresh_token"]
    assert new_refresh != first["refresh_token"]
    # reusing the rotated token fails and ends every session
    reuse = client.post(f"{API}/auth/refresh", json={"refresh_token": first["refresh_token"]})
    assert reuse.status_code == 401
    after = client.post(f"{API}/auth/refresh", json={"refresh_token": new_refresh})
    assert after.status_code == 401


def test_refresh_expired(make, client, db):
    make.user("a@example.com", "operator")
    tokens = make.login("a@example.com")
    db.execute(Session.__table__.update().values(expires_at=utcnow() - timedelta(seconds=1)))
    db.commit()
    assert (
        client.post(f"{API}/auth/refresh", json={"refresh_token": tokens["refresh_token"]}).status_code == 401
    )


def test_expired_access_token_rejected(make, client, db):
    from app.services.auth import create_access_token

    u = make.user("a@example.com", "operator")
    old = create_access_token(u, now=utcnow() - timedelta(hours=1))
    r = client.get(f"{API}/auth/me", headers={"Authorization": f"Bearer {old}"})
    assert r.status_code == 401


def test_only_hash_of_refresh_token_is_stored(make, db):
    make.user("a@example.com", "operator")
    tokens = make.login("a@example.com")
    stored = db.scalars(select(Session.refresh_token_hash)).all()
    assert tokens["refresh_token"] not in stored


def test_deactivated_user_loses_access_at_once(make, client, db):
    make.user("admin@example.com", "admin")
    op = make.user("op@example.com", "operator")
    admin_h = make.headers("admin@example.com")
    op_tokens = make.login("op@example.com")
    op_h = {"Authorization": f"Bearer {op_tokens['access_token']}"}
    db.add(DeviceToken(user_id=op.id, expo_push_token="ExponentPushToken[abc]", platform="ios"))
    db.commit()
    assert client.get(f"{API}/auth/me", headers=op_h).status_code == 200
    r = client.patch(f"{API}/users/{op.id}", json={"is_active": False}, headers=admin_h)
    assert r.status_code == 200
    assert client.get(f"{API}/auth/me", headers=op_h).status_code == 401
    assert (
        client.post(f"{API}/auth/refresh", json={"refresh_token": op_tokens["refresh_token"]}).status_code
        == 401
    )
    db.expire_all()
    assert db.scalars(select(DeviceToken)).all() == []
    assert (
        client.post(
            f"{API}/auth/login", json={"email": "op@example.com", "password": "correct-horse-1"}
        ).status_code
        == 401
    )


def test_change_password_flow_and_guard(make, client, db):
    make.user("a@example.com", "admin", must_change_password=True)
    tokens = make.login("a@example.com")
    h = {"Authorization": f"Bearer {tokens['access_token']}"}
    assert client.get(f"{API}/users", headers=h).status_code == 403  # blocked until changed
    assert client.get(f"{API}/auth/me", headers=h).json()["must_change_password"] is True
    bad = client.post(
        f"{API}/auth/change-password",
        headers=h,
        json={"current_password": "wrong", "new_password": "a-brand-new-pass-1"},
    )
    assert bad.status_code == 400
    short = client.post(
        f"{API}/auth/change-password",
        headers=h,
        json={"current_password": "correct-horse-1", "new_password": "short"},
    )
    assert short.status_code == 422
    ok = client.post(
        f"{API}/auth/change-password",
        headers=h,
        json={"current_password": "correct-horse-1", "new_password": "a-brand-new-pass-1"},
    )
    assert ok.status_code == 200
    h2 = {"Authorization": f"Bearer {ok.json()['access_token']}"}
    assert client.get(f"{API}/users", headers=h2).status_code == 200
    # old refresh token no longer works
    assert (
        client.post(f"{API}/auth/refresh", json={"refresh_token": tokens["refresh_token"]}).status_code == 401
    )


def test_bootstrap_first_admin(db, monkeypatch):
    from app.config import get_settings
    from app.services.auth import bootstrap_admin

    monkeypatch.setenv("FIRST_ADMIN_EMAIL", "Boss@Example.com")
    monkeypatch.setenv("FIRST_ADMIN_PASSWORD", "initial-password-1")
    get_settings.cache_clear()
    try:
        u = bootstrap_admin(db)
        db.commit()
        assert (
            u is not None and u.role == "admin" and u.must_change_password and u.email == "boss@example.com"
        )
        assert bootstrap_admin(db) is None  # only when no users exist
        assert db.scalars(select(User)).all().__len__() == 1
    finally:
        monkeypatch.delenv("FIRST_ADMIN_EMAIL")
        monkeypatch.delenv("FIRST_ADMIN_PASSWORD")
        get_settings.cache_clear()
        assert os.environ.get("FIRST_ADMIN_EMAIL") is None


def test_password_is_hashed(make, db):
    u = make.user("a@example.com", "operator")
    assert u.password_hash.startswith("$argon2id$") and "correct-horse-1" not in u.password_hash


def test_user_management_and_audit(make, client, db):
    h = make.admin_headers()
    r = client.post(
        f"{API}/users",
        headers=h,
        json={"email": "new@example.com", "password": "long-enough-pw-1", "role": "operator"},
    )
    assert r.status_code == 201 and r.json()["must_change_password"] is True
    dup = client.post(
        f"{API}/users",
        headers=h,
        json={"email": "NEW@example.com", "password": "long-enough-pw-1", "role": "operator"},
    )
    assert dup.status_code == 409
    uid = r.json()["id"]
    reset = client.post(f"{API}/users/{uid}/reset-password", headers=h)
    temp = reset.json()["temporary_password"]
    assert (
        client.post(f"{API}/auth/login", json={"email": "new@example.com", "password": temp}).status_code
        == 200
    )
    audit = client.get(f"{API}/audit", headers=h).json()
    actions = {a["action"] for a in audit}
    assert {"user.create", "user.reset_password"} <= actions
    dumped = str(db.scalars(select(AuditLog.details)).all())
    assert temp not in dumped and "long-enough-pw-1" not in dumped


def test_last_admin_cannot_be_removed(make, client):
    h = make.admin_headers()
    admin = make.db.scalar(select(User).where(User.email == "admin@example.com"))
    assert client.patch(f"{API}/users/{admin.id}", headers=h, json={"role": "operator"}).status_code == 409
    assert client.patch(f"{API}/users/{admin.id}", headers=h, json={"is_active": False}).status_code == 409
    other = make.user("admin2@example.com", "admin")
    assert client.patch(f"{API}/users/{other.id}", headers=h, json={"role": "operator"}).status_code == 200
    # back to a single admin again
    assert client.patch(f"{API}/users/{admin.id}", headers=h, json={"role": "operator"}).status_code == 409


def test_concurrent_demotion_keeps_one_admin(make, client):
    from concurrent.futures import ThreadPoolExecutor

    a1 = make.user("a1@example.com", "admin")
    a2 = make.user("a2@example.com", "admin")
    h1, h2 = make.headers("a1@example.com"), make.headers("a2@example.com")

    def demote(args):
        uid, h = args
        return client.patch(f"{API}/users/{uid}", headers=h, json={"role": "operator"}).status_code

    with ThreadPoolExecutor(2) as pool:
        codes = sorted(pool.map(demote, [(a2.id, h1), (a1.id, h2)]))
    assert codes == [200, 409] or codes == [200, 401]
    make.db.expire_all()
    admins = make.db.scalars(select(User).where(User.role == "admin", User.is_active.is_(True))).all()
    assert len(admins) == 1
