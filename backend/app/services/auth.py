import hashlib
import secrets
import threading
import time
from datetime import datetime, timedelta

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError
from sqlalchemy import select, update
from sqlalchemy.orm import Session as DbSession

from app.config import get_settings
from app.models.base import utcnow
from app.models.users import ROLE_ADMIN, Session, User

ACCESS_TTL = timedelta(minutes=15)
REFRESH_TTL = timedelta(days=30)
MIN_PASSWORD_LENGTH = 10

_hasher = PasswordHasher()


class AuthError(Exception):
    pass


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerifyMismatchError, InvalidHashError):
        return False


def validate_password_strength(password: str) -> None:
    if len(password) < MIN_PASSWORD_LENGTH:
        raise ValueError(f"Password must have at least {MIN_PASSWORD_LENGTH} characters")


def create_access_token(user: User, now: datetime | None = None) -> str:
    now = now or utcnow()
    payload = {"sub": str(user.id), "iat": int(now.timestamp()), "exp": int((now + ACCESS_TTL).timestamp())}
    return jwt.encode(payload, get_settings().secret_key, algorithm="HS256")


def decode_access_token(token: str) -> str:
    try:
        payload = jwt.decode(token, get_settings().secret_key, algorithms=["HS256"])
    except jwt.PyJWTError as exc:
        raise AuthError("Invalid or expired token") from exc
    return str(payload["sub"])


def _hash_refresh(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def issue_refresh_token(db: DbSession, user: User, device_label: str | None = None) -> str:
    token = secrets.token_urlsafe(48)
    db.add(
        Session(
            user_id=user.id,
            refresh_token_hash=_hash_refresh(token),
            expires_at=utcnow() + REFRESH_TTL,
            device_label=device_label,
        )
    )
    db.flush()
    return token


def revoke_user_sessions(db: DbSession, user: User) -> None:
    db.execute(
        update(Session)
        .where(Session.user_id == user.id, Session.revoked_at.is_(None))
        .values(revoked_at=utcnow())
    )


def rotate_refresh_token(db: DbSession, token: str) -> tuple[User, str]:
    session = db.scalar(select(Session).where(Session.refresh_token_hash == _hash_refresh(token)))
    if session is None:
        raise AuthError("Invalid refresh token")
    user = db.get(User, session.user_id)
    if session.revoked_at is not None:
        # A rotated token was presented again: treat as theft and end every session of the user.
        if user is not None:
            revoke_user_sessions(db, user)
            db.commit()
        raise AuthError("Refresh token already used")
    if session.expires_at <= utcnow() or user is None or not user.is_active:
        raise AuthError("Invalid refresh token")
    session.revoked_at = utcnow()
    return user, issue_refresh_token(db, user, session.device_label)


def revoke_refresh_token(db: DbSession, token: str) -> None:
    session = db.scalar(select(Session).where(Session.refresh_token_hash == _hash_refresh(token)))
    if session is not None and session.revoked_at is None:
        session.revoked_at = utcnow()


def authenticate(db: DbSession, email: str, password: str) -> User:
    user = db.scalar(select(User).where(User.email == email.strip().lower()))
    if user is None:
        # Spend comparable time to avoid revealing which emails exist.
        verify_password(_hasher.hash("dummy-password"), password)
        raise AuthError("Invalid credentials")
    if not verify_password(user.password_hash, password) or not user.is_active:
        raise AuthError("Invalid credentials")
    return user


def bootstrap_admin(db: DbSession) -> User | None:
    """Create the first admin from the environment when no user exists."""
    settings = get_settings()
    if db.scalar(select(User.id).limit(1)) is not None:
        return None
    if not settings.first_admin_email or not settings.first_admin_password:
        return None
    user = User(
        email=settings.first_admin_email.strip().lower(),
        password_hash=hash_password(settings.first_admin_password),
        role=ROLE_ADMIN,
        is_active=True,
        must_change_password=True,
    )
    db.add(user)
    db.flush()
    return user


class LoginRateLimiter:
    """Allows ``limit`` failures per key in ``window`` seconds (in-memory, per process)."""

    def __init__(self, limit: int = 5, window: int = 15 * 60) -> None:
        self.limit = limit
        self.window = window
        self._failures: dict[str, list[float]] = {}
        self._lock = threading.Lock()

    def _prune(self, key: str, now: float) -> list[float]:
        events = [t for t in self._failures.get(key, []) if now - t < self.window]
        self._failures[key] = events
        return events

    def blocked(self, *keys: str) -> bool:
        now = time.monotonic()
        with self._lock:
            return any(len(self._prune(k, now)) >= self.limit for k in keys)

    def record_failure(self, *keys: str) -> None:
        now = time.monotonic()
        with self._lock:
            for k in keys:
                self._prune(k, now).append(now)

    def reset(self, *keys: str) -> None:
        with self._lock:
            for k in keys:
                self._failures.pop(k, None)

    def clear(self) -> None:
        with self._lock:
            self._failures.clear()


login_limiter = LoginRateLimiter()
