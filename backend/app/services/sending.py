"""SMTP delivery (design 4.9): rate limit, retries, bounce handling."""

import smtplib
import ssl
import uuid
from collections.abc import Callable
from datetime import datetime, timedelta
from email.message import EmailMessage

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session as DbSession

from app.config import get_settings
from app.db import session_scope
from app.logging_setup import get_logger
from app.models.base import utcnow
from app.models.campaigns import (
    MSG_APPROVED,
    MSG_BOUNCED,
    MSG_FAILED,
    MSG_SENDING,
    MSG_SENT,
    MSG_SKIPPED,
    Message,
)
from app.models.recipients import STATUS_ACTIVE, STATUS_BOUNCED, Recipient
from app.models.system import AppSettings
from app.services.app_settings import get_app_settings
from app.services.emailbuilder import build_mime  # noqa: F401  (re-exported for callers)
from app.services.ratelimit import TokenBucket
from app.services.unsubscribe import unsubscribe_url

log = get_logger("sending")

# Delays before retry 1, 2 and 3 (R7.3): the first attempt plus three retries.
RETRY_DELAYS = (timedelta(minutes=1), timedelta(minutes=5), timedelta(minutes=15))


class SendError(Exception):
    pass


class TemporarySendError(SendError):
    """Try again later (connection problem, 4xx reply)."""


class PermanentRecipientError(SendError):
    """The server refused this recipient for good (5xx to RCPT TO or DATA)."""


class FatalSendError(SendError):
    """The server cannot be used (authentication, sender refused, not configured): fail the whole run."""


class SmtpSender:
    """One reusable SMTP connection. Reconnects when the server drops it."""

    def __init__(self, settings: AppSettings, password: str, timeout: float = 30.0) -> None:
        if not settings.smtp_host or not settings.from_address:
            raise FatalSendError("SMTP is not configured: an admin must set the host and sender address.")
        self.settings = settings
        self.password = password
        self.timeout = timeout
        self._conn: smtplib.SMTP | None = None

    def _connect(self) -> smtplib.SMTP:
        s = self.settings
        try:
            if s.smtp_security == "tls":
                conn: smtplib.SMTP = smtplib.SMTP_SSL(
                    s.smtp_host, s.smtp_port, timeout=self.timeout, context=ssl.create_default_context()
                )
            else:
                conn = smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=self.timeout)
                if s.smtp_security == "starttls":
                    conn.starttls(context=ssl.create_default_context())
            if s.smtp_username:
                conn.login(s.smtp_username, self.password)
        except smtplib.SMTPAuthenticationError as exc:
            raise FatalSendError(f"SMTP authentication failed ({exc.smtp_code}).") from None
        except smtplib.SMTPResponseException as exc:
            kind = TemporarySendError if 400 <= exc.smtp_code < 500 else FatalSendError
            raise kind(f"SMTP server replied {exc.smtp_code} while connecting.") from None
        except (smtplib.SMTPException, OSError) as exc:
            raise TemporarySendError(f"Cannot connect to the SMTP server: {type(exc).__name__}") from None
        return conn

    def close(self) -> None:
        if self._conn is not None:
            try:
                self._conn.quit()
            except (smtplib.SMTPException, OSError):
                pass
            self._conn = None

    def send(self, msg: EmailMessage) -> None:
        if self._conn is None:
            self._conn = self._connect()
        try:
            self._conn.send_message(msg, from_addr=self.settings.from_address)
        except smtplib.SMTPRecipientsRefused as exc:
            codes = [code for code, _ in exc.recipients.values()]
            if any(c >= 500 for c in codes):
                raise PermanentRecipientError(f"Recipient refused ({codes[0]}).") from None
            raise TemporarySendError(f"Recipient temporarily refused ({codes[0]}).") from None
        except smtplib.SMTPSenderRefused as exc:
            if exc.smtp_code >= 500:
                raise FatalSendError(f"Sender address refused by the server ({exc.smtp_code}).") from None
            raise TemporarySendError(f"Sender temporarily refused ({exc.smtp_code}).") from None
        except smtplib.SMTPDataError as exc:
            if exc.smtp_code >= 500:
                raise PermanentRecipientError(f"Message rejected by the server ({exc.smtp_code}).") from None
            raise TemporarySendError(f"Server deferred the message ({exc.smtp_code}).") from None
        except smtplib.SMTPResponseException as exc:
            kind = TemporarySendError if 400 <= exc.smtp_code < 500 else FatalSendError
            raise kind(f"SMTP server replied {exc.smtp_code}.") from None
        except (smtplib.SMTPServerDisconnected, smtplib.SMTPException, OSError) as exc:
            self._conn = None
            raise TemporarySendError(f"SMTP connection problem: {type(exc).__name__}") from None


