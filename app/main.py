import logging
from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.routes import auth, doctors, health, users
from app.core.config import (
    Settings,
    get_settings,
    validate_runtime_jwt_configuration,
)
from app.core.logging import configure_logging
from app.core.rate_limit import InMemoryRateLimiter
from app.db import (
    create_database_engine,
    create_session_factory,
    dispose_engine,
    init_db,
    mask_database_url,
)

logger = logging.getLogger(__name__)


_SAFE_VALIDATION_ERROR_KEYS = ("type", "loc", "msg")


def _sanitize_validation_errors(errors: list[dict[str, object]]) -> list[dict[str, object]]:
    """Strip submitted request values from validation error details."""
    sanitized: list[dict[str, object]] = []
    for error in errors:
        sanitized.append(
            {
                key: error[key]
                for key in _SAFE_VALIDATION_ERROR_KEYS
                if key in error
            }
        )
    return sanitized


def _error_response(
    status_code: int,
    message: str,
    path: str,
    details: object | None = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    payload: dict[str, object] = {
        "error": {
            "code": status_code,
            "message": message,
            "path": path,
        }
    }
    if details is not None:
        payload["error"]["details"] = details  # type: ignore[index]
    return JSONResponse(status_code=status_code, content=payload, headers=headers)


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create and configure the FastAPI application."""
    settings = settings or get_settings()
    validate_runtime_jwt_configuration(settings)
    configure_logging(settings)

    engine = create_database_engine(settings.database_url, echo=settings.database_echo)
    session_factory = create_session_factory(engine)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        logger.info(
            "Starting %s v%s in %s environment",
            settings.app_name,
            settings.app_version,
            settings.environment,
        )
        try:
            init_db(app.state.engine)
            logger.info(
                "Database initialized at %s",
                mask_database_url(settings.database_url),
            )
            yield
        finally:
            dispose_engine(app.state.engine)
            logger.info("Database connections disposed")
            logger.info("Shutting down %s", settings.app_name)

    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        debug=settings.debug,
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.engine = engine
    app.state.session_factory = session_factory
    app.state.auth_rate_limiter = InMemoryRateLimiter(
        max_requests=settings.auth_rate_limit_max_requests,
        window_seconds=settings.auth_rate_limit_window_seconds,
    )

    @app.exception_handler(StarletteHTTPException)
    async def http_exception_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        return _error_response(
            exc.status_code,
            str(exc.detail),
            request.url.path,
            headers=exc.headers,
        )

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
        return _error_response(
            status_code=422,
            message="Request validation failed",
            path=request.url.path,
            details=jsonable_encoder(_sanitize_validation_errors(exc.errors())),
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled error while processing %s %s", request.method, request.url.path)
        return _error_response(500, "Internal server error", request.url.path)

    app.include_router(health.router)
    app.include_router(doctors.router)
    app.include_router(auth.router)
    app.include_router(users.router)
    app.include_router(users.auth_profile_router)
    logger.debug("Application configured with settings: %s", settings.model_dump())
    return app


app = create_app()
