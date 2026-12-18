import sqlite3

from alembic import command
from fastapi.testclient import TestClient
from sqlalchemy import inspect, select

from app.core.config import Settings
from app.db import (
    create_alembic_config,
    create_database_engine,
    create_session_factory,
    downgrade_database,
    upgrade_database,
)
from app.main import create_app
from app.models import Doctor

M4_COLUMNS = {
    "id",
    "full_name",
    "specialization",
    "clinic_name",
    "city",
    "consultation_fee",
    "years_of_experience",
    "created_at",
}
PROFILE_COLUMNS = {
    "clinic_address",
    "clinic_phone",
    "clinic_email",
    "clinic_website",
    "biography",
    "languages",
}
USER_COLUMNS = {
    "id",
    "email",
    "full_name",
    "hashed_password",
    "role",
    "created_at",
}
REFRESH_TOKEN_COLUMNS = {
    "id",
    "jti",
    "user_id",
    "expires_at",
    "revoked_at",
    "created_at",
}


def create_m4_database(path) -> None:
    connection = sqlite3.connect(path)
    connection.executescript(
        """
        CREATE TABLE doctors (
            id INTEGER NOT NULL PRIMARY KEY AUTOINCREMENT,
            full_name VARCHAR(255) NOT NULL,
            specialization VARCHAR(150) NOT NULL,
            clinic_name VARCHAR(255) NOT NULL,
            city VARCHAR(120) NOT NULL,
            consultation_fee NUMERIC(10, 2) NOT NULL,
            years_of_experience INTEGER NOT NULL,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL
        );
        INSERT INTO doctors (
            full_name, specialization, clinic_name, city,
            consultation_fee, years_of_experience
        ) VALUES (
            'Dr. Existing', 'Cardiology', 'Old Clinic', 'Lisbon', 120.50, 12
        );
        """
    )
    connection.commit()
    connection.close()


def test_upgrade_m4_database_adds_profile_columns_and_preserves_doctors(tmp_path):
    database_path = tmp_path / "m4.db"
    create_m4_database(database_path)
    database_url = f"sqlite:///{database_path.as_posix()}"
    engine = create_database_engine(database_url)

    try:
        upgrade_database(engine)

        inspector = inspect(engine)
        assert "users" in inspector.get_table_names()
        assert "refresh_tokens" in inspector.get_table_names()
        columns = {column["name"] for column in inspector.get_columns("doctors")}
        assert columns == M4_COLUMNS | PROFILE_COLUMNS
        user_columns = {
            column["name"] for column in inspector.get_columns("users")
        }
        assert user_columns == USER_COLUMNS
        refresh_token_columns = {
            column["name"]
            for column in inspector.get_columns("refresh_tokens")
        }
        assert refresh_token_columns == REFRESH_TOKEN_COLUMNS

        session_factory = create_session_factory(engine)
        with session_factory() as session:
            doctor = session.scalars(select(Doctor)).one()
            assert doctor.full_name == "Dr. Existing"
            assert doctor.city == "Lisbon"
            assert doctor.years_of_experience == 12
            assert doctor.clinic_address is None
            assert doctor.clinic_phone is None
            assert doctor.clinic_email is None
            assert doctor.clinic_website is None
            assert doctor.biography is None
            assert doctor.languages is None
    finally:
        engine.dispose()


def test_fresh_database_upgrade_creates_complete_m5_schema(tmp_path):
    database_path = tmp_path / "fresh.db"
    database_url = f"sqlite:///{database_path.as_posix()}"
    engine = create_database_engine(database_url)

    try:
        upgrade_database(engine)

        inspector = inspect(engine)
        assert "doctors" in inspector.get_table_names()
        assert "users" in inspector.get_table_names()
        assert "refresh_tokens" in inspector.get_table_names()
        assert "alembic_version" in inspector.get_table_names()
        columns = {column["name"] for column in inspector.get_columns("doctors")}
        assert columns == M4_COLUMNS | PROFILE_COLUMNS
        user_columns = {
            column["name"] for column in inspector.get_columns("users")
        }
        assert user_columns == USER_COLUMNS
        refresh_token_columns = {
            column["name"]
            for column in inspector.get_columns("refresh_tokens")
        }
        assert refresh_token_columns == REFRESH_TOKEN_COLUMNS

        session_factory = create_session_factory(engine)
        with session_factory() as session:
            session.add(
                Doctor(
                    full_name="Dr. Fresh",
                    specialization="Cardiology",
                    clinic_name="Fresh Clinic",
                    city="Porto",
                    consultation_fee=100,
                    years_of_experience=8,
                )
            )
            session.commit()
            assert session.scalars(select(Doctor)).one().full_name == "Dr. Fresh"
    finally:
        engine.dispose()