SenderFactory = Callable[[AppSettings], SmtpSender]


def default_sender_factory(settings: AppSettings) -> SmtpSender:
    return SmtpSender(settings, get_settings().smtp_password)


sender_factory: SenderFactory = default_sender_factory


def make_sender(db: DbSession) -> SmtpSender:
    settings = get_app_settings(db)
    return sender_factory(settings)


def build_message_for(settings: AppSettings, message: Message, recipient: Recipient) -> EmailMessage:
    return build_mime(
        subject=message.subject or "",
        html=message.body_html or "",
        text=message.body_text or "",
        from_name=settings.from_name,
        from_address=settings.from_address,
        to_address=recipient.email,
        unsubscribe_url=unsubscribe_url(recipient.id),
    )


def deliver_due_messages(
    run_id: uuid.UUID,
    sender: SmtpSender,
    limiter: TokenBucket | None,
    *,
    now_fn: Callable[[], datetime] = utcnow,
    delays: tuple[timedelta, ...] = RETRY_DELAYS,
) -> bool:
    """Send every approved message that is due. Returns True while messages still wait for a retry.

    Raises FatalSendError when the SMTP server cannot be used; unsent messages stay approved.
    """
    settings = sender.settings
    while True:
        with session_scope() as db:
            message = db.scalar(
                select(Message)
                .where(
                    Message.run_id == run_id,
                    Message.status == MSG_APPROVED,
                    or_(Message.next_attempt_at.is_(None), Message.next_attempt_at <= now_fn()),
                )
                .order_by(Message.created_at, Message.id)
                .limit(1)
                .with_for_update(skip_locked=True)
            )
            if message is None:
                break
            recipient = db.get(Recipient, message.recipient_id) if message.recipient_id else None
            if recipient is None or recipient.status != STATUS_ACTIVE:
                message.status = MSG_SKIPPED
                message.error = "Recipient is no longer active"
                continue
            message.status = MSG_SENDING
            message.attempts += 1
            db.commit()  # visible before the SMTP call: a crash now is detected, never re-sent blindly
            mime = build_message_for(settings, message, recipient)
            if limiter is not None:
                limiter.acquire()
            try:
                sender.send(mime)
            except TemporarySendError as exc:
                if message.attempts > len(delays):
                    message.status = MSG_FAILED
                    message.error = f"{exc} Gave up after {message.attempts} attempts."
                else:
                    message.status = MSG_APPROVED
                    message.next_attempt_at = now_fn() + delays[message.attempts - 1]
                    message.error = str(exc)
                continue
            except PermanentRecipientError as exc:
                message.status = MSG_BOUNCED
                message.error = str(exc)
                recipient.status = STATUS_BOUNCED
                recipient.bounced_at = now_fn()
                continue
            except FatalSendError:
                message.status = MSG_APPROVED  # untouched: a retry can resume once the SMTP issue is fixed
                message.attempts -= 1
                db.commit()  # keep the reset: the context manager would roll back on the re-raise
                raise
            message.status = MSG_SENT
            message.sent_at = now_fn()
            message.error = None
    with session_scope() as db:
        waiting = db.scalar(
            select(func.count())
            .select_from(Message)
            .where(
                Message.run_id == run_id, Message.status == MSG_APPROVED, Message.next_attempt_at > now_fn()
            )
        )
    return bool(waiting)
