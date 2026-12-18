import logging

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.dependencies import auth_rate_limit, authentication_error
from app.core.security import (
    DUMMY_PASSWORD_HASH,
    ExpiredTokenError,
    TokenError,
    decode_token,
    verify_password,
)
from app.db import get_db
from app.models import User
from app.schemas.user import (
    LoginRequest,
    RefreshTokenRequest,
    TokenResponse,
    UserRegister,
    UserResponse,
)
from app.services.auth_tokens import (
    RefreshTokenError,
    TokenPersistenceError,
    issue_token_pair,
    rotate_refresh_token,
)
from app.services.users import (
    DuplicateEmailError,
    UserProvisioningError,
    create_user,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/auth", tags=["auth"])


def _issue_tokens(db: Session, user: User, request: Request) -> TokenResponse:
    settings = request.app.state.settings
    try:
        access_token, refresh_token = issue_token_pair(db, user, settings)
    except TokenPersistenceError:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database transaction failed",
        ) from None
    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
    )


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new patient user",
    dependencies=[Depends(auth_rate_limit("register"))],
)
def register_user(
    payload: UserRegister,
    db: Session = Depends(get_db),
) -> User:
    try:
        return create_user(
            db,
            email=payload.email,
            full_name=payload.full_name,
            password=payload.password,
            role="patient",
        )
    except DuplicateEmailError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email already registered",
        ) from None
    except UserProvisioningError:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database transaction failed",
        ) from None


@router.post(
    "/login",
    response_model=TokenResponse,
    summary="Login and obtain access and refresh tokens",
    dependencies=[Depends(auth_rate_limit("login"))],
)
def login_user(
    payload: LoginRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> TokenResponse:
    try:
        user = db.scalar(select(User).where(User.email == payload.email))
    except SQLAlchemyError as exc:
        db.rollback()
        logger.error(
            "Database error while logging in: %s",
            type(exc).__name__,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database query failed",
        ) from None

    if user is None:
        verify_password(payload.password, DUMMY_PASSWORD_HASH)
        raise authentication_error("Invalid email or password")

    if not verify_password(payload.password, user.hashed_password):
        raise authentication_error("Invalid email or password")

    return _issue_tokens(db, user, request)


@router.post(
    "/refresh",
    response_model=TokenResponse,
    summary="Refresh access and refresh tokens",
)
def refresh_tokens(
    payload: RefreshTokenRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> TokenResponse:
    settings = request.app.state.settings
    try:
        decoded = decode_token(payload.refresh_token, "refresh", settings)
    except ExpiredTokenError:
        raise authentication_error("Token has expired") from None
    except TokenError:
        raise authentication_error() from None

    try:
        _, access_token, refresh_token = rotate_refresh_token(
            db,
            decoded,
            settings,
        )
    except RefreshTokenError:
        raise authentication_error() from None
    except TokenPersistenceError:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database transaction failed",
        ) from None

    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
    )
