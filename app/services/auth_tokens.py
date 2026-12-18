import logging
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.security import create_access_token, create_refresh_token
from app.models import RefreshToken, User

logger = logging.getLogger(__name__)


class RefreshTokenError(Exception):
    """Raised when a refresh token is unknown, revoked, or no longer valid."""


class TokenPersistenceError(Exception):
    """Raised when refresh-token state cannot be persisted safely."""


def _utcnow_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _normalized_utc_naive(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value
    return value.astimezone(timezone.utc).replace(tzinfo=None)


def issue_token_pair(
    db: Session,
    user: User,
    settings: Settings,
) -> tuple[str, str]:
    """Issue an access token and a tracked refresh token for a user."""
    jti = uuid.uuid4().hex
    access_token = create_access_token(user.id, user.role, settings)
    refresh_token = create_refresh_token(
        user.id,
        user.role,
        settings,
        jti=jti,
    )
    db.add(
        RefreshToken(
            jti=jti,
            user_id=user.id,
            expires_at=_utcnow_naive()
            + timedelta(days=settings.refresh_token_expire_days),
        )
    )
    try:
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        logger.error(
            "Database error while issuing authentication tokens: %s",
            type(exc).__name__,
        )
        raise TokenPersistenceError("Database transaction failed") from None

    return access_token, refresh_token


def rotate_refresh_token(
    db: Session,
    decoded_payload: dict,
    settings: Settings,
) -> tuple[User, str, str]:
    """Atomically revoke an existing refresh token and issue a replacement pair."""
    jti = decoded_payload["jti"]
    user_id = decoded_payload["user_id"]

    try:
        token_record = db.scalar(
            select(RefreshToken).where(RefreshToken.jti == jti)
        )
    except SQLAlchemyError as exc:
        db.rollback()
        logger.error(
            "Database error while loading refresh token: %s",
            type(exc).__name__,
        )
        raise TokenPersistenceError("Database query failed") from None

    if token_record is None or token_record.user_id != user_id:
        raise RefreshTokenError("Could not validate credentials")

    now = _utcnow_naive()
    if (
        token_record.revoked_at is not None
        or _normalized_utc_naive(token_record.expires_at) <= now
    ):
        raise RefreshTokenError("Could not validate credentials")

    try:
        user = db.get(User, user_id)
    except SQLAlchemyError as exc:
        db.rollback()
        logger.error(
            "Database error while loading refresh token user: %s",
            type(exc).__name__,
        )
        raise TokenPersistenceError("Database query failed") from None

    if user is None:
        raise RefreshTokenError("Could not validate credentials")

    try:
        result = db.execute(
            update(RefreshToken)
            .where(
                RefreshToken.jti == jti,
                RefreshToken.revoked_at.is_(None),
            )
            .values(revoked_at=now)
        )
    except SQLAlchemyError as exc:
        db.rollback()
        logger.error(
            "Database error while revoking refresh token: %s",
            type(exc).__name__,
        )
        raise TokenPersistenceError("Database transaction failed") from None

    if result.rowcount != 1:
        db.rollback()
        raise RefreshTokenError("Could not validate credentials")

    new_jti = uuid.uuid4().hex
    access_token = create_access_token(user.id, user.role, settings)
    refresh_token = create_refresh_token(
        user.id,
        user.role,
        settings,
        jti=new_jti,
    )
    db.add(
        RefreshToken(
            jti=new_jti,
            user_id=user.id,
            expires_at=now + timedelta(days=settings.refresh_token_expire_days),
        )
    )
    try:
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        logger.error(
            "Database error while rotating refresh token: %s",
            type(exc).__name__,
        )
        raise TokenPersistenceError("Database transaction failed") from None

    return user, access_token, refresh_token
