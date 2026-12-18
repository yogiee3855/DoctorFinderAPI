import logging
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import jwt as pyjwt
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app import cli
from app.core.config import Settings
from app.core.rate_limit import InMemoryRateLimiter
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_password,
)
from app.db import (
    create_database_engine,
    create_session_factory,
    init_db,
)
from app.main import create_app
from app.models import RefreshToken, User
from app.services.users import (
    FirstAdminExistsError,
    create_initial_admin,
    create_user,
)

PASSWORD = "StrongPass123!"
USER_PAYLOAD = {
    "email": "Patient@Example.com",
    "full_name": "Patient User",
    "password": PASSWORD,
    "role": "patient",
}


def register_user(client: TestClient, **overrides):
    payload = {**USER_PAYLOAD, **overrides}
    return client.post("/auth/register", json=payload)


def login_user(
    client: TestClient,
    email: str = "patient@example.com",
    password: str = PASSWORD,
):
    return client.post("/auth/login", json={"email": email, "password": password})


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_password_hashing_uses_argon2_and_random_salts():
    first_hash = hash_password(PASSWORD)
    second_hash = hash_password(PASSWORD)

    assert first_hash.startswith("$argon2id$")
    assert first_hash != PASSWORD
    assert first_hash != second_hash
    assert verify_password(PASSWORD, first_hash) is True
    assert verify_password(PASSWORD, second_hash) is True
    assert verify_password("WrongPassword!", first_hash) is False
    assert verify_password(PASSWORD, "not-a-valid-hash") is False


def test_jwt_secret_is_masked_in_settings_diagnostics():
    secret = "super-secret-jwt-signing-value-0123456789abcdef"
    settings = Settings(_env_file=None, jwt_secret_key=secret)

    assert settings.jwt_secret_key == secret
    assert secret not in str(settings.model_dump())
    assert secret not in settings.model_dump_json()
    assert secret not in repr(settings)
    assert secret not in str(settings)
    assert secret not in str(dict(settings))
    assert settings.model_dump()["jwt_secret_key"] == "***"


def test_jwt_secret_is_read_from_environment_and_masked(monkeypatch):
    secret = "environment-jwt-secret-value-0123456789abcdef"
    monkeypatch.setenv("JWT_SECRET_KEY", secret)
    settings = Settings(_env_file=None)

    assert settings.jwt_secret_key == secret
    assert secret not in settings.model_dump_json()
    assert secret not in repr(settings)
    assert secret not in str(dict(settings))


def test_empty_jwt_secret_is_rejected(monkeypatch):
    monkeypatch.setenv("JWT_SECRET_KEY", "   ")

    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_default_development_and_testing_jwt_configuration(monkeypatch):
    monkeypatch.delenv("JWT_SECRET_KEY", raising=False)
    monkeypatch.delenv("ENVIRONMENT", raising=False)

    default_settings = Settings(_env_file=None)
    assert default_settings.environment == "development"
    assert len(default_settings.jwt_secret_key.encode("utf-8")) >= 32

    for environment in ("development", "testing"):
        settings = Settings(_env_file=None, environment=environment)
        assert settings.environment == environment
        assert len(settings.jwt_secret_key.encode("utf-8")) >= 32


@pytest.mark.parametrize(
    "secret",
    [
        pytest.param("a" * 31, id="too-short"),
        pytest.param("replace-with-a-secure-random-secret", id="example-placeholder"),
        pytest.param("change-me-in-production", id="change-me-placeholder"),
        pytest.param("your-secret-key", id="your-secret-placeholder"),
        pytest.param("secret", id="short-placeholder"),
    ],
)
@pytest.mark.parametrize("environment", ["development", "testing", "staging", "production"])
def test_weak_or_placeholder_jwt_secrets_are_rejected(
    environment, secret
):
    with pytest.raises(ValidationError):
        Settings(_env_file=None, environment=environment, jwt_secret_key=secret)


