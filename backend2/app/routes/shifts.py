from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import AdjustmentStatus, Role, Shift, ShiftAdjustment, SystemSetting, User
from app.schemas import (
    AdjustmentCreate,
    AdjustmentDecision,
    AdjustmentView,
    GracePeriodUpdate,
    GracePeriodView,
    ShiftAssignment,
    ShiftCreate,
    ShiftUpdate,
    ShiftView,
)
from app.security import get_current_user, require_role

router = APIRouter(prefix="/api", tags=["shifts"])
manager_user = Depends(require_role(Role.manager))
employee_user = Depends(require_role(Role.employee))


def shift_view(shift: Shift) -> ShiftView:
    return ShiftView.model_validate(shift)


def adjustment_view(request: ShiftAdjustment) -> AdjustmentView:
    return AdjustmentView(
        id=request.id,
        employee_id=request.employee_id,
        employee_name=request.employee.full_name,
        employee_code=request.employee.employee_code,
        attendance_date=request.attendance_date,
        original_shift_id=request.original_shift_id,
        original_shift_name=request.original_shift.shift_name if request.original_shift else None,
        requested_start_time=request.requested_start_time,
        requested_end_time=request.requested_end_time,
        reason=request.reason,
        status=request.status,
        manager_id=request.manager_id,
        manager_comment=request.manager_comment,
        created_at=request.created_at,
        decided_at=request.decided_at,
    )


@router.get("/shifts", response_model=list[ShiftView])
def list_shifts(db: Session = Depends(get_db), _: User = manager_user):
    return [shift_view(row) for row in db.scalars(select(Shift).order_by(Shift.start_time)).all()]


@router.post("/shifts", response_model=ShiftView, status_code=status.HTTP_201_CREATED)
def create_shift(payload: ShiftCreate, db: Session = Depends(get_db), _: User = manager_user):
    if payload.start_time >= payload.end_time:
        raise HTTPException(status_code=422, detail="Shift start time must be earlier than end time")
    if db.scalar(select(Shift.id).where(Shift.shift_name == payload.shift_name.strip())):
        raise HTTPException(status_code=409, detail="A shift with this name already exists")
    shift = Shift(shift_name=payload.shift_name.strip(), start_time=payload.start_time, end_time=payload.end_time)
    db.add(shift)
    db.commit()
    db.refresh(shift)
    return shift_view(shift)


@router.put("/shifts/{shift_id}", response_model=ShiftView)
def update_shift(shift_id: int, payload: ShiftUpdate, db: Session = Depends(get_db), _: User = manager_user):
    if payload.start_time >= payload.end_time:
        raise HTTPException(status_code=422, detail="Shift start time must be earlier than end time")
    shift = db.get(Shift, shift_id)
    if shift is None:
        raise HTTPException(status_code=404, detail="Shift not found")
    duplicate = db.scalar(select(Shift.id).where(Shift.shift_name == payload.shift_name.strip(), Shift.id != shift_id))
    if duplicate:
        raise HTTPException(status_code=409, detail="A shift with this name already exists")
    shift.shift_name = payload.shift_name.strip()
    shift.start_time = payload.start_time
    shift.end_time = payload.end_time
    db.commit()
    db.refresh(shift)
    return shift_view(shift)


@router.get("/employees/{employee_id}/shift", response_model=ShiftView)
def employee_shift(employee_id: int, db: Session = Depends(get_db), _: User = manager_user):
    employee = db.get(User, employee_id)
    if employee is None or employee.role != Role.employee:
        raise HTTPException(status_code=404, detail="Employee not found")
    if employee.shift is None:
        raise HTTPException(status_code=409, detail="Employee has no assigned shift")
    return shift_view(employee.shift)


@router.get("/my-shift", response_model=ShiftView)
def my_shift(db: Session = Depends(get_db), employee: User = employee_user):
    if employee.shift is None:
        raise HTTPException(status_code=409, detail="No shift is assigned")
    return shift_view(employee.shift)


@router.put("/employees/{employee_id}/shift", response_model=ShiftView)
def assign_shift(employee_id: int, payload: ShiftAssignment, db: Session = Depends(get_db), _: User = manager_user):
    employee = db.get(User, employee_id)
    shift = db.get(Shift, payload.shift_id)
    if employee is None or employee.role != Role.employee:
        raise HTTPException(status_code=404, detail="Employee not found")
    if shift is None:
        raise HTTPException(status_code=404, detail="Shift not found")
    employee.shift_id = shift.id
    db.commit()
    db.refresh(employee)
    return shift_view(shift)


