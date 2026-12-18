import argparse
import getpass
import sys
from collections.abc import Sequence

from pydantic import ValidationError

from app.core.config import Settings
from app.db import (
    create_database_engine,
    create_session_factory,
    dispose_engine,
    init_db,
)
from app.schemas.user import AdminUserCreate, UserResponse
from app.services.users import (
    DuplicateEmailError,
    FirstAdminExistsError,
    UserProvisioningError,
    create_initial_admin,
    create_user,
)


def provision_user_from_cli(
    *,
    email: str,
    full_name: str,
    password: str,
    role: str,
    settings: Settings | None = None,
) -> UserResponse:
    """Create a user through controlled provisioning and return safe user data."""
    payload = AdminUserCreate(
        email=email,
        full_name=full_name,
        password=password,
        role=role,
    )
    runtime_settings = settings or Settings()
    engine = create_database_engine(runtime_settings.database_url)
    try:
        init_db(engine)
        session_factory = create_session_factory(engine)
        with session_factory() as session:
            if payload.role == "admin":
                user = create_initial_admin(
                    session,
                    email=payload.email,
                    full_name=payload.full_name,
                    password=payload.password,
                )
            else:
                user = create_user(
                    session,
                    email=payload.email,
                    full_name=payload.full_name,
                    password=payload.password,
                    role=payload.role,
                )
            return UserResponse.model_validate(user)
    finally:
        dispose_engine(engine)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Doctor Finder API management commands")
    subparsers = parser.add_subparsers(dest="command", required=True)

    create_parser = subparsers.add_parser(
        "create-user",
        help="Provision a patient, doctor, or admin account",
    )
    create_parser.add_argument("--email", required=True)
    create_parser.add_argument("--full-name", required=True)
    create_parser.add_argument(
        "--role",
        choices=("patient", "doctor", "admin"),
        required=True,
    )
    create_parser.add_argument(
        "--password-stdin",
        action="store_true",
        help="Read the password from stdin instead of an interactive prompt",
    )
    return parser


def _read_password(use_stdin: bool) -> str:
    if use_stdin:
        return sys.stdin.readline().rstrip("\r\n")
    return getpass.getpass("Password: ")


def main(argv: Sequence[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)

    if args.command == "create-user":
        password = _read_password(args.password_stdin)
        try:
            user = provision_user_from_cli(
                email=args.email,
                full_name=args.full_name,
                password=password,
                role=args.role,
            )
        except ValidationError:
            print("Error: invalid user details or password", file=sys.stderr)
            return 1
        except FirstAdminExistsError:
            print(
                "Error: an admin account already exists; CLI admin bootstrap "
                "is only allowed for the first admin",
                file=sys.stderr,
            )
            return 1
        except DuplicateEmailError:
            print("Error: email already registered", file=sys.stderr)
            return 1
        except UserProvisioningError:
            print("Error: database transaction failed", file=sys.stderr)
            return 1

        print(f"Created {user.role} user {user.email} (id={user.id})")
        return 0

    parser.error("Unknown command")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
