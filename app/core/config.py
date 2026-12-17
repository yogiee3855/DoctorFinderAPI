from collections.abc import Iterator
from functools import lru_cache
from typing import Any, Literal

from pydantic import Field, field_serializer, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.db.url import mask_database_url, validate_database_url

LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]
Environment = Literal["development", "testing", "staging", "production"]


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

    @field_serializer("database_url")
    def serialize_database_url(self, value: str) -> str:
        return mask_database_url(value)

    def __iter__(self) -> Iterator[tuple[str, Any]]:
        for field_name, value in super().__iter__():
            if field_name == "database_url":
                yield field_name, mask_database_url(value)
            else:
                yield field_name, value

    def __repr_args__(self) -> Iterator[tuple[str, Any]]:
        for field_name, value in super().__repr_args__():
            if field_name == "database_url":
                yield field_name, mask_database_url(value)
            else:
                yield field_name, value


@lru_cache
def get_settings() -> Settings:
    """Return the cached application settings instance."""
    return Settings()