@router.get("/grace-period", response_model=GracePeriodView)
def get_grace_period(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    setting = db.get(SystemSetting, "attendance_grace_period_minutes")
    return GracePeriodView(grace_period_minutes=int(setting.value) if setting else 10)


@router.put("/grace-period", response_model=GracePeriodView)
def update_grace_period(payload: GracePeriodUpdate, db: Session = Depends(get_db), _: User = manager_user):
    setting = db.get(SystemSetting, "attendance_grace_period_minutes")
    if setting is None:
        setting = SystemSetting(key="attendance_grace_period_minutes", value=str(payload.grace_period_minutes))
        db.add(setting)
    else:
        setting.value = str(payload.grace_period_minutes)
    db.commit()
    return GracePeriodView(grace_period_minutes=payload.grace_period_minutes)


@router.post("/shift-adjustments", response_model=AdjustmentView, status_code=status.HTTP_201_CREATED)
def submit_adjustment(payload: AdjustmentCreate, db: Session = Depends(get_db), employee: User = employee_user):
    if payload.requested_start_time >= payload.requested_end_time:
        raise HTTPException(status_code=422, detail="Requested start time must be earlier than end time")
    if employee.shift is None:
        raise HTTPException(status_code=409, detail="No shift is assigned")
    active = db.scalar(
        select(ShiftAdjustment).where(
            ShiftAdjustment.employee_id == employee.id,
            ShiftAdjustment.attendance_date == payload.attendance_date,
            ShiftAdjustment.status.in_([AdjustmentStatus.pending, AdjustmentStatus.approved]),
        )
    )
    if active is not None:
        raise HTTPException(status_code=409, detail="An active shift adjustment already exists for this date")
    request = ShiftAdjustment(
        employee_id=employee.id,
        attendance_date=payload.attendance_date,
        original_shift_id=employee.shift_id,
        requested_start_time=payload.requested_start_time,
        requested_end_time=payload.requested_end_time,
        reason=payload.reason.strip(),
    )
    db.add(request)
    db.commit()
    db.refresh(request)
    return adjustment_view(request)


@router.get("/my-shift-adjustments", response_model=list[AdjustmentView])
def my_adjustments(db: Session = Depends(get_db), employee: User = employee_user):
    rows = db.scalars(
        select(ShiftAdjustment)
        .where(ShiftAdjustment.employee_id == employee.id)
        .order_by(ShiftAdjustment.attendance_date.desc(), ShiftAdjustment.created_at.desc())
    ).all()
    return [adjustment_view(row) for row in rows]


@router.get("/shift-adjustments", response_model=list[AdjustmentView])
def all_adjustments(db: Session = Depends(get_db), _: User = manager_user):
    rows = db.scalars(
        select(ShiftAdjustment)
        .order_by(ShiftAdjustment.status, ShiftAdjustment.attendance_date.desc(), ShiftAdjustment.created_at.desc())
    ).all()
    return [adjustment_view(row) for row in rows]


@router.post("/shift-adjustments/{request_id}/approve", response_model=AdjustmentView)
def approve_adjustment(request_id: int, payload: AdjustmentDecision, db: Session = Depends(get_db), manager: User = manager_user):
    request = db.get(ShiftAdjustment, request_id)
    if request is None:
        raise HTTPException(status_code=404, detail="Shift adjustment request not found")
    if request.status != AdjustmentStatus.pending:
        raise HTTPException(status_code=409, detail="Only pending requests can be approved")
    request.status = AdjustmentStatus.approved
    request.manager_id = manager.id
    request.manager_comment = payload.manager_comment
    request.decided_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(request)
    return adjustment_view(request)


@router.post("/shift-adjustments/{request_id}/reject", response_model=AdjustmentView)
def reject_adjustment(request_id: int, payload: AdjustmentDecision, db: Session = Depends(get_db), manager: User = manager_user):
    request = db.get(ShiftAdjustment, request_id)
    if request is None:
        raise HTTPException(status_code=404, detail="Shift adjustment request not found")
    if request.status != AdjustmentStatus.pending:
        raise HTTPException(status_code=409, detail="Only pending requests can be rejected")
    request.status = AdjustmentStatus.rejected
    request.manager_id = manager.id
    request.manager_comment = payload.manager_comment
    request.decided_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(request)
    return adjustment_view(request)
