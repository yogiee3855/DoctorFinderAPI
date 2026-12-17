import logging

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import event

from app.core.config import Settings
from app.db import create_database_engine
from app.db.url import mask_database_url, validate_database_url
from app.main import create_app

SECRET = "supersecret-password"
CREDENTIAL_URL = f"postgresql://doctor:{SECRET}@localhost:5432/clinic"
MASKED_URL = "postgresql://doctor:***@localhost:5432/clinic"

QUERY_SECRET = "query-secret-value"
ACCESS_TOKEN_SECRET = "access-token-secret-value"
API_KEY_SECRET = "api-key-secret-value"
CLIENT_SECRET = "client-secret-value"
QUERY_SECRETS = (SECRET, QUERY_SECRET, ACCESS_TOKEN_SECRET, API_KEY_SECRET, CLIENT_SECRET)
QUERY_CREDENTIAL_URL = (
    f"postgresql://doctor:{SECRET}@localhost:5432/clinic"
    f"?password={QUERY_SECRET}&access_token={ACCESS_TOKEN_SECRET}"
    f"&api_key={API_KEY_SECRET}&client_secret={CLIENT_SECRET}"
    "&sslmode=require&application_name=clinic"
)
ENCODED_CREDENTIAL_URL = (
    "postgresql://doc%40user:pa%3Ass%2Fword%40%3A%2F%3F%23%25@localhost:5432/clinic"
)


class _RecordingHandler(logging.Handler):
    def __init__(self) -> None:
        super().__init__()
        self.messages: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.messages.append(record.getMessage())


def test_settings_dump_masks_database_password():
    settings = Settings(_env_file=None, database_url=CREDENTIAL_URL)

    dumped = settings.model_dump()

    assert settings.database_url == CREDENTIAL_URL
    assert dumped["database_url"] == MASKED_URL
    assert SECRET not in str(dumped)
    assert SECRET not in settings.model_dump_json()
    assert MASKED_URL in settings.model_dump_json()


def test_database_credentials_are_not_logged_even_at_debug(monkeypatch, tmp_path):
    settings = Settings(
        _env_file=None,
        log_level="DEBUG",
        database_url=CREDENTIAL_URL,
    )
    sqlite_url = f"sqlite:///{(tmp_path / 'test.db').as_posix()}"
    monkeypatch.setattr(
        "app.main.create_database_engine",
        lambda _url, *, echo=False: create_database_engine(sqlite_url, echo=echo),
    )
    monkeypatch.setattr("app.main.init_db", lambda _engine: None)

    handler = _RecordingHandler()
    main_logger = logging.getLogger("app.main")
    main_logger.addHandler(handler)
    try:
        app = create_app(settings)
        with TestClient(app):
            pass
    finally:
        main_logger.removeHandler(handler)

    logged = "\n".join(handler.messages)
    assert "Application configured with settings" in logged
    assert "Database initialized at" in logged
    assert SECRET not in logged
    assert MASKED_URL in logged


def test_query_credentials_are_masked_everywhere():
    settings = Settings(_env_file=None, database_url=QUERY_CREDENTIAL_URL)
    expected = mask_database_url(QUERY_CREDENTIAL_URL)

    representations = [
        settings.model_dump()["database_url"],
        settings.model_dump_json(),
        repr(settings),
        str(settings),
        str(dict(settings)),
    ]

    for rendered in representations:
        for secret in QUERY_SECRETS:
            assert secret not in rendered
        assert "sslmode=***" in rendered
        assert "application_name=***" in rendered
        assert "password=***" in rendered
        assert "access_token=***" in rendered
        assert "api_key=***" in rendered
        assert "client_secret=***" in rendered
        assert "sslmode=require" not in rendered
        assert "application_name=clinic" not in rendered

    assert settings.database_url == QUERY_CREDENTIAL_URL
    assert settings.model_dump()["database_url"] == expected
    assert settings.model_dump_json().count(expected) == 1
    assert dict(settings)["database_url"] == expected


