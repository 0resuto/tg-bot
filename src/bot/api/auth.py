"""HTTP Basic Auth helpers for the web dashboard."""

from __future__ import annotations

import base64
import binascii
import secrets

import bcrypt

from bot.config import Settings

_BASIC_SCHEME = "basic"


def hash_password(password: str) -> str:
    """Hash a plaintext password with bcrypt.

    Raises ValueError when the password exceeds bcrypt's 72-byte limit.
    """
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    """Check a plaintext password against a bcrypt hash.

    Accepts ``$2a$``, ``$2b$`` and ``$2y$`` prefixes by normalizing ``$2y$`` to
    ``$2b$`` before verification. Empty or malformed hashes return False.
    """
    candidate = password_hash.strip()
    if not candidate:
        return False
    if candidate.startswith("$2y$"):
        candidate = "$2b$" + candidate[4:]
    try:
        return bcrypt.checkpw(password.encode("utf-8"), candidate.encode("utf-8"))
    except (TypeError, ValueError):
        return False


def is_dashboard_auth_configured(settings: Settings) -> bool:
    """Return True when a dashboard password hash or plaintext password is set."""
    return bool(settings.dashboard_password_hash.strip() or settings.dashboard_password)


def check_basic_auth(authorization: str | None, settings: Settings) -> bool:
    """Validate an HTTP Basic Authorization header against dashboard settings.

    Returns True when authentication is not configured, so callers can keep the
    dashboard open for local development. The password hash takes precedence
    over the plaintext fallback when both are set.
    """
    if not is_dashboard_auth_configured(settings):
        return True
    if not authorization:
        return False

    scheme, _, encoded = authorization.partition(" ")
    if scheme.lower() != _BASIC_SCHEME:
        return False
    token = encoded.strip()
    if not token:
        return False

    try:
        decoded = base64.b64decode(token, validate=True).decode("utf-8")
    except (binascii.Error, UnicodeDecodeError, ValueError):
        return False

    username, separator, password = decoded.partition(":")
    if not separator:
        return False
    if not secrets.compare_digest(
        username.encode("utf-8"), settings.dashboard_username.encode("utf-8")
    ):
        return False

    password_hash = settings.dashboard_password_hash.strip()
    if password_hash:
        return verify_password(password, password_hash)
    return secrets.compare_digest(
        password.encode("utf-8"), settings.dashboard_password.encode("utf-8")
    )
