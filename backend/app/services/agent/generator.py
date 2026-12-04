"""Generation loop (design 4.6): retries, rate limit, call cap, storing the generated email."""

import threading
import time
import uuid
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor

from sqlalchemy import select

from app.db import session_scope
from app.logging_setup import get_logger
from app.models.base import utcnow
from app.models.campaigns import (
    MSG_DRAFT,
    MSG_FAILED,
    MSG_GENERATING,
    MSG_PENDING,
    MSG_SKIPPED,
    Message,
)
from app.models.recipients import STATUS_ACTIVE, Recipient
from app.services import rendering
from app.services.agent.base import GeneratedEmail, LLMProvider, ProviderError
from app.services.agent.prompt import AgentConfig, build_payload, build_system_prompt
from app.services.ratelimit import TokenBucket
from app.services.unsubscribe import unsubscribe_url

log = get_logger("agent")

MAX_ATTEMPTS = 3
RETRY_DELAYS = (2.0, 8.0, 30.0)


class GenerationFailed(Exception):
    """All attempts for one recipient failed. The message is safe to store and show."""


class CapReached(Exception):
    pass


class FatalProviderError(Exception):
    """The provider cannot be used at all (for example the token was revoked): stop the whole run."""


class CallBudget:
    """Counts every provider call, retries included, against a per-run cap (R9.10)."""

    def __init__(self, limit: int, used: int = 0) -> None:
        self.limit = limit
        self.used = used
        self._lock = threading.Lock()

    def take(self) -> None:
        with self._lock:
            if self.used >= self.limit:
                raise CapReached()
            self.used += 1


def max_tokens_for(cfg: AgentConfig) -> int:
    return cfg.max_body_chars // 2 + 400


def _check_output(email: GeneratedEmail, cfg: AgentConfig) -> None:
    text = rendering.html_to_text(rendering.sanitize_html(email.body_html))
    if not text:
        raise ProviderError("The model returned an empty body.")
    if len(text) > cfg.max_body_chars:
        raise ProviderError(f"The body has {len(text)} characters; the maximum is {cfg.max_body_chars}.")


def generate_email(
    provider: LLMProvider,
    cfg: AgentConfig,
    recipient,
    content: dict,
    *,
    budget: CallBudget | None = None,
    limiter: TokenBucket | None = None,
    sleep: Callable[[float], None] | None = None,
    delays: tuple[float, ...] | None = None,
) -> GeneratedEmail:
    sleep = sleep or time.sleep
    delays = delays or RETRY_DELAYS
    system = build_system_prompt(cfg)
    payload = build_payload(recipient, content)
    last_error = "unknown error"
    for attempt in range(MAX_ATTEMPTS):
        if budget is not None:
            budget.take()  # raises CapReached
        if limiter is not None:
            limiter.acquire()
        try:
            email = provider.generate(system=system, payload=payload, max_tokens=max_tokens_for(cfg))
            _check_output(email, cfg)
            return email
        except ProviderError as exc:
            if not exc.retryable:
                raise FatalProviderError(exc.message) from None
            last_error = exc.message
        if attempt < MAX_ATTEMPTS - 1:
            sleep(delays[min(attempt, len(delays) - 1)])
    raise GenerationFailed(f"Generation failed after {MAX_ATTEMPTS} attempts: {last_error}")


def generate_pending_messages(
    run_id: uuid.UUID,
    provider: LLMProvider,
    cfg: AgentConfig,
    content: dict,
    template: dict,
    budget: CallBudget,
    limiter: TokenBucket | None,
    *,
    concurrency: int = 4,
    batch_size: int = 50,
    sleep: Callable[[float], None] | None = None,
    delays: tuple[float, ...] | None = None,
) -> None:
    """Turn every ``pending`` message of the run into ``draft`` (or ``failed``/``skipped``)."""
    fatal: list[str] = []

    def process(message_id: uuid.UUID) -> None:
        if fatal:
            return
        with session_scope() as db:
            message = db.scalar(
                select(Message)
                .where(Message.id == message_id, Message.status == MSG_PENDING)
                .with_for_update(skip_locked=True)
            )
            if message is None:
                return
            recipient = db.get(Recipient, message.recipient_id) if message.recipient_id else None
            if recipient is None or recipient.status != STATUS_ACTIVE:
                message.status = MSG_SKIPPED
                message.error = "Recipient is no longer active"
                return
            message.status = MSG_GENERATING
            db.commit()
            try:
                email = generate_email(
                    provider,
                    cfg,
                    recipient,
                    content,
                    budget=budget,
                    limiter=limiter,
                    sleep=sleep,
                    delays=delays,
                )
            except CapReached:
                message.status, message.error = MSG_FAILED, "Agent call cap reached for this run"
                return
            except GenerationFailed as exc:
                message.status, message.error = MSG_FAILED, str(exc)[:500]
                return
            except FatalProviderError as exc:
                fatal.append(str(exc))
                message.status = MSG_PENDING  # picked up again after the admin fixes the credentials
                return
            try:
                rendered = rendering.render_frame(
                    template["html_frame"],
                    recipient=rendering.recipient_context(recipient),
                    content=content,
                    agent_subject=email.subject,
                    agent_body_html=email.body_html,
                    unsubscribe_url=unsubscribe_url(recipient.id),
                )
            except rendering.TemplateProblem as exc:
                message.status, message.error = MSG_FAILED, f"Rendering failed: {exc}"[:500]
                return
            prefix = template.get("subject_prefix") or ""
            message.subject = f"{prefix}{email.subject}".strip()
            message.agent_body_html = rendering.sanitize_html(email.body_html)
            message.body_html = rendered.html
            message.body_text = rendered.text
            message.status = MSG_DRAFT
            message.generated_at = utcnow()
            message.error = None

    while not fatal:
        with session_scope() as db:
            ids = list(
                db.scalars(
                    select(Message.id)
                    .where(Message.run_id == run_id, Message.status == MSG_PENDING)
                    .order_by(Message.created_at, Message.id)
                    .limit(batch_size)
                ).all()
            )
        if not ids:
            break
        with ThreadPoolExecutor(max_workers=concurrency) as pool:
            list(pool.map(process, ids))
    if fatal:
        raise FatalProviderError(fatal[0])
