import math
import re
from calendar import monthrange
from datetime import date, datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import StreamingResponse
from jose import JWTError, jwt
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.attendance import (
    attendance_with_approved_leave,
    record_attendance,
)
from app.config import get_settings
from app.database import get_db
from app.identity import get_face_provider, read_image_upload
from app.models import Attendance, Role, User
from app.schemas import (
    AttendanceView,
    IdentifiedEmployeeView,
    RecognitionResponse,
)
from app.security import ALGORITHM, require_role
from app.timesheets import build_timesheet

router = APIRouter(prefix="/api/attendance", tags=["attendance"])
manager_user = Depends(require_role(Role.manager))
employee_user = Depends(require_role(Role.employee))


def attendance_location(
    latitude: float | None,
    longitude: float | None,
) -> tuple[float | None, float | None]:
    if (latitude is None) != (longitude is None):
        raise HTTPException(status_code=422, detail="Latitude and longitude must be provided together")
    if latitude is not None and (not math.isfinite(latitude) or not (-90 <= latitude <= 90)):
        raise HTTPException(status_code=422, detail="Latitude must be between -90 and 90")
    if longitude is not None and (not math.isfinite(longitude) or not (-180 <= longitude <= 180)):
        raise HTTPException(status_code=422, detail="Longitude must be between -180 and 180")
    return latitude, longitude


@router.post("/identify", response_model=IdentifiedEmployeeView)
async def identify_employee(
    image: UploadFile = File(...),
    db: Session = Depends(get_db),
    manager: User = manager_user,
):
    image_bytes = await read_image_upload(image)
    enrolled_employees = db.scalars(
        select(User).where(
            User.role == Role.employee,
            User.face_embedding.is_not(None),
        )
    ).all()
    employee = get_face_provider().recognize(image_bytes, enrolled_employees)
    if employee is None:
        raise HTTPException(status_code=404, detail="No matching employee was found")

    recognition_token = jwt.encode(
        {
            "purpose": "attendance_recognition",
            "manager_id": str(manager.id),
            "employee_id": str(employee.id),
            "exp": datetime.now(timezone.utc) + timedelta(minutes=2),
        },
        get_settings().jwt_secret.get_secret_value(),
        algorithm=ALGORITHM,
    )
    return IdentifiedEmployeeView(
        employee_id=employee.id,
        employee_name=employee.full_name,
        employee_code=employee.employee_code,
        department=employee.department,
        recognition_token=recognition_token,
    )


@router.post("/record", response_model=RecognitionResponse)
def record_identified_attendance(
    action: Literal["check_in", "check_out"] = Form(...),
    recognition_token: str = Form(...),
    latitude: float | None = Form(default=None),
    longitude: float | None = Form(default=None),
    manager: User = Depends(require_role(Role.manager)),
    db: Session = Depends(get_db),
):
    try:
        payload = jwt.decode(
            recognition_token,
            get_settings().jwt_secret.get_secret_value(),
            algorithms=[ALGORITHM],
        )
        if (
            payload.get("purpose") != "attendance_recognition"
            or payload.get("manager_id") != str(manager.id)
        ):
            raise ValueError("Invalid recognition token")
        employee_id = int(payload["employee_id"])
    except (JWTError, KeyError, TypeError, ValueError) as error:
        raise HTTPException(
            status_code=401,
            detail="Employee recognition has expired; identify the employee again",
        ) from error

    employee = db.get(User, employee_id)
    if employee is None or employee.role != Role.employee:
        raise HTTPException(status_code=401, detail="Recognized employee is no longer available")

    latitude, longitude = attendance_location(latitude, longitude)
    attendance = record_attendance(db, employee, action, "camera", latitude, longitude)
    return RecognitionResponse(
        employee_id=employee.id,
        employee_name=employee.full_name,
        employee_code=employee.employee_code,
        message=f"{employee.full_name} checked {'in' if action == 'check_in' else 'out'} successfully",
        attendance=attendance,
    )


@router.post("/recognize", response_model=RecognitionResponse)
async def recognize_attendance(
    action: Literal["check_in", "check_out"] = Form(...),
    image: UploadFile = File(...),
    latitude: float | None = Form(default=None),
    longitude: float | None = Form(default=None),
    db: Session = Depends(get_db),
    _: User = manager_user,
):
    image_bytes = await read_image_upload(image)
    enrolled_employees = db.scalars(
        select(User).where(
            User.role == Role.employee,
            User.face_embedding.is_not(None),
        )
    ).all()
    employee = get_face_provider().recognize(image_bytes, enrolled_employees)
    if employee is None:
        raise HTTPException(status_code=404, detail="No matching employee was found")

    latitude, longitude = attendance_location(latitude, longitude)
    attendance = record_attendance(db, employee, action, "camera", latitude, longitude)
    return RecognitionResponse(
        employee_id=employee.id,
        employee_name=employee.full_name,
        employee_code=employee.employee_code,
        message=f"{employee.full_name} checked {'in' if action == 'check_in' else 'out'} successfully",
        attendance=attendance,
    )


