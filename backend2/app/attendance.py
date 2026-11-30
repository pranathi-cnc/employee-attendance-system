from datetime import datetime, time
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import AdjustmentStatus, Attendance, ShiftAdjustment, SystemSetting, User
from app.schemas import AttendanceView

ATTENDANCE_TIMEZONE = ZoneInfo("Asia/Kolkata")


def get_grace_period(db: Session) -> int:
    setting = db.get(SystemSetting, "attendance_grace_period_minutes")
    if setting is None:
        return 10
    try:
        return max(0, min(120, int(setting.value)))
    except (TypeError, ValueError):
        return 10


def effective_schedule(db: Session, employee: User, work_date) -> tuple[int | None, time | None, time | None]:
    adjustment = db.scalar(
        select(ShiftAdjustment).where(
            ShiftAdjustment.employee_id == employee.id,
            ShiftAdjustment.attendance_date == work_date,
            ShiftAdjustment.status == AdjustmentStatus.approved,
        )
    )
    if adjustment is not None:
        return adjustment.original_shift_id, adjustment.requested_start_time, adjustment.requested_end_time
    if employee.shift is not None:
        return employee.shift_id, employee.shift.start_time, employee.shift.end_time
    return None, None, None


def attendance_status(
    db: Session,
    check_in_at: datetime,
    check_out_at: datetime | None,
    scheduled_start: time | None,
    scheduled_end: time | None,
) -> str:
    if check_out_at is None:
        return "Incomplete"
    grace = get_grace_period(db)
    from datetime import timedelta

    late = False
    early = False
    if scheduled_start is not None:
        scheduled_start_dt = check_in_at.replace(
            hour=scheduled_start.hour,
            minute=scheduled_start.minute,
            second=scheduled_start.second,
            microsecond=0,
        )
        late = check_in_at > scheduled_start_dt + timedelta(minutes=grace)
    if scheduled_end is not None:
        scheduled_end_dt = check_out_at.replace(
            hour=scheduled_end.hour,
            minute=scheduled_end.minute,
            second=scheduled_end.second,
            microsecond=0,
        )
        early = check_out_at < scheduled_end_dt - timedelta(minutes=grace)

    if late and early:
        return "Late and Early Departure"
    if late:
        return "Late"
    if early:
        return "Early Departure"
    return "Present"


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
        applied_shift_id, scheduled_start, scheduled_end = effective_schedule(db, employee, work_date)
        record = Attendance(
            employee_id=employee.id,
            work_date=work_date,
            check_in_at=now,
            check_in_latitude=latitude,
            check_in_longitude=longitude,
            applied_shift_id=applied_shift_id,
            scheduled_start_time=scheduled_start,
            scheduled_end_time=scheduled_end,
            attendance_status="Incomplete",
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
        applied_shift_id, scheduled_start, scheduled_end = effective_schedule(db, employee, work_date)
        record.applied_shift_id = applied_shift_id
        record.scheduled_start_time = scheduled_start
        record.scheduled_end_time = scheduled_end
        record.attendance_status = attendance_status(
            db, record.check_in_at, now, scheduled_start, scheduled_end
        )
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
        applied_shift_id=record.applied_shift_id,
        scheduled_start_time=record.scheduled_start_time,
        scheduled_end_time=record.scheduled_end_time,
        attendance_status=record.attendance_status or "Incomplete",
        working_seconds=max(seconds, 0),
        source=record.source,
    )
