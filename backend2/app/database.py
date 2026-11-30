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


def ensure_shift_columns() -> None:
    if "users" in inspect(engine).get_table_names():
        existing = {column["name"] for column in inspect(engine).get_columns("users")}
        if "shift_id" not in existing:
            type_name = "INTEGER" if engine.dialect.name in {"postgresql", "sqlite"} else "INT"
            with engine.begin() as connection:
                connection.execute(text(f"ALTER TABLE users ADD COLUMN shift_id {type_name}"))

    inspector = inspect(engine)
    if "attendance" not in inspector.get_table_names():
        return
    existing = {column["name"] for column in inspector.get_columns("attendance")}
    missing = {
        "applied_shift_id": "INTEGER",
        "scheduled_start_time": "TIME",
        "scheduled_end_time": "TIME",
        "attendance_status": "VARCHAR(40)",
    }
    with engine.begin() as connection:
        for column, type_name in missing.items():
            if column not in existing:
                connection.execute(text(f"ALTER TABLE attendance ADD COLUMN {column} {type_name}"))
        if "attendance_status" in existing or "attendance_status" in missing:
            connection.execute(
                text(
                    """
                    UPDATE attendance
                    SET attendance_status =
                        CASE
                            WHEN check_out_at IS NULL THEN 'Incomplete'
                            ELSE 'Present'
                        END
                    WHERE attendance_status IS NULL
                    """
                )
            )
