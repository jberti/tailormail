"""Permission matrix test (design 4.1, R8.7).

Every route under /api/v1 must be listed in EXPECTED with its allowed roles. An unlisted route fails the
test, so new endpoints cannot ship without a decision about who may call them.
"""

import uuid

import pytest
from sqlalchemy import func, select

from app.main import app
from app.models.system import AuditLog
from app.models.users import User

API = "/api/v1"
BOTH = {"admin", "operator"}
ADMIN = {"admin"}
ANY_AUTH = {"admin", "operator"}
PUBLIC = None  # authentication endpoints with their own rules

EXPECTED: dict[tuple[str, str], set[str] | None] = {
    ("POST", "/auth/login"): PUBLIC,
    ("POST", "/auth/refresh"): PUBLIC,
    ("POST", "/auth/logout"): ANY_AUTH,
    ("POST", "/auth/change-password"): ANY_AUTH,
    ("GET", "/auth/me"): ANY_AUTH,
    ("GET", "/users"): ADMIN,
    ("POST", "/users"): ADMIN,
    ("PATCH", "/users/{user_id}"): ADMIN,
    ("POST", "/users/{user_id}/reset-password"): ADMIN,
    ("GET", "/audit"): ADMIN,
    ("GET", "/recipients"): BOTH,
    ("POST", "/recipients"): BOTH,
    ("POST", "/recipients/import"): BOTH,
    ("GET", "/recipients/{recipient_id}"): BOTH,
    ("PATCH", "/recipients/{recipient_id}"): BOTH,
    ("DELETE", "/recipients/{recipient_id}"): BOTH,
    ("GET", "/segments"): BOTH,
    ("POST", "/segments"): BOTH,
    ("PATCH", "/segments/{segment_id}"): BOTH,
    ("DELETE", "/segments/{segment_id}"): ADMIN,
    ("GET", "/segments/{segment_id}/count"): BOTH,
    ("GET", "/templates"): BOTH,
    ("POST", "/templates"): BOTH,
    ("POST", "/templates/validate"): BOTH,
    ("GET", "/templates/{template_id}"): BOTH,
    ("PATCH", "/templates/{template_id}"): BOTH,
    ("DELETE", "/templates/{template_id}"): ADMIN,
    ("GET", "/campaigns"): BOTH,
    ("POST", "/campaigns"): BOTH,
    ("GET", "/campaigns/{campaign_id}"): BOTH,
    ("PATCH", "/campaigns/{campaign_id}"): BOTH,
    ("DELETE", "/campaigns/{campaign_id}"): ADMIN,
    ("POST", "/campaigns/{campaign_id}/pause"): BOTH,
    ("POST", "/campaigns/{campaign_id}/resume"): BOTH,
    ("GET", "/campaigns/{campaign_id}/content"): BOTH,
    ("PUT", "/campaigns/{campaign_id}/content/{iso_year}/{iso_week}"): BOTH,
    ("POST", "/campaigns/{campaign_id}/preview"): BOTH,
    ("POST", "/campaigns/{campaign_id}/send-test"): BOTH,
    ("GET", "/settings/agent-credentials"): ADMIN,
    ("PUT", "/settings/agent-credentials"): ADMIN,
    ("GET", "/settings"): ADMIN,
    ("PUT", "/settings"): ADMIN,
    ("GET", "/runs"): BOTH,
    ("GET", "/runs/{run_id}"): BOTH,
    ("GET", "/runs/{run_id}/messages"): BOTH,
    ("POST", "/runs/{run_id}/approve-all"): BOTH,
    ("POST", "/runs/{run_id}/retry-failed"): BOTH,
    ("GET", "/messages/{message_id}"): BOTH,
    ("PATCH", "/messages/{message_id}"): BOTH,
    ("POST", "/messages/{message_id}/approve"): BOTH,
    ("POST", "/messages/{message_id}/reject"): BOTH,
    ("POST", "/devices"): BOTH,
    ("DELETE", "/devices/{token}"): BOTH,
    ("GET", "/notifications"): BOTH,
    ("POST", "/notifications/read-all"): BOTH,
    ("POST", "/notifications/{notification_id}/read"): BOTH,
}


def api_routes():
    for route in app.routes:
        path = getattr(route, "path", "")
        if path.startswith(API):
            for method in sorted(getattr(route, "methods", set()) - {"HEAD", "OPTIONS"}):
                yield method, path[len(API) :]


def fill(path: str) -> str:
    out = path
    for part in [p for p in path.split("/") if p.startswith("{")]:
        value = "2026" if part == "{iso_year}" else "50" if part == "{iso_week}" else str(uuid.uuid4())
        out = out.replace(part, value)
    return out


def test_every_route_is_listed():
    unlisted = [r for r in api_routes() if r not in EXPECTED]
    assert not unlisted, f"Add these routes to the permission matrix: {unlisted}"


PROTECTED = [(m, p, roles) for (m, p), roles in EXPECTED.items() if roles is not None]


@pytest.mark.parametrize("method,path,roles", PROTECTED)
def test_unauthenticated_is_rejected(client, method, path, roles):
    r = client.request(method, API + fill(path), json={})
    assert r.status_code == 401


@pytest.mark.parametrize("method,path,roles", [p for p in PROTECTED if p[2] == ADMIN])
def test_operator_gets_403_and_nothing_changes(make, client, db, method, path, roles):
    headers = make.operator_headers()
    before = (
        db.scalar(select(func.count()).select_from(User)),
        db.scalar(select(func.count()).select_from(AuditLog)),
    )
    body = {"email": "x@example.com", "password": "long-enough-pw-1", "role": "admin", "is_active": False}
    r = client.request(method, API + fill(path), json=body, headers=headers)
    assert r.status_code == 403, r.text
    db.expire_all()
    after = (
        db.scalar(select(func.count()).select_from(User)),
        db.scalar(select(func.count()).select_from(AuditLog)),
    )
    assert before == after


@pytest.mark.parametrize("method,path,roles", [p for p in PROTECTED if p[2] == ADMIN])
def test_admin_is_not_forbidden(make, client, method, path, roles):
    headers = make.admin_headers()
    body = {"email": "y@example.com", "password": "long-enough-pw-1", "role": "operator"}
    r = client.request(method, API + fill(path), json=body, headers=headers)
    assert r.status_code != 403
