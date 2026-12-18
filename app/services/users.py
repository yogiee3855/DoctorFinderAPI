import logging
from threading import Lock

from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.models import User

logger = logging.getLogger(__name__)

_VALID_ROLES = frozenset({"patient", "doctor", "admin"})
_bootstrap_lock = Lock()


class DuplicateEmailError(Exception):
    """Raised when a user with the email already exists."""


class FirstAdminExistsError(Exception):
    """Raised when CLI initial-admin bootstrap is attempted after an admin exists."""


class UserProvisioningError(Exception):
    """Raised when a user cannot be persisted."""


def create_user(
    db: Session,
    *,
    email: str,
    full_name: str,
    password: str,
    role: str,
) -> User:
    """Create a user account with a securely hashed password."""
    if role not in _VALID_ROLES:
        raise ValueError(f"Unsupported user role: {role}")

    existing_user = db.scalar(select(User).where(User.email == email))
    if existing_user is not None:
        raise DuplicateEmailError("Email already registered")

    user = User(
        email=email,
        full_name=full_name,
        hashed_password=hash_password(password),
        role=role,
    )
    db.add(user)
    try:
        db.commit()
        db.refresh(user)
    except IntegrityError:
        db.rollback()
        raise DuplicateEmailError("Email already registered") from None
    except SQLAlchemyError as exc:
        db.rollback()
        logger.error(
            "Database error while provisioning user: %s",
            type(exc).__name__,
        )
        raise UserProvisioningError("Database transaction failed") from None

    return user


def create_initial_admin(
    db: Session,
    *,
    email: str,
    full_name: str,
    password: str,
) -> User:
    """Create the first admin account atomically; reject if any admin exists."""
    with _bootstrap_lock:
        if db.in_transaction():
            raise UserProvisioningError(
                "Initial admin bootstrap requires a fresh database session"
            )

        try:
            if db.get_bind().dialect.name == "sqlite":
                db.execute(text("BEGIN IMMEDIATE"))

            existing_admin_id = db.scalar(
                select(User.id).where(User.role == "admin").limit(1)
            )
            if existing_admin_id is not None:
                db.rollback()
                raise FirstAdminExistsError("An admin account already exists")

            existing_email_id = db.scalar(
                select(User.id).where(User.email == email).limit(1)
            )
            if existing_email_id is not None:
                db.rollback()
                raise DuplicateEmailError("Email already registered")

            user = User(
                email=email,
                full_name=full_name,
                hashed_password=hash_password(password),
                role="admin",
            )
            db.add(user)
            db.commit()
            db.refresh(user)
            return user
        except (FirstAdminExistsError, DuplicateEmailError):
            raise
        except IntegrityError:
            db.rollback()
            raise DuplicateEmailError("Email already registered") from None
        except SQLAlchemyError as exc:
            db.rollback()
            logger.error(
                "Database error while bootstrapping initial admin: %s",
                type(exc).__name__,
            )
            raise UserProvisioningError("Database transaction failed") from None
