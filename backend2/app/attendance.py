from datetime import datetime
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Attendance, User
from app.schemas import AttendanceView

ATTENDANCE_TIMEZONE = ZoneInfo("Asia/Kolkata")


def _local_time(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        return value.replace(tzinfo=ATTENDANCE_TIMEZONE)
    return value.astimezone(ATTENDANCE_TIMEZONE)


def record_attendance(
    db: Session,
    employee: User,
    action: str,
    source: str,
    latitude: float | None = None,
    longitude: float | None = None,
) -> AttendanceView:
    now = datetime.now(ATTENDANCE_TIMEZONE)
    work_date = now.date()
    record = db.scalar(
        select(Attendance)
        .where(Attendance.employee_id == employee.id, Attendance.work_date == work_date)
        .with_for_update()
    )
    if action == "check_in":
        if record is not None:
            raise HTTPException(status_code=409, detail="This employee has already checked in today")
        record = Attendance(
            employee_id=employee.id,
            work_date=work_date,
            check_in_at=now,
            check_in_latitude=latitude,
            check_in_longitude=longitude,
            source=source,
        )
        db.add(record)
    elif action == "check_out":
        if record is None:
            raise HTTPException(status_code=409, detail="Check in before checking out")
        if record.check_out_at is not None:
            raise HTTPException(status_code=409, detail="This employee has already checked out today")
        record.check_out_at = now
        record.check_out_latitude = latitude
        record.check_out_longitude = longitude
    else:
        raise HTTPException(status_code=422, detail="Action must be check_in or check_out")

    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(status_code=409, detail="Attendance was already recorded today") from error
    db.refresh(record)
    return attendance_view(record, employee)


def attendance_view(record: Attendance, employee: User) -> AttendanceView:
    check_in_at = _local_time(record.check_in_at)
    check_out_at = _local_time(record.check_out_at) if record.check_out_at else None
    end = check_out_at or datetime.now(ATTENDANCE_TIMEZONE)
    seconds = int((end - check_in_at).total_seconds())
    return AttendanceView(
        id=record.id,
        employee_id=employee.id,
        employee_name=employee.full_name,
        employee_code=employee.employee_code,
        department=employee.department,
        work_date=record.work_date,
        check_in_at=check_in_at,
        check_out_at=check_out_at,
        check_in_latitude=record.check_in_latitude,
        check_in_longitude=record.check_in_longitude,
        check_out_latitude=record.check_out_latitude,
        check_out_longitude=record.check_out_longitude,
        working_seconds=max(seconds, 0),
        source=record.source,
    )
