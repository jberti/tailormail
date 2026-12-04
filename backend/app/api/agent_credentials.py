from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session as DbSession

from app.api.deps import require_capability
from app.db import get_db
from app.models.base import utcnow
from app.models.system import AgentCredential
from app.models.users import User
from app.services import crypto
from app.services.agent import registry
from app.services.agent.base import ProviderError
from app.services.agent.credentials import get_credentials
from app.services.audit import audit

router = APIRouter(prefix="/settings/agent-credentials", tags=["settings"])
admin = Depends(require_capability("credentials.manage"))


class CredentialsIn(BaseModel):
    provider: str = Field(default="anthropic", max_length=50)
    token: str = Field(min_length=8, max_length=500)


class CredentialsOut(BaseModel):
    configured: bool
    provider: str | None = None
    masked: str | None = None
    verified_at: datetime | None = None
    providers: list[str]


def _out(row: AgentCredential | None) -> CredentialsOut:
    if row is None:
        return CredentialsOut(configured=False, providers=registry.provider_names())
    return CredentialsOut(
        configured=True,
        provider=row.provider,
        masked=f"…{row.token_last4}",
        verified_at=row.verified_at,
        providers=registry.provider_names(),
    )


@router.get("", response_model=CredentialsOut)
def read_credentials(_: User = admin, db: DbSession = Depends(get_db)):
    return _out(get_credentials(db))


@router.put("", response_model=CredentialsOut)
def save_credentials(body: CredentialsIn, actor: User = admin, db: DbSession = Depends(get_db)):
    token = body.token.strip()
    try:
        provider = registry.build_provider(body.provider, token)
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    try:
        provider.verify()  # nothing is saved when the provider rejects the token
    except ProviderError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, exc.message) from None
    row = get_credentials(db)
    if row is None:
        row = AgentCredential(provider=body.provider, token_encrypted="", token_last4="")
        db.add(row)
    row.provider = body.provider
    row.token_encrypted = crypto.encrypt(token)
    row.token_last4 = token[-4:]
    row.verified_at = utcnow()
    db.flush()
    audit(
        db,
        actor,
        "credentials.update",
        "agent_credentials",
        row.id,
        {"provider": row.provider, "last4": row.token_last4},
    )
    return _out(row)