def test_all_query_parameter_values_are_redacted():
    url = (
        "postgresql://doctor:supersecret-password@localhost:5432/clinic"
        "?credential=credential-secret&db_auth=db-auth-secret"
        "&custom_key=custom-key-secret&sslmode=require"
    )
    settings = Settings(_env_file=None, database_url=url)
    masked = mask_database_url(url)

    for secret in (
        "supersecret-password",
        "credential-secret",
        "db-auth-secret",
        "custom-key-secret",
        "require",
    ):
        assert secret not in masked
    for parameter_name in ("credential", "db_auth", "custom_key", "sslmode"):
        assert f"{parameter_name}=***" in masked

    assert "?credential=***&db_auth=***&custom_key=***&sslmode=***" in masked
    assert settings.database_url == url
    assert settings.model_dump()["database_url"] == masked
    assert settings.model_dump_json().count(masked) == 1
    assert dict(settings)["database_url"] == masked
    assert masked in repr(settings)
    assert masked in str(settings)


def test_masking_does_not_modify_actual_sqlite_engine_url(tmp_path):
    database_url = f"sqlite:///{(tmp_path / 'test.db').as_posix()}?timeout=30"
    settings = Settings(_env_file=None, database_url=database_url)
    engine = create_database_engine(settings.database_url)

    try:
        assert engine.url.query == {"timeout": "30"}
        assert settings.database_url == database_url
        assert mask_database_url(database_url).endswith("?timeout=***")
    finally:
        engine.dispose()


def test_query_credentials_are_not_logged_even_at_debug(monkeypatch, tmp_path):
    settings = Settings(
        _env_file=None,
        log_level="DEBUG",
        database_url=QUERY_CREDENTIAL_URL,
    )
    sqlite_url = f"sqlite:///{(tmp_path / 'test.db').as_posix()}"
    monkeypatch.setattr(
        "app.main.create_database_engine",
        lambda _url, *, echo=False: create_database_engine(sqlite_url, echo=echo),
    )
    monkeypatch.setattr("app.main.init_db", lambda _engine: None)

    handler = _RecordingHandler()
    main_logger = logging.getLogger("app.main")
    main_logger.addHandler(handler)
    try:
        app = create_app(settings)
        with TestClient(app):
            pass
    finally:
        main_logger.removeHandler(handler)

    logged = "\n".join(handler.messages)
    assert "Application configured with settings" in logged
    assert "Database initialized at" in logged
    for secret in QUERY_SECRETS:
        assert secret not in logged
    assert "password=***" in logged
    assert "access_token=***" in logged
    assert "api_key=***" in logged
    assert "client_secret=***" in logged
    assert "sslmode=***" in logged
    assert "sslmode=require" not in logged


def test_encoded_special_characters_in_credentials_are_supported():
    settings = Settings(_env_file=None, database_url=ENCODED_CREDENTIAL_URL)
    masked = mask_database_url(ENCODED_CREDENTIAL_URL)

    assert masked == "postgresql://doc%40user:***@localhost:5432/clinic"
    assert settings.database_url == ENCODED_CREDENTIAL_URL
    assert "pa%3Ass" not in masked
    assert "pa%3Ass" not in settings.model_dump_json()
    assert "pa%3Ass" not in repr(settings)
    assert "pa%3Ass" not in str(settings)
    assert "pa%3Ass" not in str(dict(settings))


@pytest.mark.parametrize(
    "malformed_url",
    [
        pytest.param("postgresql://user:p@ssword@localhost/db", id="unescaped-at"),
        pytest.param("postgresql://user:pass:word@localhost/db", id="unescaped-colon"),
        pytest.param("postgresql://user:pa/ss@localhost/db", id="unescaped-slash"),
        pytest.param("postgresql://user:pa?ss@localhost/db", id="unescaped-question"),
        pytest.param("postgresql://user:pa#ss@localhost/db", id="unescaped-hash"),
        pytest.param("postgresql://user:pa[ss@localhost/db", id="unescaped-open-bracket"),
        pytest.param("postgresql://user:pa]ss@localhost/db", id="unescaped-close-bracket"),
        pytest.param("postgresql://user:pa\\ss@localhost/db", id="unescaped-backslash"),
        pytest.param("postgresql://user:pa ss@localhost/db", id="unescaped-space"),
        pytest.param("postgresql://user:pa%ZZss@localhost/db", id="invalid-percent"),
        pytest.param("postgresql://user:pa%2@localhost/db", id="truncated-percent"),
        pytest.param("postgresql://user%40name:p@ssword@localhost/db", id="username-at"),
        pytest.param("postgresql://us/er:pass@localhost/db", id="username-slash"),
        pytest.param("postgresql://us?er:pass@localhost/db", id="username-question"),
        pytest.param("postgresql://us#er:pass@localhost/db", id="username-hash"),
    ],
)
def test_malformed_credentials_are_rejected(malformed_url: str):
    with pytest.raises(ValidationError):
        Settings(_env_file=None, database_url=malformed_url)

    with pytest.raises(ValueError):
        validate_database_url(malformed_url)


