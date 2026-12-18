import logging

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.security import ExpiredTokenError, TokenError, decode_token
from app.db import get_db
from app.models import User

logger = logging.getLogger(__name__)

bearer_scheme = HTTPBearer(auto_error=False)


def authentication_error(detail: str = "Could not validate credentials") -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )


def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise authentication_error("Not authenticated")

    token = credentials.credentials
    if not token:
        raise authentication_error("Not authenticated")

    settings = request.app.state.settings
    try:
        payload = decode_token(token, "access", settings)
    except ExpiredTokenError:
        raise authentication_error("Token has expired") from None
    except TokenError:
        raise authentication_error() from None

    try:
        user = db.get(User, payload["user_id"])
    except SQLAlchemyError as exc:
        db.rollback()
        logger.error(
            "Database error while loading authenticated user: %s",
            type(exc).__name__,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database query failed",
        ) from None

    if user is None:
        raise authentication_error()
    return user


def auth_rate_limit(scope: str):
    def rate_limit_dependency(request: Request) -> None:
        limiter = request.app.state.auth_rate_limiter
        client_host = request.client.host if request.client else "unknown"
        retry_after = limiter.allow(f"{scope}:{client_host}")
        if retry_after is not None:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many requests",
                headers={"Retry-After": str(retry_after)},
            )

    return rate_limit_dependency


def require_roles(*allowed_roles: str):
    def role_dependency(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient permissions",
            )
        return current_user

    return role_dependency