def test_repeated_migration_execution_is_idempotent(tmp_path):
    database_path = tmp_path / "repeated.db"
    create_m4_database(database_path)
    database_url = f"sqlite:///{database_path.as_posix()}"
    engine = create_database_engine(database_url)

    try:
        upgrade_database(engine)
        upgrade_database(engine)

        columns = {column["name"] for column in inspect(engine).get_columns("doctors")}
        assert columns == M4_COLUMNS | PROFILE_COLUMNS

        with sqlite3.connect(database_path) as connection:
            rows = connection.execute("SELECT full_name, city FROM doctors").fetchall()
        assert rows == [("Dr. Existing", "Lisbon")]
    finally:
        engine.dispose()


def test_downgrade_removes_profile_columns_and_preserves_records(tmp_path):
    database_path = tmp_path / "downgrade.db"
    create_m4_database(database_path)
    database_url = f"sqlite:///{database_path.as_posix()}"
    engine = create_database_engine(database_url)

    try:
        upgrade_database(engine)
        downgrade_database(engine, "base")

        table_names = inspect(engine).get_table_names()
        assert "users" not in table_names
        assert "refresh_tokens" not in table_names
        columns = {column["name"] for column in inspect(engine).get_columns("doctors")}
        assert columns == M4_COLUMNS

        with sqlite3.connect(database_path) as connection:
            rows = connection.execute(
                "SELECT full_name, specialization, city FROM doctors"
            ).fetchall()
        assert rows == [("Dr. Existing", "Cardiology", "Lisbon")]

        upgrade_database(engine)
        upgraded_tables = inspect(engine).get_table_names()
        assert "users" in upgraded_tables
        assert "refresh_tokens" in upgraded_tables
        columns = {column["name"] for column in inspect(engine).get_columns("doctors")}
        assert columns == M4_COLUMNS | PROFILE_COLUMNS
    finally:
        engine.dispose()


def test_fresh_database_downgrade_and_upgrade_round_trip(tmp_path):
    database_path = tmp_path / "roundtrip.db"
    database_url = f"sqlite:///{database_path.as_posix()}"
    engine = create_database_engine(database_url)

    try:
        upgrade_database(engine)
        downgrade_database(engine, "base")

        assert "users" not in inspect(engine).get_table_names()
        assert "refresh_tokens" not in inspect(engine).get_table_names()
        columns = {column["name"] for column in inspect(engine).get_columns("doctors")}
        assert columns == M4_COLUMNS

        upgrade_database(engine)
        upgraded_tables = inspect(engine).get_table_names()
        assert "users" in upgraded_tables
        assert "refresh_tokens" in upgraded_tables
        columns = {column["name"] for column in inspect(engine).get_columns("doctors")}
        assert columns == M4_COLUMNS | PROFILE_COLUMNS
    finally:
        engine.dispose()


def test_alembic_config_upgrades_using_explicit_database_url(tmp_path):
    database_path = tmp_path / "config_url.db"
    database_path.touch()
    database_url = f"sqlite:///{database_path.as_posix()}"

    config = create_alembic_config(database_url)
    command.upgrade(config, "head")

    engine = create_database_engine(database_url)
    try:
        columns = {column["name"] for column in inspect(engine).get_columns("doctors")}
        assert columns == M4_COLUMNS | PROFILE_COLUMNS
    finally:
        engine.dispose()


def test_application_startup_upgrades_m4_database_before_serving_requests(tmp_path):
    database_path = tmp_path / "startup_m4.db"
    create_m4_database(database_path)
    settings = Settings(
        _env_file=None,
        database_url=f"sqlite:///{database_path.as_posix()}",
    )
    app = create_app(settings)

    with TestClient(app) as client:
        startup_tables = inspect(app.state.engine).get_table_names()
        assert "users" in startup_tables
        assert "refresh_tokens" in startup_tables
        columns = {
            column["name"] for column in inspect(app.state.engine).get_columns("doctors")
        }
        assert columns == M4_COLUMNS | PROFILE_COLUMNS

        list_response = client.get("/doctors")
        assert list_response.status_code == 200
        body = list_response.json()
        assert len(body) == 1
        assert body[0]["full_name"] == "Dr. Existing"
        for field in PROFILE_COLUMNS:
            assert body[0][field] is None

        profile_response = client.get(f"/doctors/{body[0]['id']}/profile")
        assert profile_response.status_code == 200
        assert profile_response.json()["full_name"] == "Dr. Existing"