@pytest.mark.parametrize("environment", ["staging", "production"])
def test_explicit_jwt_secret_is_required_outside_development_and_testing(
    monkeypatch, environment
):
    monkeypatch.delenv("JWT_SECRET_KEY", raising=False)
    monkeypatch.setenv("ENVIRONMENT", environment)

    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_explicit_strong_jwt_secret_accepted_outside_development(monkeypatch):
    secret = "p" * 48
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("JWT_SECRET_KEY", secret)

    settings = Settings(_env_file=None)

    assert settings.environment == "production"
    assert settings.jwt_secret_key == secret


def test_create_app_fails_startup_for_invalid_production_jwt_configuration(
    database_url: str,
):
    settings = Settings(
        _env_file=None,
        database_url=database_url,
        environment="production",
        jwt_secret_key="s" * 40,
    )
    settings.jwt_secret_key = "short"

    with pytest.raises(RuntimeError, match="Invalid JWT configuration"):
        create_app(settings)


def test_validation_errors_are_sanitized_and_never_echo_passwords(client: TestClient):
    secret_password = "S3cr"
    response = client.post(
        "/auth/register",
        json={
            "email": "victim@example.com",
            "full_name": "Victim",
            "password": secret_password,
        },
    )

    assert response.status_code == 422
    body = response.json()
    assert secret_password not in response.text
    assert "input" not in response.text
    for detail in body["error"]["details"]:
        assert set(detail) <= {"type", "loc", "msg"}

    long_password = "P" * 129
    login_response = client.post(
        "/auth/login",
        json={"email": "victim@example.com", "password": long_password},
    )
    assert login_response.status_code == 422
    assert long_password not in login_response.text
    assert "input" not in login_response.text

    extra_response = client.post(
        "/auth/register",
        json={
            "email": "victim2@example.com",
            "full_name": "Victim",
            "password": "StrongPass123!",
            "extra_secret": "private-extra-value",
        },
    )
    assert extra_response.status_code == 422
    assert "private-extra-value" not in extra_response.text


def test_passwords_are_not_written_to_logs(client: TestClient):
    secret_password = "LeakyPassword123!"

    class RecordingHandler(logging.Handler):
        def __init__(self) -> None:
            super().__init__()
            self.messages: list[str] = []

        def emit(self, record: logging.LogRecord) -> None:
            self.messages.append(record.getMessage())

    handler = RecordingHandler()
    root_logger = logging.getLogger()
    root_logger.addHandler(handler)
    try:
        client.post(
            "/auth/register",
            json={
                "email": "log@example.com",
                "full_name": "Log User",
                "password": "S3cr",
            },
        )
        client.post(
            "/auth/login",
            json={"email": "log@example.com", "password": secret_password},
        )
    finally:
        root_logger.removeHandler(handler)

    logged = "\n".join(handler.messages)
    assert secret_password not in logged
    assert "S3cr" not in logged


def test_register_creates_user_and_hashes_password(client: TestClient):
    response = register_user(client)

    assert response.status_code == 201
    body = response.json()
    assert isinstance(body["id"], int)
    assert body["email"] == "patient@example.com"
    assert body["full_name"] == "Patient User"
    assert body["role"] == "patient"
    assert body["created_at"]
    assert "password" not in body
    assert "hashed_password" not in body

    with client.app.state.session_factory() as session:
        user = session.scalars(select(User)).one()
        assert user.email == "patient@example.com"
        assert user.hashed_password != PASSWORD
        assert user.hashed_password.startswith("$argon2id$")
        assert verify_password(PASSWORD, user.hashed_password) is True


def test_register_rejects_duplicate_email_case_insensitively(client: TestClient):
    assert register_user(client).status_code == 201

    response = register_user(client, email="PATIENT@example.com")

    assert response.status_code == 409
    assert response.json()["error"]["message"] == "Email already registered"


