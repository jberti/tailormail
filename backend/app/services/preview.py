"""Preview and test sends: generate one email without touching ``messages`` (R3.4, R6.5, R9.8)."""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy.orm import Session as DbSession

from app.models.campaigns import Campaign, Template
from app.models.recipients import Recipient
from app.services import rendering, scheduling
from app.services.agent.base import ProviderError
from app.services.agent.credentials import load_provider
from app.services.agent.generator import (
    CapReached,
    FatalProviderError,
    GenerationFailed,
    generate_email,
)
from app.services.agent.prompt import AgentConfig
from app.services.app_settings import get_app_settings
from app.services.content import resolve_content
from app.services.ratelimit import shared_bucket


class PreviewError(Exception):
    def __init__(self, message: str, status_code: int = 422) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


@dataclass
class PreviewResult:
    subject: str
    html: str
    text: str


def generate_preview(
    db: DbSession,
    campaign: Campaign,
    recipient_id: uuid.UUID,
    *,
    iso_year: int | None,
    iso_week: int | None,
    content: dict | None,
    unsubscribe_url: str,
) -> PreviewResult:
    recipient = db.get(Recipient, recipient_id)
    if recipient is None:
        raise PreviewError("Recipient not found", 404)
    template = db.get(Template, campaign.template_id)
    if template is None:
        raise PreviewError("Template not found", 404)
    if content is None:
        if iso_year is None or iso_week is None:
            iso_year, iso_week = scheduling.current_iso_week(campaign.timezone, datetime.now(UTC))
        resolved = resolve_content(db, campaign.id, iso_year, iso_week, campaign.reuse_last_content)
        if resolved is None:
            raise PreviewError(f"There is no weekly content for {iso_year}-W{iso_week:02d}")
        content = resolved[0]
    try:
        provider = load_provider(db)
    except ProviderError as exc:
        raise PreviewError(exc.message, 409) from None
    settings = get_app_settings(db)
    try:
        email = generate_email(
            provider,
            AgentConfig.from_campaign(campaign),
            recipient,
            content,
            limiter=shared_bucket("agent-preview", settings.agent_rate_per_minute),
        )
    except FatalProviderError as exc:
        raise PreviewError(str(exc), 409) from None
    except GenerationFailed as exc:
        raise PreviewError(str(exc), 502) from None
    except CapReached:  # no budget is passed for previews, kept for completeness
        raise PreviewError("Agent call cap reached", 429) from None
    try:
        rendered = rendering.render_frame(
            template.html_frame,
            recipient=rendering.recipient_context(recipient),
            content=content,
            agent_subject=email.subject,
            agent_body_html=email.body_html,
            unsubscribe_url=unsubscribe_url,
        )
    except rendering.TemplateProblem as exc:
        raise PreviewError(str(exc)) from None
    subject = f"{template.subject_prefix or ''}{email.subject}".strip()
    return PreviewResult(subject=subject, html=rendered.html, text=rendered.text)
