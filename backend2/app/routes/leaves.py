from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.attendance import ATTENDANCE_TIMEZONE
from app.database import get_db
from app.models import LeaveRequest, LeaveStatus, Role, User
from app.schemas import LeaveDecision, LeaveRequestCreate, LeaveRequestView
from app.security import require_role

router = APIRouter(prefix="/api/leave-requests", tags=["leave requests"])
MAX_LEAVE_DAYS = 90
manager_user = Depends(require_role(Role.manager))
employee_user = Depends(require_role(Role.employee))


def _leave_view(request: LeaveRequest) -> LeaveRequestView:
    return LeaveRequestView(
        id=request.id,
        employee_id=request.employee_id,
        employee_name=request.employee.full_name,
        employee_code=request.employee.employee_code,
        start_date=request.start_date,
        end_date=request.end_date,
        request_type=request.request_type,
        reason=request.reason,
        status=request.status,
        manager_id=request.manager_id,
        manager_comment=request.manager_comment,
        created_at=request.created_at,
        decided_at=request.decided_at,
    )


def _overlapping_active_request(
    db: Session,
    employee_id: int,
    start_date,
    end_date,
    exclude_id: int | None = None,
) -> LeaveRequest | None:
    query = select(LeaveRequest).where(
        LeaveRequest.employee_id == employee_id,
        LeaveRequest.status.in_([LeaveStatus.pending, LeaveStatus.approved]),
        LeaveRequest.start_date <= end_date,
        LeaveRequest.end_date >= start_date,
    )
    if exclude_id is not None:
        query = query.where(LeaveRequest.id != exclude_id)
    return db.scalar(query)


@router.post("", response_model=LeaveRequestView, status_code=status.HTTP_201_CREATED)
def submit_leave_request(
    payload: LeaveRequestCreate,
    db: Session = Depends(get_db),
    employee: User = employee_user,
):
    today = datetime.now(ATTENDANCE_TIMEZONE).date()
    if payload.start_date < today:
        raise HTTPException(status_code=422, detail="Leave dates cannot be in the past")
    if payload.end_date < payload.start_date:
        raise HTTPException(status_code=422, detail="End date must be on or after the start date")
    if (payload.end_date - payload.start_date).days + 1 > MAX_LEAVE_DAYS:
        raise HTTPException(
            status_code=422,
            detail=f"A leave request cannot exceed {MAX_LEAVE_DAYS} consecutive days",
        )
    reason = payload.reason.strip()
    if len(reason) < 3:
        raise HTTPException(status_code=422, detail="Reason must contain at least 3 non-space characters")
    if _overlapping_active_request(
        db, employee.id, payload.start_date, payload.end_date
    ) is not None:
        raise HTTPException(
            status_code=409,
            detail="An active leave request already covers one or more of these dates",
        )

    request = LeaveRequest(
        employee_id=employee.id,
        start_date=payload.start_date,
        end_date=payload.end_date,
        request_type=payload.request_type,
        reason=reason,
        status=LeaveStatus.pending,
    )
    db.add(request)
    db.commit()
    db.refresh(request)
    return _leave_view(request)


@router.get("/me", response_model=list[LeaveRequestView])
def my_leave_requests(
    db: Session = Depends(get_db),
    employee: User = employee_user,
):
    requests = db.scalars(
        select(LeaveRequest)
        .where(LeaveRequest.employee_id == employee.id)
        .order_by(LeaveRequest.start_date.desc(), LeaveRequest.created_at.desc())
    ).all()
    return [_leave_view(request) for request in requests]


@router.get("", response_model=list[LeaveRequestView])
def all_leave_requests(
    db: Session = Depends(get_db),
    _: User = manager_user,
):
    requests = db.scalars(
        select(LeaveRequest)
        .order_by(LeaveRequest.status, LeaveRequest.start_date.desc(), LeaveRequest.created_at.desc())
    ).all()
    return [_leave_view(request) for request in requests]


def _decide(
    request_id: int,
    status_value: LeaveStatus,
    payload: LeaveDecision,
    db: Session,
    manager: User,
) -> LeaveRequestView:
    request = db.scalar(
        select(LeaveRequest)
        .where(LeaveRequest.id == request_id)
        .with_for_update()
    )
    if request is None:
        raise HTTPException(status_code=404, detail="Leave request not found")
    if request.status != LeaveStatus.pending:
        raise HTTPException(status_code=409, detail="Only pending leave requests can be decided")
    if status_value == LeaveStatus.approved and _overlapping_active_request(
        db,
        request.employee_id,
        request.start_date,
        request.end_date,
        exclude_id=request.id,
    ) is not None:
        raise HTTPException(
            status_code=409,
            detail="Another active leave request overlaps these dates",
        )

    request.status = status_value
    request.manager_id = manager.id
    request.manager_comment = payload.manager_comment.strip() if payload.manager_comment else None
    request.decided_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(request)
    return _leave_view(request)


@router.post("/{request_id}/approve", response_model=LeaveRequestView)
def approve_leave_request(
    request_id: int,
    payload: LeaveDecision,
    db: Session = Depends(get_db),
    manager: User = manager_user,
):
    return _decide(request_id, LeaveStatus.approved, payload, db, manager)


@router.post("/{request_id}/reject", response_model=LeaveRequestView)
def reject_leave_request(
    request_id: int,
    payload: LeaveDecision,
    db: Session = Depends(get_db),
    manager: User = manager_user,
):
    return _decide(request_id, LeaveStatus.rejected, payload, db, manager)