@router.post("/me/identify", response_model=IdentifiedEmployeeView)
async def identify_self(
    image: UploadFile = File(...),
    db: Session = Depends(get_db),
    employee: User = employee_user,
):
    image_bytes = await read_image_upload(image)
    if employee.face_embedding is None:
        raise HTTPException(
            status_code=409,
            detail="Your account does not have an enrolled face; contact your manager",
        )
    match = get_face_provider().recognize(image_bytes, [employee])
    if match is None or match.id != employee.id:
        raise HTTPException(
            status_code=403,
            detail="The captured face does not match your signed-in account",
        )

    recognition_token = jwt.encode(
        {
            "purpose": "employee_attendance_recognition",
            "employee_id": str(employee.id),
            "exp": datetime.now(timezone.utc) + timedelta(minutes=2),
        },
        get_settings().jwt_secret.get_secret_value(),
        algorithm=ALGORITHM,
    )
    return IdentifiedEmployeeView(
        employee_id=employee.id,
        employee_name=employee.full_name,
        employee_code=employee.employee_code,
        department=employee.department,
        recognition_token=recognition_token,
    )


@router.post("/me/record", response_model=RecognitionResponse)
def record_self_attendance(
    action: Literal["check_in", "check_out"] = Form(...),
    recognition_token: str = Form(...),
    latitude: float = Form(...),
    longitude: float = Form(...),
    db: Session = Depends(get_db),
    employee: User = employee_user,
):
    try:
        payload = jwt.decode(
            recognition_token,
            get_settings().jwt_secret.get_secret_value(),
            algorithms=[ALGORITHM],
        )
        if (
            payload.get("purpose") != "employee_attendance_recognition"
            or payload.get("employee_id") != str(employee.id)
        ):
            raise ValueError("Invalid recognition token")
    except (JWTError, KeyError, TypeError, ValueError) as error:
        raise HTTPException(
            status_code=401,
            detail="Your face identification has expired; identify yourself again",
        ) from error

    latitude, longitude = attendance_location(latitude, longitude)
    attendance = record_attendance(db, employee, action, "employee_camera", latitude, longitude)
    return RecognitionResponse(
        employee_id=employee.id,
        employee_name=employee.full_name,
        employee_code=employee.employee_code,
        message=f"You checked {'in' if action == 'check_in' else 'out'} successfully",
        attendance=attendance,
    )


@router.get("", response_model=list[AttendanceView])
def all_attendance(
    db: Session = Depends(get_db),
    _: User = manager_user,
):
    records = db.scalars(
        select(Attendance)
        .join(User)
        .where(User.role == Role.employee)
        .order_by(Attendance.work_date.desc(), Attendance.check_in_at.desc())
    ).all()
    employee_ids = set(
        db.scalars(select(User.id).where(User.role == Role.employee)).all()
    )
    return attendance_with_approved_leave(db, records, employee_ids)


@router.get("/me", response_model=list[AttendanceView])
def my_attendance(
    db: Session = Depends(get_db),
    employee: User = employee_user,
):
    records = db.scalars(
        select(Attendance)
        .where(Attendance.employee_id == employee.id)
        .order_by(Attendance.work_date.desc(), Attendance.check_in_at.desc())
    ).all()
    return attendance_with_approved_leave(db, records, {employee.id})


@router.get(
    "/me/timesheet",
    responses={
        200: {
            "content": {
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": {}
            }
        }
    },
)
def download_my_timesheet(
    month: int = Query(..., ge=1, le=12),
    year: int = Query(..., ge=1900, le=9999),
    db: Session = Depends(get_db),
    employee: User = employee_user,
):
    last_day = monthrange(year, month)[1]
    records = db.scalars(
        select(Attendance)
        .where(
            Attendance.employee_id == employee.id,
            Attendance.work_date >= date(year, month, 1),
            Attendance.work_date <= date(year, month, last_day),
        )
        .order_by(Attendance.work_date, Attendance.check_in_at)
    ).all()
    if not records:
        raise HTTPException(
            status_code=404,
            detail="No attendance records were found for the selected month",
        )

    filename_code = re.sub(r"[^A-Za-z0-9_-]", "_", employee.employee_code)
    month_name = date(year, month, 1).strftime("%B")
    filename = f"Timesheet_{filename_code}_{month_name}_{year}.xlsx"
    return StreamingResponse(
        build_timesheet(employee, records, month, year),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "private, no-store",
        },
    )
