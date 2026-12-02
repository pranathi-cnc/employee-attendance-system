from datetime import date, datetime, time
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.models import AdjustmentStatus, LeaveStatus, Role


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
    shift_id: int | None = None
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
    shift_id: int | None = None
    shift_name: str | None = None
    photo_url: str | None
    created_at: datetime


class AttendanceView(BaseModel):
    id: int
    employee_id: int
    employee_name: str
    employee_code: str
    department: str
    work_date: date
    check_in_at: datetime | None
    check_out_at: datetime | None
    check_in_latitude: float | None
    check_in_longitude: float | None
    check_out_latitude: float | None
    check_out_longitude: float | None
    applied_shift_id: int | None
    scheduled_start_time: time | None
    scheduled_end_time: time | None
    attendance_status: str
    working_seconds: int
    source: str
    record_type: Literal["attendance", "leave", "wfh"] = "attendance"
    approved_leave: bool = False
    approved_wfh: bool = False
    leave_request_id: int | None = None
    leave_reason: str | None = None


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


class ShiftView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    shift_name: str
    start_time: time
    end_time: time
    created_at: datetime


class ShiftCreate(BaseModel):
    shift_name: str = Field(min_length=2, max_length=80)
    start_time: time
    end_time: time


class ShiftUpdate(BaseModel):
    shift_name: str = Field(min_length=2, max_length=80)
    start_time: time
    end_time: time


class ShiftAssignment(BaseModel):
    shift_id: int


class GracePeriodView(BaseModel):
    grace_period_minutes: int


class GracePeriodUpdate(BaseModel):
    grace_period_minutes: int = Field(ge=0, le=120)


class AdjustmentCreate(BaseModel):
    attendance_date: date
    requested_start_time: time
    requested_end_time: time
    reason: str = Field(min_length=3, max_length=500)


class AdjustmentDecision(BaseModel):
    manager_comment: str | None = Field(default=None, max_length=500)


class AdjustmentView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    employee_id: int
    employee_name: str | None = None
    employee_code: str | None = None
    attendance_date: date
    original_shift_id: int
    original_shift_name: str | None = None
    requested_start_time: time
    requested_end_time: time
    reason: str
    status: AdjustmentStatus
    manager_id: int | None
    manager_comment: str | None
    created_at: datetime
    decided_at: datetime | None


class LeaveRequestCreate(BaseModel):
    start_date: date
    end_date: date
    request_type: Literal["leave", "wfh"] = "leave"
    reason: str = Field(min_length=3, max_length=500)


class LeaveDecision(BaseModel):
    manager_comment: str | None = Field(default=None, max_length=500)


class LeaveRequestView(BaseModel):
    id: int
    employee_id: int
    employee_name: str
    employee_code: str
    start_date: date
    end_date: date
    request_type: Literal["leave", "wfh"]
    reason: str
    status: LeaveStatus
    manager_id: int | None
    manager_comment: str | None
    created_at: datetime
    decided_at: datetime | None