@pytest.mark.parametrize(
    "overrides",
    [
        pytest.param({"email": "not-an-email"}, id="invalid-email"),
        pytest.param({"password": "short"}, id="short-password"),
        pytest.param({"full_name": "   "}, id="blank-full-name"),
        pytest.param({"role": "superadmin"}, id="invalid-role"),
        pytest.param({"extra_field": "unexpected"}, id="extra-field"),
    ],
)
def test_register_validation_errors(client: TestClient, overrides):
    response = register_user(client, **overrides)

    assert response.status_code == 422
    body = response.json()
    assert body["error"]["code"] == 422
    assert body["error"]["message"] == "Request validation failed"


def test_login_returns_valid_access_and_refresh_tokens(client: TestClient):
    registered = register_user(client).json()

    response = login_user(client, email="PATIENT@example.com")

    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["access_token"] != body["refresh_token"]

    settings = client.app.state.settings
    access_payload = decode_token(body["access_token"], "access", settings)
    refresh_payload = decode_token(body["refresh_token"], "refresh", settings)

    assert access_payload["user_id"] == registered["id"]
    assert access_payload["role"] == "patient"
    assert access_payload["type"] == "access"
    assert "exp" in access_payload
    assert refresh_payload["user_id"] == registered["id"]
    assert refresh_payload["role"] == "patient"
    assert refresh_payload["type"] == "refresh"
    assert "exp" in refresh_payload
    assert "iat" in refresh_payload
    assert isinstance(refresh_payload["jti"], str) and refresh_payload["jti"]


def test_login_invalid_credentials_uses_same_safe_error(client: TestClient):
    register_user(client)

    wrong_password = login_user(client, password="WrongPassword!")
    unknown_email = login_user(client, email="missing@example.com")

    assert wrong_password.status_code == 401
    assert unknown_email.status_code == 401
    assert wrong_password.headers["WWW-Authenticate"] == "Bearer"
    assert unknown_email.headers["WWW-Authenticate"] == "Bearer"
    assert (
        wrong_password.json()["error"]["message"]
        == unknown_email.json()["error"]["message"]
        == "Invalid email or password"
    )


def test_profile_requires_authentication(client: TestClient):
    response = client.get("/users/me")

    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"
    assert response.json()["error"]["code"] == 401

    invalid_token = client.get("/users/me", headers=bearer("not-a-valid-jwt"))
    assert invalid_token.status_code == 401
    assert invalid_token.headers["WWW-Authenticate"] == "Bearer"

    basic_scheme = client.get(
        "/users/me",
        headers={"Authorization": "Basic dXNlcjpwYXNz"},
    )
    assert basic_scheme.status_code == 401


def test_get_current_user_profile_with_access_token(client: TestClient):
    registered = register_user(client).json()
    tokens = login_user(client).json()

    response = client.get("/users/me", headers=bearer(tokens["access_token"]))

    assert response.status_code == 200
    assert response.json() == registered

    alias_response = client.get("/auth/me", headers=bearer(tokens["access_token"]))
    assert alias_response.status_code == 200
    assert alias_response.json() == registered


def test_refresh_token_cannot_be_used_as_access_token(client: TestClient):
    register_user(client)
    tokens = login_user(client).json()

    response = client.get("/users/me", headers=bearer(tokens["refresh_token"]))

    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"


