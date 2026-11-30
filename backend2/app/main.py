import logging
from contextlib import asynccontextmanager
from datetime import time

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import Base, SessionLocal, engine, ensure_attendance_location_columns, ensure_shift_columns, get_db
from app.models import Role, Shift, SystemSetting, User
from app.routes import auth, employee, manager, shifts
from app.security import hash_password

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(bind=engine)
    ensure_attendance_location_columns()
    ensure_shift_columns()
    settings = get_settings()
    with SessionLocal() as db:
        if db.get(SystemSetting, "attendance_grace_period_minutes") is None:
            db.add(SystemSetting(key="attendance_grace_period_minutes", value="10"))
        default_shifts = [
            ("Shift 1", time(9, 30), time(18, 0)),
            ("Shift 2", time(10, 0), time(18, 30)),
            ("Shift 3", time(14, 0), time(23, 0)),
        ]
        for name, start_time, end_time in default_shifts:
            if db.scalar(select(Shift).where(Shift.shift_name == name)) is None:
                db.add(Shift(shift_name=name, start_time=start_time, end_time=end_time))
        db.commit()
        shift_one = db.scalar(select(Shift).where(Shift.shift_name == "Shift 1"))
        if shift_one is not None:
            employees = db.scalars(select(User).where(User.role == Role.employee)).all()
            valid_shift_ids = {shift.id for shift in db.scalars(select(Shift)).all()}
            for employee in employees:
                if employee.shift_id not in valid_shift_ids:
                    employee.shift_id = shift_one.id
            db.commit()
    if settings.bootstrap_manager_email and settings.bootstrap_manager_password:
        with SessionLocal() as db:
            email = settings.bootstrap_manager_email.lower()
            user = db.scalar(select(User).where(User.email == email))
            if user is None:
                password = settings.bootstrap_manager_password.get_secret_value()
                if len(password) < 12:
                    raise RuntimeError("BOOTSTRAP_MANAGER_PASSWORD must be at least 12 characters")
                if db.scalar(select(User.id).where(User.employee_code == "HR-ADMIN")):
                    raise RuntimeError("Employee code HR-ADMIN is already in use")
                db.add(
                    User(
                        email=email,
                        password_hash=hash_password(password),
                        full_name=settings.bootstrap_manager_name,
                        employee_code="HR-ADMIN",
                        department="People",
                        role=Role.manager,
                    )
                )
                db.commit()
            elif user.role != Role.manager:
                raise RuntimeError(
                    "BOOTSTRAP_MANAGER_EMAIL belongs to an employee; configure a new manager email"
                )
    yield
    engine.dispose()


app = FastAPI(title="Employee Attendance API", version="1.0.0", lifespan=lifespan)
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
    return JSONResponse(status_code=500, content={"detail": "Internal server error"})


@app.get("/health")
def health(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    return {"status": "ok"}


app.include_router(auth.router)
app.include_router(employee.router)
app.include_router(manager.router)
app.include_router(shifts.router)
