from sqlalchemy import Engine

from app.db.base import Base


def init_db(engine: Engine) -> None:
    """Create all registered database tables if they do not exist."""
    import app.models  # noqa: F401

    Base.metadata.create_all(bind=engine)
