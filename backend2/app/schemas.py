from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.models import Role


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class UserView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    full_name: str
    email: EmailStr
    employee_code: str
    department: str
    role: Role
    created_at: datetime


class TokenView(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserView


class EmployeeView(BaseModel):
    id: int
    full_name: str
    employee_code: str
    department: str
    photo_url: str | None
    created_at: datetime


class AttendanceView(BaseModel):
    id: int
    employee_id: int
    employee_name: str
    employee_code: str
    department: str
    work_date: date
    check_in_at: datetime
    check_out_at: datetime | None
    check_in_latitude: float | None
    check_in_longitude: float | None
    check_out_latitude: float | None
    check_out_longitude: float | None
    working_seconds: int
    source: str


class RecognitionResponse(BaseModel):
    employee_id: int
    employee_name: str
    employee_code: str
    message: str
    attendance: AttendanceView


class IdentifiedEmployeeView(BaseModel):
    employee_id: int
    employee_name: str
    employee_code: str
    department: str
    recognition_token: str
