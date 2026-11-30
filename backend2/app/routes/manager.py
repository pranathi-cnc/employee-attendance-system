from datetime import datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from jose import JWTError, jwt
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.attendance import attendance_view, record_attendance
from app.config import get_settings
from app.database import get_db
from app.identity import get_face_provider, read_image_upload
from app.models import Attendance, Role, User
from app.schemas import AttendanceView, IdentifiedEmployeeView, RecognitionResponse
from app.security import ALGORITHM, require_role

router = APIRouter(prefix="/api/attendance", tags=["attendance"])
manager_user = Depends(require_role(Role.manager))
employee_user = Depends(require_role(Role.employee))


def attendance_location(
    latitude: float | None,
    longitude: float | None,
) -> tuple[float | None, float | None]:
    if (latitude is None) != (longitude is None):
        raise HTTPException(status_code=422, detail="Latitude and longitude must be provided together")
    if latitude is not None and not (-90 <= latitude <= 90):
        raise HTTPException(status_code=422, detail="Latitude must be between -90 and 90")
    if longitude is not None and not (-180 <= longitude <= 180):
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
    return [attendance_view(record, record.employee) for record in records]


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
    return [attendance_view(record, employee) for record in records]
