import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Literal

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from app.core.config import Settings

TokenType = Literal["access", "refresh"]

_password_hasher = PasswordHasher()
DUMMY_PASSWORD_HASH = _password_hasher.hash("dummy-password-for-timing-protection")


class TokenError(Exception):
    """Base exception for invalid authentication tokens."""


class ExpiredTokenError(TokenError):
    """Raised when a JWT has expired."""


def hash_password(password: str) -> str:
    """Hash a password using Argon2id."""
    return _password_hasher.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a plaintext password against an Argon2 hash."""
    try:
        return _password_hasher.verify(hashed_password, plain_password)
    except (VerificationError, InvalidHashError):
        return False


def _create_token(
    user_id: int,
    role: str,
    token_type: TokenType,
    settings: Settings,
    expires_delta: timedelta,
    jti: str | None = None,
) -> str:
    now = datetime.now(timezone.utc)
    payload: dict[str, Any] = {
        "sub": str(user_id),
        "role": role,
        "type": token_type,
        "iat": now,
        "exp": now + expires_delta,
    }
    if jti is not None:
        payload["jti"] = jti
    return jwt.encode(
        payload,
        settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
    )


def create_access_token(
    user_id: int,
    role: str,
    settings: Settings,
    expires_delta: timedelta | None = None,
) -> str:
    if expires_delta is None:
        expires_delta = timedelta(minutes=settings.access_token_expire_minutes)
    return _create_token(user_id, role, "access", settings, expires_delta)


def create_refresh_token(
    user_id: int,
    role: str,
    settings: Settings,
    expires_delta: timedelta | None = None,
    jti: str | None = None,
) -> str:
    if expires_delta is None:
        expires_delta = timedelta(days=settings.refresh_token_expire_days)
    return _create_token(
        user_id,
        role,
        "refresh",
        settings,
        expires_delta,
        jti=jti or uuid.uuid4().hex,
    )


def decode_token(
    token: str,
    expected_type: TokenType,
    settings: Settings,
) -> dict[str, Any]:
    """Decode and validate a JWT, returning its payload with a numeric user_id."""
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
            options={"require": ["exp", "iat", "sub", "type"]},
        )
    except jwt.ExpiredSignatureError:
        raise ExpiredTokenError("Token has expired") from None
    except jwt.InvalidTokenError:
        raise TokenError("Could not validate credentials") from None

    if payload.get("type") != expected_type:
        raise TokenError("Could not validate credentials")
    if expected_type == "refresh":
        jti = payload.get("jti")
        if not isinstance(jti, str) or not jti:
            raise TokenError("Could not validate credentials")

    subject = payload.get("sub")
    if not isinstance(subject, str):
        raise TokenError("Could not validate credentials")
    try:
        payload["user_id"] = int(subject)
    except ValueError:
        raise TokenError("Could not validate credentials") from None
    return payload
