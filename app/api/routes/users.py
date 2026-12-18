import logging

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user, require_roles
from app.db import get_db
from app.models import User
from app.schemas.user import AdminUserCreate, UserResponse, UserUpdate
from app.services.users import (
    DuplicateEmailError,
    UserProvisioningError,
    create_user,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/users", tags=["users"])
auth_profile_router = APIRouter(prefix="/auth", tags=["users"])


def _update_current_user(
    payload: UserUpdate,
    current_user: User,
    db: Session,
) -> User:
    updates = payload.model_dump(exclude_unset=True)

    new_email = updates.get("email")
    if new_email is not None and new_email != current_user.email:
        existing = db.scalar(
            select(User).where(
                User.email == new_email,
                User.id != current_user.id,
            )
        )
        if existing is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Email already registered",
            )

    for field_name, value in updates.items():
        setattr(current_user, field_name, value)

    try:
        db.commit()
        db.refresh(current_user)
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email already registered",
        ) from None
    except SQLAlchemyError as exc:
        db.rollback()
        logger.error(
            "Database error while updating user profile: %s",
            type(exc).__name__,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database transaction failed",
        ) from None

    return current_user


@router.get(
    "/me",
    response_model=UserResponse,
    summary="Get current user profile",
)
@auth_profile_router.get(
    "/me",
    response_model=UserResponse,
    summary="Get current user profile",
)
def get_my_profile(
    current_user: User = Depends(get_current_user),
) -> User:
    return current_user


@router.put(
    "/me",
    response_model=UserResponse,
    summary="Update current user profile",
)
@auth_profile_router.put(
    "/me",
    response_model=UserResponse,
    summary="Update current user profile",
)
def update_my_profile(
    payload: UserUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> User:
    return _update_current_user(payload, current_user, db)


@router.patch(
    "/me",
    response_model=UserResponse,
    summary="Partially update current user profile",
)
@auth_profile_router.patch(
    "/me",
    response_model=UserResponse,
    summary="Partially update current user profile",
)
def patch_my_profile(
    payload: UserUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> User:
    return _update_current_user(payload, current_user, db)


@router.post(
    "",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Provision a user account (admin only)",
    dependencies=[Depends(require_roles("admin"))],
)
def provision_user(
    payload: AdminUserCreate,
    db: Session = Depends(get_db),
) -> User:
    try:
        return create_user(
            db,
            email=payload.email,
            full_name=payload.full_name,
            password=payload.password,
            role=payload.role,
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


@router.get(
    "",
    response_model=list[UserResponse],
    summary="List all users (admin only)",
    dependencies=[Depends(require_roles("admin"))],
)
def list_users(db: Session = Depends(get_db)) -> list[User]:
    try:
        return list(db.scalars(select(User).order_by(User.id)).all())
    except SQLAlchemyError as exc:
        db.rollback()
        logger.error(
            "Database error while listing users: %s",
            type(exc).__name__,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database query failed",
        ) from None


@router.get(
    "/{user_id}",
    response_model=UserResponse,
    summary="Get a user by ID (admin only)",
    dependencies=[Depends(require_roles("admin"))],
)
def get_user_by_id(user_id: int, db: Session = Depends(get_db)) -> User:
    try:
        user = db.get(User, user_id)
    except SQLAlchemyError as exc:
        db.rollback()
        logger.error(
            "Database error while fetching user %s: %s",
            user_id,
            type(exc).__name__,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database query failed",
        ) from None

    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )
    return user
