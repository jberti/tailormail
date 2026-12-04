from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession

from app.models.system import AgentCredential
from app.services import crypto
from app.services.agent import registry
from app.services.agent.base import LLMProvider, ProviderError


def get_credentials(db: DbSession) -> AgentCredential | None:
    return db.scalar(select(AgentCredential).limit(1))


def load_provider(db: DbSession) -> LLMProvider:
    """Provider built from the stored token. Raises ProviderError when nothing usable is stored."""
    row = get_credentials(db)
    if row is None:
        raise ProviderError(
            "No agent credentials are configured. An admin must enter the access token.", retryable=False
        )
    try:
        token = crypto.decrypt(row.token_encrypted)
    except crypto.DecryptionError as exc:
        raise ProviderError(str(exc), retryable=False) from None
    try:
        return registry.build_provider(row.provider, token)
    except ValueError as exc:
        raise ProviderError(str(exc), retryable=False) from None
