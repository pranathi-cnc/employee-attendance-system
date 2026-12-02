from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile, status
from pydantic import EmailStr, TypeAdapter, ValidationError
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.identity import get_face_provider, read_image_upload
from app.models import Attendance, LeaveRequest, Role, Shift, ShiftAdjustment, User
from app.schemas import EmployeeView
from app.security import hash_password, require_role

router = APIRouter(prefix="/api/employees", tags=["employees"])
manager_user = Depends(require_role(Role.manager))
email_adapter = TypeAdapter(EmailStr)


def _employee_view(employee: User) -> EmployeeView:
    return EmployeeView(
        id=employee.id,
        full_name=employee.full_name,
        employee_code=employee.employee_code,
        department=employee.department,
        shift_id=employee.shift_id,
        shift_name=employee.shift.shift_name if employee.shift else None,
        photo_url=f"/api/employees/{employee.id}/photo" if employee.photo else None,
        created_at=employee.created_at,
    )


@router.post("", response_model=EmployeeView, status_code=status.HTTP_201_CREATED)
async def register_employee(
    full_name: str = Form(...),
    employee_code: str = Form(...),
    department: str = Form(default="General"),
    email: str = Form(...),
    password: str = Form(...),
    shift_id: int = Form(...),
    photo: UploadFile = File(...),
    db: Session = Depends(get_db),
    _: User = manager_user,
):
    full_name = full_name.strip()
    employee_code = employee_code.strip()
    department = department.strip() or "General"
    email = email.strip()
    if not 2 <= len(full_name) <= 160:
        raise HTTPException(status_code=422, detail="Name must be between 2 and 160 characters")
    if not 1 <= len(employee_code) <= 40:
        raise HTTPException(status_code=422, detail="Employee code must be between 1 and 40 characters")
    if len(department) > 120:
        raise HTTPException(status_code=422, detail="Department must not exceed 120 characters")
    if not 1 <= len(password) <= 128:
        raise HTTPException(status_code=422, detail="Password must be between 1 and 128 characters")
    try:
        email = str(email_adapter.validate_python(email)).lower()
    except ValidationError as error:
        raise HTTPException(status_code=422, detail="A valid email address is required") from error
    if db.scalar(select(User.id).where(User.employee_code == employee_code)) is not None:
        raise HTTPException(status_code=409, detail="This employee code is already registered")
    if db.scalar(select(User.id).where(User.email == email)) is not None:
        raise HTTPException(status_code=409, detail="This email address is already registered")
    shift = db.get(Shift, shift_id)
    if shift is None:
        raise HTTPException(status_code=422, detail="A valid shift must be selected")

    image_bytes = await read_image_upload(photo)
    provider = get_face_provider()
    embedding = provider.embedding(image_bytes)
    employee = User(
        email=email,
        password_hash=hash_password(password),
        full_name=full_name,
        employee_code=employee_code,
        department=department,
        role=Role.employee,
        photo=image_bytes,
        photo_content_type=photo.content_type,
        face_embedding=provider.encrypt_embedding(embedding),
        shift_id=shift.id,
    )
    db.add(employee)
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        if db.scalar(select(User.id).where(User.email == email)) is not None:
            raise HTTPException(status_code=409, detail="This email address is already registered") from error
        if db.scalar(select(User.id).where(User.employee_code == employee_code)) is not None:
            raise HTTPException(status_code=409, detail="This employee code is already registered") from error
        raise HTTPException(status_code=409, detail="This employee code is already registered") from error
    db.refresh(employee)
    return _employee_view(employee)


@router.get("", response_model=list[EmployeeView])
def employees(db: Session = Depends(get_db), _: User = manager_user):
    rows = db.scalars(
        select(User)
        .where(User.role == Role.employee)
        .order_by(User.full_name, User.id)
    ).all()
    return [_employee_view(employee) for employee in rows]


@router.delete("/{employee_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_employee(
    employee_id: int,
    db: Session = Depends(get_db),
    _: User = manager_user,
):
    employee = db.get(User, employee_id)
    if employee is None or employee.role != Role.employee:
        raise HTTPException(status_code=404, detail="Employee not found")

    db.execute(delete(Attendance).where(Attendance.employee_id == employee_id))
    db.execute(delete(ShiftAdjustment).where(ShiftAdjustment.employee_id == employee_id))
    db.execute(delete(LeaveRequest).where(LeaveRequest.employee_id == employee_id))
    db.delete(employee)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{employee_id}/photo")
def employee_photo(
    employee_id: int,
    db: Session = Depends(get_db),
    _: User = manager_user,
):
    employee = db.get(User, employee_id)
    if employee is None or employee.role != Role.employee or employee.photo is None:
        raise HTTPException(status_code=404, detail="Employee photo not found")
    return Response(
        content=employee.photo,
        media_type=employee.photo_content_type or "application/octet-stream",
        headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"},
    )
