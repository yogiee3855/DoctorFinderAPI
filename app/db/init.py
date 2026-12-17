from sqlalchemy import Engine

from app.db.migrations import upgrade_database


def init_db(engine: Engine) -> None:
    """Bring the database schema up to date using Alembic migrations."""
    upgrade_database(engine)
