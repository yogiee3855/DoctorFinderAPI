import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.db import create_database_engine, create_session_factory, init_db
from app.main import create_app


@pytest.fixture
def database_url(tmp_path) -> str:
    database_path = tmp_path / "test.db"
    return f"sqlite:///{database_path.as_posix()}"


@pytest.fixture
def settings(database_url: str) -> Settings:
    return Settings(_env_file=None, database_url=database_url)


@pytest.fixture
def client(settings: Settings):
    app = create_app(settings)
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def db_engine(database_url: str):
    engine = create_database_engine(database_url)
    init_db(engine)
    try:
        yield engine
    finally:
        engine.dispose()


@pytest.fixture
def db_session(db_engine):
    session_factory = create_session_factory(db_engine)
    with session_factory() as session:
        yield session
