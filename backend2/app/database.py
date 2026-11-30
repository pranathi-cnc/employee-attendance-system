from collections.abc import Generator

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import get_settings


class Base(DeclarativeBase):
    pass


engine = create_engine(get_settings().database_url, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def ensure_attendance_location_columns() -> None:
    inspector = inspect(engine)
    if "attendance" not in inspector.get_table_names():
        return

    existing = {column["name"] for column in inspector.get_columns("attendance")}
    missing = [
        "check_in_latitude",
        "check_in_longitude",
        "check_out_latitude",
        "check_out_longitude",
    ]
    missing = [column for column in missing if column not in existing]
    if not missing:
        return

    if engine.dialect.name == "postgresql":
        definitions = "DOUBLE PRECISION"
    elif engine.dialect.name == "sqlite":
        definitions = "REAL"
    else:
        definitions = "FLOAT"

    with engine.begin() as connection:
        for column in missing:
            connection.execute(
                text(f"ALTER TABLE attendance ADD COLUMN {column} {definitions}")
            )