def test_create_database_engine_rejects_malformed_credentials():
    with pytest.raises(ValueError, match="percent-encode"):
        create_database_engine("postgresql://user:p@ssword@localhost/db")


def test_mask_database_url_returns_placeholder_for_malformed_credentials():
    assert (
        mask_database_url("postgresql://user:p@ssword@localhost/db")
        == "<invalid database URL>"
    )


@pytest.mark.parametrize(
    "valid_url",
    [
        "sqlite:///./doctor_finder.db",
        "sqlite:///./doctor_finder.db?timeout=30",
        "postgresql://user:password@localhost:5432/db",
        "postgresql://user:password@localhost:5432/db?sslmode=require",
        "postgresql://user:pass@[::1]:5432/db",
    ],
)
def test_valid_urls_remain_functional_and_are_not_altered_by_validation(valid_url: str):
    settings = Settings(_env_file=None, database_url=valid_url)
    masked = mask_database_url(valid_url)

    assert validate_database_url(valid_url) == valid_url
    assert settings.database_url == valid_url
    assert settings.model_dump()["database_url"] == masked
    assert dict(settings)["database_url"] == masked
    assert masked in settings.model_dump_json()
    if "?" in valid_url:
        assert "=***" in masked
        assert valid_url.split("?", 1)[1] not in masked


def test_lifespan_disposes_engine_when_initialization_fails(monkeypatch, settings):
    app = create_app(settings)
    disposed: list[bool] = []
    event.listen(
        app.state.engine,
        "engine_disposed",
        lambda *_args: disposed.append(True),
    )

    def failing_init_db(_engine) -> None:
        raise RuntimeError("database initialization failed")

    monkeypatch.setattr("app.main.init_db", failing_init_db)

    with pytest.raises(RuntimeError, match="database initialization failed"):
        with TestClient(app):
            pass

    assert disposed == [True]


@pytest.mark.parametrize(
    "invalid_url",
    [
        "",
        "   ",
        "not-a-url",
        "sqlitebogus:///test.db",
        "oracle://user:password@localhost/db",
        "mongodb://user:password@localhost/db",
    ],
)
def test_invalid_database_urls_are_rejected_by_settings(invalid_url: str):
    with pytest.raises(ValidationError):
        Settings(_env_file=None, database_url=invalid_url)


@pytest.mark.parametrize(
    "invalid_url",
    [
        "",
        "   ",
        "not-a-url",
        "sqlitebogus:///test.db",
        "oracle://user:password@localhost/db",
    ],
)
def test_create_database_engine_rejects_invalid_urls(invalid_url: str):
    with pytest.raises(ValueError):
        create_database_engine(invalid_url)


def test_unsupported_backend_error_is_descriptive():
    with pytest.raises(ValidationError) as exc_info:
        Settings(_env_file=None, database_url="oracle://user:password@localhost/db")

    assert "Unsupported database backend 'oracle'" in str(exc_info.value)


def test_malformed_database_url_error_is_descriptive():
    with pytest.raises(ValidationError) as exc_info:
        Settings(_env_file=None, database_url="not-a-url")

    assert "valid SQLAlchemy URL" in str(exc_info.value)


def test_database_url_is_trimmed():
    settings = Settings(_env_file=None, database_url="  sqlite:///./test.db  ")

    assert settings.database_url == "sqlite:///./test.db"


@pytest.mark.parametrize(
    "supported_url",
    [
        "sqlite:///./doctor_finder.db",
        "postgresql://user:password@localhost/db",
        "mysql+pymysql://user:password@localhost/db",
        "mariadb://user:password@localhost/db",
    ],
)
def test_supported_database_backends_are_accepted(supported_url: str):
    assert validate_database_url(supported_url) == supported_url
