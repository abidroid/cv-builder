"""Password hashing (argon2), JWT access tokens and the rate limiter.

Pure helpers without database access. The auth service uses the first two at
signup and login and for every request that carries a token; the routes use the
limiter.
"""

from datetime import UTC, datetime, timedelta

import jwt
from pwdlib import PasswordHash
from slowapi import Limiter
from slowapi.util import get_remote_address
from starlette.requests import Request

from app.config import settings
from app.exceptions import InvalidCredentialsError

# argon2id with pwdlib's current defaults. It is slow and needs much memory on
# purpose: guessing passwords from a stolen hash becomes expensive.
_password_hasher = PasswordHash.recommended()


def hash_password(password: str) -> str:
    """Hash a password for storage.

    Args:
        password: What the user typed.

    Returns:
        A hash that contains its own random salt, so equal passwords differ.
    """
    return _password_hasher.hash(password)


def verify_password(password: str, hashed_password: str) -> bool:
    """Check a typed password against a stored hash.

    Args:
        password: What the user typed.
        hashed_password: The stored hash.

    Returns:
        True if they match.
    """
    return _password_hasher.verify(password, hashed_password)


def create_access_token(subject: str, lifetime: timedelta | None = None) -> str:
    """Create a signed token that says who the user is.

    Args:
        subject: The user's id. A token can be read by anyone who holds it (it is
            signed, not encrypted), so nothing private goes in.
        lifetime: Defaults to the setting; tests pass a negative one.

    Returns:
        The token to send as ``Authorization: Bearer <token>``.
    """
    now = datetime.now(UTC)
    expires = now + (lifetime or timedelta(minutes=settings.jwt_expire_minutes))
    return jwt.encode(
        {"sub": subject, "iat": now, "exp": expires},
        settings.jwt_secret.get_secret_value(),
        algorithm=settings.jwt_algorithm,
    )


def decode_access_token(token: str) -> str:
    """Check a token's signature and expiry.

    Args:
        token: The raw token from the request.

    Returns:
        The user id it was issued for.

    Raises:
        InvalidCredentialsError: If it was changed, signed with another key,
            expired or incomplete (401).
    """
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret.get_secret_value(),
            # A fixed list: otherwise a token could choose "no signature" itself.
            algorithms=[settings.jwt_algorithm],
            options={"require": ["exp", "sub"]},
        )
    except jwt.PyJWTError:
        # The same answer for every cause: details would only help an attacker.
        raise InvalidCredentialsError() from None
    return payload["sub"]


def client_ip(request: Request) -> str:
    """Find the visitor's address, for limits on public routes.

    On Render every request arrives through Cloudflare, so the direct sender is
    always a proxy and all users would share one limit. Cloudflare writes the real
    address into this header itself. ``X-Forwarded-For`` is not used: Render keeps
    whatever a client puts there, so it can be forged.

    Args:
        request: The incoming request.

    Returns:
        The address.
    """
    if settings.app_env == "production":
        forwarded = request.headers.get("cf-connecting-ip")
        if forwarded:
            return forwarded
    return get_remote_address(request)


def user_or_ip(request: Request) -> str:
    """Count per account, so users behind one office address do not share a limit.

    Args:
        request: The incoming request.

    Returns:
        The user id that `app.deps.get_current_user` stored, or the address.
    """
    return getattr(request.state, "user_id", None) or client_ip(request)


# The counters live in memory. That is enough for our single API process; several
# processes would need a shared store such as Redis.
limiter = Limiter(key_func=client_ip)
