"""Single source of truth for what each role may do (design 4.1)."""

from app.models.users import ROLE_ADMIN, ROLE_OPERATOR

BOTH = frozenset({ROLE_ADMIN, ROLE_OPERATOR})
ADMIN_ONLY = frozenset({ROLE_ADMIN})

CAPABILITIES: dict[str, frozenset[str]] = {
    "recipients.manage": BOTH,
    "segments.manage": BOTH,
    "segments.delete": ADMIN_ONLY,
    "templates.manage": BOTH,
    "templates.delete": ADMIN_ONLY,
    "content.manage": BOTH,
    "campaigns.manage": BOTH,
    "campaigns.delete": ADMIN_ONLY,
    "campaigns.approval_mode": ADMIN_ONLY,
    "campaigns.preview": BOTH,
    "runs.view": BOTH,
    "messages.review": BOTH,
    "devices.manage": BOTH,
    "settings.manage": ADMIN_ONLY,
    "credentials.manage": ADMIN_ONLY,
    "users.manage": ADMIN_ONLY,
    "audit.view": ADMIN_ONLY,
}


def can(role: str, capability: str) -> bool:
    return role in CAPABILITIES.get(capability, frozenset())
