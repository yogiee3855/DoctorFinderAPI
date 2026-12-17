from datetime import datetime
from decimal import Decimal
from types import SimpleNamespace

import pytest
from fastapi import Depends
from fastapi.testclient import TestClient
from sqlalchemy import Engine, event, inspect, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.db import (
    create_database_engine,
    create_session_factory,
    dispose_engine,
    get_db,
    init_db,
)
from app.main import create_app
from app.models import Doctor

EXPECTED_COLUMNS = {
    "id",
    "full_name",
    "specialization",
    "clinic_name",
    "city",
    "consultation_fee",
    "years_of_experience",
    "clinic_address",
    "clinic_phone",
    "clinic_email",
    "clinic_website",
    "biography",
    "languages",
    "created_at",
}


def build_doctor(**overrides) -> Doctor:
    values = {
        "full_name": "Dr. Jane Doe",
        "specialization": "Cardiology",
        "clinic_name": "City Heart Clinic",
        "city": "Lisbon",
        "consultation_fee": Decimal("120.50"),
        "years_of_experience": 12,
    }
    values.update(overrides)
    return Doctor(**values)


def test_database_engine_creation(database_url: str):
    engine = create_database_engine(database_url)
    try:
        assert isinstance(engine, Engine)
        assert engine.url.database == make_url(database_url).database
        assert engine.dialect.name == "sqlite"

        with engine.connect() as connection:
            assert connection.execute(text("SELECT 1")).scalar_one() == 1
    finally:
        engine.dispose()


def test_table_initialization(db_engine: Engine):
    inspector = inspect(db_engine)

    assert "doctors" in inspector.get_table_names()
    columns = {column["name"] for column in inspector.get_columns("doctors")}
    assert columns == EXPECTED_COLUMNS

    primary_key = inspector.get_pk_constraint("doctors")
    assert primary_key["constrained_columns"] == ["id"]


def test_doctor_record_insertion_and_retrieval(db_session: Session):
    doctor = build_doctor()
    db_session.add(doctor)
    db_session.commit()
    db_session.refresh(doctor)

    assert doctor.id is not None
    assert isinstance(doctor.created_at, datetime)

    stored = db_session.scalars(
        select(Doctor).where(Doctor.full_name == "Dr. Jane Doe")
    ).one()

    assert stored.id == doctor.id
    assert stored.full_name == "Dr. Jane Doe"
    assert stored.specialization == "Cardiology"
    assert stored.clinic_name == "City Heart Clinic"
    assert stored.city == "Lisbon"
    assert stored.consultation_fee == Decimal("120.50")
    assert stored.years_of_experience == 12


def test_doctor_required_fields_are_enforced(db_session: Session):
    db_session.add(Doctor(full_name="Dr. Missing Fields"))

    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_doctor_record_persists_after_reconnecting(database_url: str):
    first_engine = create_database_engine(database_url)
    try:
        init_db(first_engine)
        first_factory = create_session_factory(first_engine)
        with first_factory() as session:
            session.add(build_doctor(full_name="Dr. Persistent"))
            session.commit()
    finally:
        first_engine.dispose()

    second_engine = create_database_engine(database_url)
    try:
        second_factory = create_session_factory(second_engine)
        with second_factory() as session:
            stored = session.scalars(
                select(Doctor).where(Doctor.full_name == "Dr. Persistent")
            ).one()
            assert stored.city == "Lisbon"
    finally:
        second_engine.dispose()


def test_session_factory_and_session_close(db_engine: Engine):
    session_factory = create_session_factory(db_engine)

    with session_factory() as session:
        session.add(build_doctor())
        session.commit()
        assert session.scalars(select(Doctor)).one().full_name == "Dr. Jane Doe"

    assert not session.in_transaction()


def test_get_db_dependency_yields_and_closes_session(db_engine: Engine):
    session_factory = create_session_factory(db_engine)
    request = SimpleNamespace(
        app=SimpleNamespace(state=SimpleNamespace(session_factory=session_factory))
    )

    dependency = get_db(request)
    session = next(dependency)

    try:
        assert isinstance(session, Session)
        assert session.scalars(select(Doctor)).all() == []
    finally:
        with pytest.raises(StopIteration):
            next(dependency)


def test_get_db_dependency_in_route_and_closes_after_request(settings: Settings):
    app = create_app(settings)
    original_factory = app.state.session_factory
    closed_sessions: list[Session] = []

    def tracking_factory():
        session = original_factory()
        original_close = session.close

        def tracked_close():
            closed_sessions.append(session)
            original_close()

        session.close = tracked_close
        return session

    app.state.session_factory = tracking_factory

    @app.get("/db-check")
    def db_check(db: Session = Depends(get_db)):
        return {"doctor_count": len(db.scalars(select(Doctor)).all())}

    with TestClient(app) as client:
        response = client.get("/db-check")

    assert response.status_code == 200
    assert response.json() == {"doctor_count": 0}
    assert len(closed_sessions) == 1


def test_lifespan_initializes_database_and_disposes_on_shutdown(settings: Settings):
    app = create_app(settings)
    disposed = []
    event.listen(app.state.engine, "engine_disposed", lambda *_args: disposed.append(True))

    with TestClient(app):
        assert "doctors" in inspect(app.state.engine).get_table_names()

    assert disposed == [True]


def test_dispose_engine_releases_connections(database_url: str):
    engine = create_database_engine(database_url)

    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))

    dispose_engine(engine)
    assert engine.pool.checkedout() == 0


def test_database_url_read_from_environment(monkeypatch, database_url: str):
    monkeypatch.setenv("DATABASE_URL", database_url)
    settings = Settings(_env_file=None)

    assert settings.database_url == database_url


def test_empty_database_url_is_rejected(monkeypatch):
    from pydantic import ValidationError

    monkeypatch.setenv("DATABASE_URL", "   ")

    with pytest.raises(ValidationError):
        Settings(_env_file=None)
