from __future__ import annotations

import hashlib
import re
import secrets
import threading
from dataclasses import dataclass

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

from app.core.config import Settings

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _normalize_email(email: str) -> str:
    normalized = email.strip().lower()
    if len(normalized) > 320 or not _EMAIL_RE.match(normalized):
        raise ValueError("A valid email address is required")
    return normalized


def normalize_email(email: str) -> str:
    return _normalize_email(email)


def build_password_hasher(settings: Settings) -> PasswordHasher:
    return PasswordHasher(
        time_cost=settings.argon2_time_cost,
        memory_cost=settings.argon2_memory_cost,
        parallelism=settings.argon2_parallelism,
        hash_len=settings.argon2_hash_len,
        salt_len=settings.argon2_salt_len,
    )


def validate_password_policy(password: str, settings: Settings) -> None:
    if not isinstance(password, str):
        raise ValueError("Password must be a string")
    if len(password) < settings.password_min_length:
        raise ValueError(
            f"Password must be at least {settings.password_min_length} characters long"
        )
    if len(password) > settings.password_max_length:
        raise ValueError(
            f"Password must be at most {settings.password_max_length} characters long"
        )


@dataclass(frozen=True)
class PasswordCheck:
    valid: bool
    needs_rehash: bool = False


def hash_password(password: str, settings: Settings) -> str:
    hasher = build_password_hasher(settings)
    return hasher.hash(password)


def verify_password(
    password: str, password_hash: str, settings: Settings
) -> PasswordCheck:
    hasher = build_password_hasher(settings)
    try:
        hasher.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return PasswordCheck(valid=False)
    return PasswordCheck(
        valid=True, needs_rehash=hasher.check_needs_rehash(password_hash)
    )


def generate_token(nbytes: int = 32) -> str:
    """Opaque cryptographically random token (>= 256 bits by default)."""
    return secrets.token_urlsafe(nbytes)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def constant_time_equals(a: str, b: str) -> bool:
    return secrets.compare_digest(a.encode("utf-8"), b.encode("utf-8"))


class LoginThrottle:
    """Simple in-process failed-login throttle for local/single-process mode."""

    def __init__(self) -> None:
        self._failures: dict[str, list[float]] = {}
        self._locked_until: dict[str, float] = {}

    def is_locked(self, key: str, now: float) -> bool:
        return self._locked_until.get(key, 0.0) > now

    def register_failure(
        self,
        key: str,
        now: float,
        max_attempts: int,
        window_seconds: int,
        lockout_seconds: int,
    ) -> None:
        cutoff = now - window_seconds
        attempts = [t for t in self._failures.get(key, []) if t > cutoff]
        attempts.append(now)
        self._failures[key] = attempts
        if len(attempts) >= max_attempts:
            self._locked_until[key] = now + lockout_seconds
            self._failures[key] = []

    def reset(self, key: str) -> None:
        self._failures.pop(key, None)
        self._locked_until.pop(key, None)

    def retry_after(self, key: str, now: float) -> int:
        remaining = self._locked_until.get(key, 0.0) - now
        return max(int(remaining) + 1, 0) if remaining > 0 else 0

    def clear(self) -> None:
        self._failures.clear()
        self._locked_until.clear()


class SlidingWindowThrottle:
    """In-process per-key sliding-window request throttle (local mode)."""

    def __init__(self, max_requests: int, window_seconds: int) -> None:
        self._max_requests = max_requests
        self._window_seconds = window_seconds
        self._hits: dict[str, list[float]] = {}
        self._lock = threading.Lock()

    def check(self, key: str, now: float) -> int | None:
        """Record a request; return Retry-After seconds when limited."""
        with self._lock:
            cutoff = now - self._window_seconds
            hits = [t for t in self._hits.get(key, []) if t > cutoff]
            if len(hits) >= self._max_requests:
                self._hits[key] = hits
                retry_after = int(hits[0] + self._window_seconds - now) + 1
                return max(retry_after, 1)
            hits.append(now)
            self._hits[key] = hits
            if len(self._hits) > 1024:
                stale = [
                    stored_key
                    for stored_key, stored_hits in self._hits.items()
                    if not any(t > cutoff for t in stored_hits)
                ]
                for stored_key in stale:
                    self._hits.pop(stored_key, None)
            return None

    def clear(self) -> None:
        with self._lock:
            self._hits.clear()