def test_refresh_endpoint_issues_new_tokens(client: TestClient):
    register_user(client)
    tokens = login_user(client).json()

    response = client.post(
        "/auth/refresh",
        json={"refresh_token": tokens["refresh_token"]},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["access_token"]
    assert body["refresh_token"]

    profile = client.get("/users/me", headers=bearer(body["access_token"]))
    assert profile.status_code == 200


def test_refresh_endpoint_rejects_access_and_invalid_tokens(client: TestClient):
    register_user(client)
    tokens = login_user(client).json()

    access_response = client.post(
        "/auth/refresh",
        json={"refresh_token": tokens["access_token"]},
    )
    assert access_response.status_code == 401

    invalid_response = client.post(
        "/auth/refresh",
        json={"refresh_token": "invalid-token"},
    )
    assert invalid_response.status_code == 401


@pytest.mark.parametrize("missing_claim", ["exp", "iat", "sub", "type"])
def test_access_tokens_missing_required_claims_are_rejected(
    client: TestClient, missing_claim: str
):
    registered = register_user(client).json()
    settings = client.app.state.settings
    now = datetime.now(timezone.utc)
    claims = {
        "sub": str(registered["id"]),
        "role": "patient",
        "type": "access",
        "iat": now,
        "exp": now + timedelta(minutes=5),
    }
    claims.pop(missing_claim)
    token = pyjwt.encode(
        claims,
        settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
    )

    response = client.get("/users/me", headers=bearer(token))

    assert response.status_code == 401


def test_refresh_tokens_missing_required_claims_are_rejected(client: TestClient):
    registered = register_user(client).json()
    settings = client.app.state.settings
    now = datetime.now(timezone.utc)
    base_claims = {
        "sub": str(registered["id"]),
        "role": "patient",
        "type": "refresh",
        "iat": now,
        "exp": now + timedelta(days=1),
        "jti": "known-jti",
    }

    for missing_claim in ("exp", "iat", "sub", "type", "jti"):
        claims = dict(base_claims)
        claims.pop(missing_claim)
        token = pyjwt.encode(
            claims,
            settings.jwt_secret_key,
            algorithm=settings.jwt_algorithm,
        )
        response = client.post(
            "/auth/refresh",
            json={"refresh_token": token},
        )
        assert response.status_code == 401


def test_refresh_token_rotation_revokes_old_token_and_blocks_reuse(
    client: TestClient,
):
    register_user(client)
    tokens = login_user(client).json()
    old_refresh_token = tokens["refresh_token"]
    settings = client.app.state.settings

    rotated = client.post(
        "/auth/refresh",
        json={"refresh_token": old_refresh_token},
    )

    assert rotated.status_code == 200
    rotated_tokens = rotated.json()
    assert rotated_tokens["refresh_token"] != old_refresh_token

    old_payload = decode_token(old_refresh_token, "refresh", settings)
    with client.app.state.session_factory() as session:
        old_record = session.scalars(
            select(RefreshToken).where(RefreshToken.jti == old_payload["jti"])
        ).one()
        assert old_record.revoked_at is not None

    reuse = client.post(
        "/auth/refresh",
        json={"refresh_token": old_refresh_token},
    )
    assert reuse.status_code == 401
    assert reuse.json()["error"]["message"] == "Could not validate credentials"

    second_rotation = client.post(
        "/auth/refresh",
        json={"refresh_token": rotated_tokens["refresh_token"]},
    )
    assert second_rotation.status_code == 200


def test_refresh_token_with_unknown_jti_is_rejected(client: TestClient):
    registered = register_user(client).json()
    settings = client.app.state.settings
    token = create_refresh_token(
        registered["id"],
        "patient",
        settings,
        jti="unknown-jti",
    )

    response = client.post("/auth/refresh", json={"refresh_token": token})

    assert response.status_code == 401


def test_refresh_rotation_rolls_back_atomically_on_commit_failure(
    monkeypatch, client: TestClient
):
    register_user(client)
    tokens = login_user(client).json()
    refresh_token = tokens["refresh_token"]
    settings = client.app.state.settings
    payload = decode_token(refresh_token, "refresh", settings)

    def failing_commit(_session):
        raise SQLAlchemyError("simulated rotation failure")

    monkeypatch.setattr(Session, "commit", failing_commit)
    failed_rotation = client.post(
        "/auth/refresh",
        json={"refresh_token": refresh_token},
    )
    monkeypatch.undo()

    assert failed_rotation.status_code == 500
    with client.app.state.session_factory() as session:
        record = session.scalars(
            select(RefreshToken).where(RefreshToken.jti == payload["jti"])
        ).one()
        assert record.revoked_at is None

    retry = client.post(
        "/auth/refresh",
        json={"refresh_token": refresh_token},
    )
    assert retry.status_code == 200


def test_expired_access_and_refresh_tokens_are_rejected(client: TestClient):
    registered = register_user(client).json()
    settings = client.app.state.settings

    expired_access = create_access_token(
        registered["id"],
        "patient",
        settings,
        expires_delta=timedelta(seconds=-1),
    )
    expired_refresh = create_refresh_token(
        registered["id"],
        "patient",
        settings,
        expires_delta=timedelta(seconds=-1),
    )

    profile_response = client.get("/users/me", headers=bearer(expired_access))
    assert profile_response.status_code == 401
    assert profile_response.json()["error"]["message"] == "Token has expired"

    refresh_response = client.post(
        "/auth/refresh",
        json={"refresh_token": expired_refresh},
    )
    assert refresh_response.status_code == 401
    assert refresh_response.json()["error"]["message"] == "Token has expired"


def test_update_current_user_profile(client: TestClient):
    register_user(client)
    tokens = login_user(client).json()
    headers = bearer(tokens["access_token"])

    response = client.put(
        "/users/me",
        headers=headers,
        json={
            "full_name": "Updated Name",
            "email": "updated@example.com",
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["full_name"] == "Updated Name"
    assert body["email"] == "updated@example.com"
    assert "hashed_password" not in body

    assert login_user(client).status_code == 401
    assert login_user(client, email="updated@example.com").status_code == 200

    patch_response = client.patch(
        "/users/me",
        headers=headers,
        json={"full_name": "Patched Name"},
    )
    assert patch_response.status_code == 200
    assert patch_response.json()["full_name"] == "Patched Name"

    alias_response = client.patch(
        "/auth/me",
        headers=headers,
        json={"full_name": "Alias Updated"},
    )
    assert alias_response.status_code == 200
    assert alias_response.json()["full_name"] == "Alias Updated"


def test_update_profile_validation_and_conflict(client: TestClient):
    register_user(client)
    other = register_user(
        client,
        email="other@example.com",
        full_name="Other User",
    ).json()
    assert other["id"] != 1

    tokens = login_user(client).json()
    headers = bearer(tokens["access_token"])

    conflict = client.patch(
        "/users/me",
        headers=headers,
        json={"email": "other@example.com"},
    )
    assert conflict.status_code == 409
    assert conflict.json()["error"]["message"] == "Email already registered"

    invalid = client.patch(
        "/users/me",
        headers=headers,
        json={"email": "not-an-email"},
    )
    assert invalid.status_code == 422

    unauthenticated = client.put("/users/me", json={"full_name": "No Auth"})
    assert unauthenticated.status_code == 401


@pytest.mark.parametrize("role", ["doctor", "admin"])
def test_public_registration_rejects_privileged_roles(client: TestClient, role: str):
    response = register_user(client, role=role)

    assert response.status_code == 422
    assert response.json()["error"]["message"] == "Request validation failed"


def test_public_registration_explicit_patient_role_is_accepted(client: TestClient):
    response = register_user(client, role="patient")

    assert response.status_code == 201
    assert response.json()["role"] == "patient"


def provision_user_through_service(
    client: TestClient,
    *,
    email: str,
    full_name: str,
    role: str,
) -> dict:
    with client.app.state.session_factory() as session:
        user = create_user(
            session,
            email=email,
            full_name=full_name,
            password=PASSWORD,
            role=role,
        )
        return {
            "id": user.id,
            "email": user.email,
            "full_name": user.full_name,
            "role": user.role,
        }


def test_admin_can_provision_doctor_and_admin_accounts(client: TestClient):
    provision_user_through_service(
        client,
        email="bootstrap-admin@example.com",
        full_name="Bootstrap Admin",
        role="admin",
    )
    register_user(client)
    admin_token = login_user(client, email="bootstrap-admin@example.com").json()[
        "access_token"
    ]
    patient_token = login_user(client).json()["access_token"]

    doctor_response = client.post(
        "/users",
        headers=bearer(admin_token),
        json={
            "email": "provisioned-doctor@example.com",
            "full_name": "Provisioned Doctor",
            "password": PASSWORD,
            "role": "doctor",
        },
    )
    assert doctor_response.status_code == 201
    assert doctor_response.json()["role"] == "doctor"

    admin_response = client.post(
        "/users",
        headers=bearer(admin_token),
        json={
            "email": "provisioned-admin@example.com",
            "full_name": "Provisioned Admin",
            "password": PASSWORD,
            "role": "admin",
        },
    )
    assert admin_response.status_code == 201
    assert admin_response.json()["role"] == "admin"

    duplicate_response = client.post(
        "/users",
        headers=bearer(admin_token),
        json={
            "email": "provisioned-admin@example.com",
            "full_name": "Duplicate Admin",
            "password": PASSWORD,
            "role": "admin",
        },
    )
    assert duplicate_response.status_code == 409

    patient_response = client.post(
        "/users",
        headers=bearer(patient_token),
        json={
            "email": "forbidden-doctor@example.com",
            "full_name": "Forbidden Doctor",
            "password": PASSWORD,
            "role": "doctor",
        },
    )
    assert patient_response.status_code == 403

    unauthenticated_response = client.post(
        "/users",
        json={
            "email": "unauth-doctor@example.com",
            "full_name": "Unauth Doctor",
            "password": PASSWORD,
            "role": "doctor",
        },
    )
    assert unauthenticated_response.status_code == 401


def test_cli_bootstraps_admin_without_exposing_password(
    monkeypatch, capsys, database_url: str
):
    admin_password = "BootstrapAdminPass123!"
    monkeypatch.setenv("DATABASE_URL", database_url)
    monkeypatch.setattr("app.cli.getpass.getpass", lambda _prompt: admin_password)

    exit_code = cli.main(
        [
            "create-user",
            "--email",
            "Bootstrap.Admin@Example.com",
            "--full-name",
            "Bootstrap Admin",
            "--role",
            "admin",
        ]
    )

    captured = capsys.readouterr()
    assert exit_code == 0
    assert admin_password not in captured.out
    assert admin_password not in captured.err
    assert "Created admin user bootstrap.admin@example.com" in captured.out

    engine = create_database_engine(database_url)
    try:
        with engine.connect() as connection:
            result = connection.execute(
                select(User.email, User.role, User.hashed_password).where(
                    User.email == "bootstrap.admin@example.com"
                )
            ).one()
        assert result.role == "admin"
        assert result.hashed_password.startswith("$argon2id$")
        assert result.hashed_password != admin_password
        assert verify_password(admin_password, result.hashed_password) is True
    finally:
        engine.dispose()


def test_rate_limiter_prunes_expired_entries_and_bounds_memory():
    current_time = [0.0]
    limiter = InMemoryRateLimiter(
        max_requests=2,
        window_seconds=10,
        clock=lambda: current_time[0],
        max_entries=3,
    )

    assert limiter.allow("scope:1.1.1.1") is None
    assert limiter.allow("scope:1.1.1.1") is None
    assert limiter.allow("scope:1.1.1.1") == 10
    assert limiter.tracked_entries == 1

    current_time[0] = 11.0
    assert limiter.allow("scope:2.2.2.2") is None
    assert limiter.tracked_entries == 1

    for index in range(5):
        assert limiter.allow(f"scope:3.3.3.{index}") is None
    assert limiter.tracked_entries <= 3


def test_registration_rate_limit_returns_429_with_retry_after(
    database_url: str,
):
    settings = Settings(
        _env_file=None,
        database_url=database_url,
        auth_rate_limit_max_requests=2,
        auth_rate_limit_window_seconds=60,
    )
    app = create_app(settings)

    with TestClient(app) as client:
        first = register_user(client, email="first@example.com")
        second = register_user(client, email="second@example.com")
        limited = register_user(client, email="third@example.com")

        assert first.status_code == 201
        assert second.status_code == 201
        assert limited.status_code == 429
        body = limited.json()
        assert body["error"]["code"] == 429
        assert body["error"]["message"] == "Too many requests"
        assert int(limited.headers["Retry-After"]) >= 1

        login_response = login_user(client, email="first@example.com")
        assert login_response.status_code == 200


def test_login_rate_limit_returns_429_with_retry_after(database_url: str):
    settings = Settings(
        _env_file=None,
        database_url=database_url,
        auth_rate_limit_max_requests=2,
        auth_rate_limit_window_seconds=60,
    )
    app = create_app(settings)

    with TestClient(app) as client:
        assert register_user(client).status_code == 201
        first = login_user(client, password="WrongPassword1!")
        second = login_user(client, password="WrongPassword2!")
        limited = login_user(client, password=PASSWORD)

        assert first.status_code == 401
        assert second.status_code == 401
        assert limited.status_code == 429
        assert limited.json()["error"]["code"] == 429
        assert limited.json()["error"]["message"] == "Too many requests"
        assert int(limited.headers["Retry-After"]) >= 1


def test_cli_rejects_second_admin_bootstrap(
    monkeypatch, capsys, database_url: str
):
    admin_password = "BootstrapAdminPass123!"
    monkeypatch.setenv("DATABASE_URL", database_url)
    monkeypatch.setattr("app.cli.getpass.getpass", lambda _prompt: admin_password)

    first_exit = cli.main(
        [
            "create-user",
            "--email",
            "first-admin@example.com",
            "--full-name",
            "First Admin",
            "--role",
            "admin",
        ]
    )
    capsys.readouterr()
    second_exit = cli.main(
        [
            "create-user",
            "--email",
            "second-admin@example.com",
            "--full-name",
            "Second Admin",
            "--role",
            "admin",
        ]
    )
    captured = capsys.readouterr()

    assert first_exit == 0
    assert second_exit == 1
    assert "admin account already exists" in captured.err
    assert admin_password not in captured.out
    assert admin_password not in captured.err

    engine = create_database_engine(database_url)
    try:
        with create_session_factory(engine)() as session:
            admins = session.scalars(select(User).where(User.role == "admin")).all()
            assert [admin.email for admin in admins] == ["first-admin@example.com"]
    finally:
        engine.dispose()


def test_cli_doctor_and_patient_provisioning_still_work_after_admin_exists(
    monkeypatch, capsys, database_url: str
):
    monkeypatch.setenv("DATABASE_URL", database_url)
    monkeypatch.setattr("app.cli.getpass.getpass", lambda _prompt: PASSWORD)

    assert (
        cli.main(
            [
                "create-user",
                "--email",
                "bootstrap-admin@example.com",
                "--full-name",
                "Bootstrap Admin",
                "--role",
                "admin",
            ]
        )
        == 0
    )
    assert (
        cli.main(
            [
                "create-user",
                "--email",
                "cli-doctor@example.com",
                "--full-name",
                "CLI Doctor",
                "--role",
                "doctor",
            ]
        )
        == 0
    )
    assert (
        cli.main(
            [
                "create-user",
                "--email",
                "cli-patient@example.com",
                "--full-name",
                "CLI Patient",
                "--role",
                "patient",
            ]
        )
        == 0
    )
    captured = capsys.readouterr()
    assert PASSWORD not in captured.out
    assert PASSWORD not in captured.err

    engine = create_database_engine(database_url)
    try:
        with create_session_factory(engine)() as session:
            users = session.scalars(select(User).order_by(User.email)).all()
            roles = {user.email: user.role for user in users}
            assert roles == {
                "bootstrap-admin@example.com": "admin",
                "cli-doctor@example.com": "doctor",
                "cli-patient@example.com": "patient",
            }
    finally:
        engine.dispose()


def test_concurrent_admin_bootstrap_creates_only_one_admin(database_url: str):
    engine = create_database_engine(database_url)
    try:
        init_db(engine)
        session_factory = create_session_factory(engine)
        barrier = threading.Barrier(4)

        def attempt(index: int) -> str:
            barrier.wait()
            with session_factory() as session:
                try:
                    create_initial_admin(
                        session,
                        email=f"concurrent-admin-{index}@example.com",
                        full_name=f"Concurrent Admin {index}",
                        password=PASSWORD,
                    )
                    return "created"
                except FirstAdminExistsError:
                    return "rejected"

        with ThreadPoolExecutor(max_workers=4) as executor:
            results = list(executor.map(attempt, range(4)))

        assert results.count("created") == 1
        assert results.count("rejected") == 3

        with session_factory() as session:
            admins = session.scalars(select(User).where(User.role == "admin")).all()
            assert len(admins) == 1
    finally:
        engine.dispose()


def test_role_based_access_control(client: TestClient):
    patient = register_user(client).json()
    doctor = provision_user_through_service(
        client,
        email="doctor@example.com",
        full_name="Doctor User",
        role="doctor",
    )
    admin = provision_user_through_service(
        client,
        email="admin@example.com",
        full_name="Admin User",
        role="admin",
    )

    patient_token = login_user(client).json()["access_token"]
    doctor_token = login_user(client, email="doctor@example.com").json()["access_token"]
    admin_token = login_user(client, email="admin@example.com").json()["access_token"]

    assert patient["role"] == "patient"
    assert doctor["role"] == "doctor"
    assert admin["role"] == "admin"

    assert client.get("/users/me", headers=bearer(patient_token)).status_code == 200
    assert client.get("/users/me", headers=bearer(doctor_token)).status_code == 200
    assert client.get("/users/me", headers=bearer(admin_token)).status_code == 200

    patient_list = client.get("/users", headers=bearer(patient_token))
    assert patient_list.status_code == 403
    assert patient_list.json()["error"]["message"] == "Insufficient permissions"

    doctor_list = client.get("/users", headers=bearer(doctor_token))
    assert doctor_list.status_code == 403

    admin_list = client.get("/users", headers=bearer(admin_token))
    assert admin_list.status_code == 200
    listed_users = admin_list.json()
    assert len(listed_users) == 3
    assert all("hashed_password" not in user for user in listed_users)

    admin_detail = client.get(f"/users/{patient['id']}", headers=bearer(admin_token))
    assert admin_detail.status_code == 200
    assert admin_detail.json()["email"] == "patient@example.com"

    missing_detail = client.get("/users/999999", headers=bearer(admin_token))
    assert missing_detail.status_code == 404

    unauthenticated = client.get("/users")
    assert unauthenticated.status_code == 401


@pytest.mark.parametrize("role", ["doctor", "admin"])
def test_privileged_role_registration_rejected_in_production(
    database_url: str,
    role: str,
):
    settings = Settings(
        _env_file=None,
        database_url=database_url,
        environment="production",
        jwt_secret_key="production-secret-value-0123456789abcdef",
    )
    app = create_app(settings)

    with TestClient(app) as client:
        response = register_user(client, role=role)

    assert response.status_code == 422
    assert response.json()["error"]["message"] == "Request validation failed"


def test_auth_database_error_logs_do_not_expose_passwords(
    monkeypatch, client: TestClient
):
    password = "SuperSecretPass123!"
    logged_messages: list[str] = []

    class RecordingHandler(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            logged_messages.append(record.getMessage())

    def failing_commit(_session):
        raise SQLAlchemyError(f"simulated failure with password={password}")

    monkeypatch.setattr(Session, "commit", failing_commit)
    handler = RecordingHandler()
    root_logger = logging.getLogger()
    root_logger.addHandler(handler)
    try:
        response = client.post(
            "/auth/register",
            json={
                "email": "dberror@example.com",
                "full_name": "DB Error",
                "password": password,
            },
        )
    finally:
        root_logger.removeHandler(handler)

    assert response.status_code == 500
    logged = "\n".join(logged_messages)
    assert password not in logged
    assert "SQLAlchemyError" in logged
