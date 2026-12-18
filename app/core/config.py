import secrets
from collections.abc import Iterator
from functools import lru_cache
from typing import Any, Literal

from pydantic import Field, field_serializer, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.db.url import mask_database_url, validate_database_url

LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]
Environment = Literal["development", "testing", "staging", "production"]
JwtAlgorithm = Literal["HS256"]

_DEFAULT_JWT_SECRET = secrets.token_urlsafe(48)
_MIN_JWT_SECRET_BYTES = 32
_EXPLICIT_JWT_SECRET_ENVIRONMENTS = frozenset({"staging", "production"})
_PLACEHOLDER_JWT_SECRETS = frozenset(
    {
        "replace-with-a-secure-random-secret",
        "replace-me",
        "change-me",
        "change-me-in-production",
        "changeme",
        "your-secret-key",
        "secret",
        "supersecret",
    }
)
_PLACEHOLDER_JWT_PREFIXES = ("replace-", "change-me", "changeme", "your-secret")


def validate_jwt_secret_value(value: str) -> str:
    """Validate a JWT signing secret for strength and placeholder values."""
    normalized = value.strip()
    if not normalized:
        raise ValueError("JWT_SECRET_KEY must not be empty")
    if len(normalized.encode("utf-8")) < _MIN_JWT_SECRET_BYTES:
        raise ValueError(
            f"JWT_SECRET_KEY must be at least {_MIN_JWT_SECRET_BYTES} bytes"
        )
    lowered = normalized.lower()
    if lowered in _PLACEHOLDER_JWT_SECRETS or any(
        lowered.startswith(prefix) for prefix in _PLACEHOLDER_JWT_PREFIXES
    ):
        raise ValueError("JWT_SECRET_KEY must not be a placeholder value")
    return normalized


def validate_runtime_jwt_configuration(settings: "Settings") -> None:
    """Fail startup when the effective JWT configuration is unsafe."""
    try:
        validate_jwt_secret_value(settings.jwt_secret_key)
    except ValueError as exc:
        raise RuntimeError(f"Invalid JWT configuration: {exc}") from None
    if (
        settings.environment in _EXPLICIT_JWT_SECRET_ENVIRONMENTS
        and "jwt_secret_key" not in settings.model_fields_set
    ):
        raise RuntimeError(
            "Invalid JWT configuration: JWT_SECRET_KEY must be explicitly set "
            "outside development and testing"
        )


class Settings(BaseSettings):
    """Application settings loaded from environment variables and an optional .env file."""

    app_name: str = "Doctor Finder API"
    app_version: str = "0.1.0"
    environment: Environment = "development"
    debug: bool = False
    host: str = "0.0.0.0"
    port: int = Field(default=8000, ge=1, le=65535)
    log_level: LogLevel = "INFO"
    api_prefix: str = "/api/v1"
    database_url: str = "sqlite:///./doctor_finder.db"
    database_echo: bool = False
    jwt_secret_key: str = _DEFAULT_JWT_SECRET
    jwt_algorithm: JwtAlgorithm = "HS256"
    access_token_expire_minutes: int = Field(default=30, ge=1)
    refresh_token_expire_days: int = Field(default=7, ge=1)
    auth_rate_limit_max_requests: int = Field(default=10, ge=1)
    auth_rate_limit_window_seconds: int = Field(default=60, ge=1)

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    @field_validator("log_level", mode="before")
    @classmethod
    def normalize_log_level(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip().upper()
        return value

    @field_validator("environment", mode="before")
    @classmethod
    def normalize_environment(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip().lower()
        return value

    @field_validator("database_url", mode="before")
    @classmethod
    def normalize_database_url(cls, value: object) -> str:
        if not isinstance(value, str):
            raise ValueError("DATABASE_URL must be a string")
        return validate_database_url(value)

    @field_validator("jwt_secret_key", mode="before")
    @classmethod
    def normalize_jwt_secret_key(cls, value: object) -> object:
        if not isinstance(value, str):
            raise ValueError("JWT_SECRET_KEY must be a string")
        return validate_jwt_secret_value(value)

    @model_validator(mode="after")
    def require_explicit_jwt_secret_outside_development(self) -> "Settings":
        if (
            self.environment in _EXPLICIT_JWT_SECRET_ENVIRONMENTS
            and "jwt_secret_key" not in self.model_fields_set
        ):
            raise ValueError(
                "JWT_SECRET_KEY must be explicitly set outside development and testing"
            )
        return self

    @field_serializer("database_url")
    def serialize_database_url(self, value: str) -> str:
        return mask_database_url(value)

    @field_serializer("jwt_secret_key")
    def serialize_jwt_secret_key(self, value: str) -> str:
        return "***"

    @staticmethod
    def _mask_setting(field_name: str, value: Any) -> Any:
        if field_name == "database_url":
            return mask_database_url(value)
        if field_name == "jwt_secret_key":
            return "***"
        return value

    def __iter__(self) -> Iterator[tuple[str, Any]]:
        for field_name, value in super().__iter__():
            yield field_name, self._mask_setting(field_name, value)

    def __repr_args__(self) -> Iterator[tuple[str, Any]]:
        for field_name, value in super().__repr_args__():
            yield field_name, self._mask_setting(field_name, value)


@lru_cache
def get_settings() -> Settings:
    """Return the cached application settings instance."""
    return Settings()
