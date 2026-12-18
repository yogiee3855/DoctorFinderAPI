import pytest
from fastapi.testclient import TestClient

from app.main import create_app


def test_health_returns_ok(client: TestClient):
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "app": "Doctor Finder API",
        "version": "0.1.0",
        "environment": "development",
    }


def test_unknown_route_returns_structured_error(client: TestClient):
    response = client.get("/does-not-exist")

    assert response.status_code == 404
    body = response.json()
    assert body["error"]["code"] == 404
    assert body["error"]["path"] == "/does-not-exist"
    assert "message" in body["error"]


def test_unhandled_exception_returns_internal_server_error(settings):
    app = create_app(settings)

    @app.get("/boom")
    def boom():
        raise RuntimeError("sensitive failure details")

    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.get("/boom")

    assert response.status_code == 500
    body = response.json()
    assert body["error"]["code"] == 500
    assert body["error"]["message"] == "Internal server error"
    assert "sensitive failure details" not in response.text


def test_validation_error_shape(settings):
    app = create_app(settings)

    @app.get("/items/{item_id}")
    def get_item(item_id: int):
        return {"item_id": item_id}

    with TestClient(app) as client:
        response = client.get("/items/not-an-int")

    assert response.status_code == 422
    body = response.json()
    assert body["error"]["code"] == 422
    assert body["error"]["message"] == "Request validation failed"
    assert isinstance(body["error"]["details"], list)


@pytest.mark.parametrize(
    ("env_name", "env_value", "attribute", "expected"),
    [
        ("APP_NAME", "Custom API", "app_name", "Custom API"),
        ("ENVIRONMENT", "PRODUCTION", "environment", "production"),
        ("LOG_LEVEL", "debug", "log_level", "DEBUG"),
        ("DEBUG", "true", "debug", True),
        ("PORT", "9000", "port", 9000),
    ],
)
def test_settings_read_from_environment(monkeypatch, env_name, env_value, attribute, expected):
    from app.core.config import Settings

    if env_name == "ENVIRONMENT" and env_value.upper() in {"PRODUCTION", "STAGING"}:
        monkeypatch.setenv(
            "JWT_SECRET_KEY",
            "test-environment-secret-value-0123456789abcdef",
        )
    monkeypatch.setenv(env_name, env_value)
    settings = Settings(_env_file=None)

    assert getattr(settings, attribute) == expected


def test_invalid_log_level_is_rejected(monkeypatch):
    from pydantic import ValidationError

    from app.core.config import Settings

    monkeypatch.setenv("LOG_LEVEL", "NOT_A_LEVEL")

    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_invalid_port_is_rejected(monkeypatch):
    from pydantic import ValidationError

    from app.core.config import Settings

    monkeypatch.setenv("PORT", "99999")

    with pytest.raises(ValidationError):
        Settings(_env_file=None)
