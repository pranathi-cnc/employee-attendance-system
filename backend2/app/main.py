
import logging
from contextlib import asynccontextmanager
from datetime import time

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import (
    Base,
    SessionLocal,
    engine,
    ensure_attendance_location_columns,
    ensure_leave_request_columns,
    ensure_shift_columns,
    get_db,
)
from app.models import Role, Shift, SystemSetting, User
from app.routes import auth, employee, leaves, manager, shifts
from app.security import hash_password
from app.identity import get_face_provider

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(bind=engine)
    ensure_attendance_location_columns()
    ensure_shift_columns()
    ensure_leave_request_columns()

    get_face_provider()

    settings = get_settings()

    # Initialize default settings and shifts
    with SessionLocal() as db:
        if db.get(SystemSetting, "attendance_grace_period_minutes") is None:
            db.add(
                SystemSetting(
                    key="attendance_grace_period_minutes",
                    value="10",
                )
            )

        default_shifts = [
            ("Shift 1", time(9, 30), time(18, 0)),
            ("Shift 2", time(10, 0), time(18, 30)),
            ("Shift 3", time(14, 0), time(23, 0)),
        ]

        for name, start_time, end_time in default_shifts:
            existing_shift = db.scalar(
                select(Shift).where(Shift.shift_name == name)
            )

            if existing_shift is None:
                db.add(
                    Shift(
                        shift_name=name,
                        start_time=start_time,
                        end_time=end_time,
                    )
                )

        db.commit()

        # Assign Shift 1 to employees without a valid shift
        shift_one = db.scalar(
            select(Shift).where(Shift.shift_name == "Shift 1")
        )

        if shift_one is not None:
            employees = db.scalars(
                select(User).where(User.role == Role.employee)
            ).all()

            valid_shift_ids = {
                shift.id for shift in db.scalars(select(Shift)).all()
            }

            for employee in employees:
                if employee.shift_id not in valid_shift_ids:
                    employee.shift_id = shift_one.id

            db.commit()

    # Create or update the bootstrap manager
    if settings.bootstrap_manager_email and settings.bootstrap_manager_password:
        with SessionLocal() as db:
            email = settings.bootstrap_manager_email.lower()
            password = settings.bootstrap_manager_password.get_secret_value()
            manager_name = settings.bootstrap_manager_name

            if len(password) < 12:
                raise RuntimeError(
                    "BOOTSTRAP_MANAGER_PASSWORD must be at least 12 characters"
                )

            # Find the existing HR Admin account
            user = db.scalar(
                select(User).where(User.employee_code == "HR-ADMIN")
            )

            # Check whether the configured email belongs to another user
            email_user = db.scalar(
                select(User).where(User.email == email)
            )

            if email_user is not None and (
                user is None or email_user.id != user.id
            ):
                raise RuntimeError(
                    "BOOTSTRAP_MANAGER_EMAIL already belongs to another user"
                )

            if user is not None:
                # Update existing HR Admin credentials
                user.email = email
                user.full_name = manager_name
                user.password_hash = hash_password(password)
                user.role = Role.manager

                logger.info("Existing HR-ADMIN manager account updated")

            else:
                # Create HR Admin if it does not exist
                if email_user is not None:
                    if email_user.role != Role.manager:
                        raise RuntimeError(
                            "BOOTSTRAP_MANAGER_EMAIL belongs to an employee"
                        )

                    user = email_user
                    user.full_name = manager_name
                    user.password_hash = hash_password(password)

                else:
                    user = User(
                        email=email,
                        password_hash=hash_password(password),
                        full_name=manager_name,
                        employee_code="HR-ADMIN",
                        department="People",
                        role=Role.manager,
                    )
                    db.add(user)

                logger.info("HR-ADMIN manager account created")

            db.commit()

    yield

    engine.dispose()


app = FastAPI(
    title="Employee Attendance API",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.exception_handler(Exception)
async def unhandled_error_handler(_: Request, error: Exception):
    logger.exception("Unhandled API error", exc_info=error)
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error"},
    )


@app.get("/health")
def health(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    return {"status": "ok"}


app.include_router(auth.router)
app.include_router(employee.router)
app.include_router(manager.router)
app.include_router(shifts.router)
app.include_router(leaves.router)
