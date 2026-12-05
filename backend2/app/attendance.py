from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import (
    AdjustmentStatus,
    Attendance,
    LeaveRequest,
    LeaveStatus,
    ShiftAdjustment,
    SystemSetting,
    User,
)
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
        approved_leave = db.scalar(
            select(LeaveRequest.id).where(
                LeaveRequest.employee_id == employee.id,
                LeaveRequest.status == LeaveStatus.approved,
                LeaveRequest.request_type == "leave",
                LeaveRequest.start_date <= work_date,
                LeaveRequest.end_date >= work_date,
            )
        )
        if approved_leave is not None:
            raise HTTPException(
                status_code=409,
                detail="Attendance is not required on an approved leave date",
            )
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
    check_in_at = _local_time(record.check_in_at) if record.check_in_at else None
    check_out_at = _local_time(record.check_out_at) if record.check_out_at else None
    end = check_out_at or datetime.now(ATTENDANCE_TIMEZONE)
    seconds = int((end - check_in_at).total_seconds()) if check_in_at else 0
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


def attendance_with_approved_leave(
    db: Session,
    records: list[Attendance],
    employee_ids: set[int] | None = None,
) -> list[AttendanceView]:
    employee_ids = employee_ids or {record.employee_id for record in records}
    if not employee_ids:
        return []

    leave_requests = db.scalars(
        select(LeaveRequest)
        .where(
            LeaveRequest.employee_id.in_(employee_ids),
            LeaveRequest.status == LeaveStatus.approved,
        )
        .order_by(LeaveRequest.start_date, LeaveRequest.id)
    ).all()
    attendance_by_employee_date = {
        (record.employee_id, record.work_date): record for record in records
    }
    leave_by_employee_date = {}

    for leave in leave_requests:
        current_date = leave.start_date
        while current_date <= leave.end_date:
            key = (leave.employee_id, current_date)
            existing_attendance = attendance_by_employee_date.get(key)
            if isinstance(existing_attendance, Attendance):
                view = attendance_view(existing_attendance, existing_attendance.employee)
                if leave.request_type == "leave":
                    view.approved_leave = True
                else:
                    view.approved_wfh = True
                view.leave_request_id = leave.id
                view.leave_reason = leave.reason
                attendance_by_employee_date[key] = view
            elif existing_attendance is not None:
                continue
            else:
                existing_special = leave_by_employee_date.get(key)
                if existing_special is None or leave.request_type == "leave":
                    is_leave = leave.request_type == "leave"
                    leave_by_employee_date[key] = AttendanceView(
                        id=-leave.id,
                        employee_id=leave.employee_id,
                        employee_name=leave.employee.full_name,
                        employee_code=leave.employee.employee_code,
                        department=leave.employee.department,
                        work_date=current_date,
                        check_in_at=None,
                        check_out_at=None,
                        check_in_latitude=None,
                        check_in_longitude=None,
                        check_out_latitude=None,
                        check_out_longitude=None,
                        applied_shift_id=None,
                        scheduled_start_time=None,
                        scheduled_end_time=None,
                        attendance_status="On Leave" if is_leave else "Work From Home",
                        working_seconds=0,
                        source="leave" if is_leave else "wfh",
                        record_type="leave" if is_leave else "wfh",
                        approved_leave=is_leave,
                        approved_wfh=not is_leave,
                        leave_request_id=leave.id,
                        leave_reason=leave.reason,
                    )
            current_date += timedelta(days=1)

    views = []
    for record in records:
        existing = attendance_by_employee_date[(record.employee_id, record.work_date)]
        views.append(
            existing
            if isinstance(existing, AttendanceView)
            else attendance_view(record, record.employee)
        )
    views.extend(leave_by_employee_date.values())
    return sorted(
        views,
        key=lambda row: (
            row.work_date,
            row.check_in_at or datetime.min.replace(tzinfo=ATTENDANCE_TIMEZONE),
        ),
        reverse=True,
    )
