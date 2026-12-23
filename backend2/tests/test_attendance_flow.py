import os
import tempfile
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from types import MethodType
from uuid import uuid4

import numpy as np
import pytest
from cryptography.fernet import Fernet
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, text
from zoneinfo import ZoneInfo

test_database = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = (
    f"sqlite+pysqlite:///{Path(test_database.name, 'attendance.db').as_posix()}"
)
os.environ["JWT_SECRET"] = "test-secret-with-more-than-thirty-two-characters"
os.environ["FACE_ENCRYPTION_KEY"] = Fernet.generate_key().decode()
os.environ["BOOTSTRAP_MANAGER_EMAIL"] = "manager@example.com"
os.environ["BOOTSTRAP_MANAGER_PASSWORD"] = "test-manager-password"

from app.database import SessionLocal, ensure_leave_request_columns
from app.attendance import attendance_status
from app import identity
from app.identity import FaceRecognitionProvider
from app.main import app
from app.models import Attendance, Role, User
from app.security import create_access_token, verify_password


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client


def test_face_provider_is_lazy():
    provider = FaceRecognitionProvider()
    assert provider.analysis is None


def test_face_provider_is_shared():
    identity._face_provider = None
    first = identity.get_face_provider()
    second = identity.get_face_provider()
    assert first is second


def test_employee_registration_and_attendance_recognition(client: TestClient, monkeypatch):
    provider = object.__new__(FaceRecognitionProvider)

    def embedding(self, image_bytes):
        vectors = {
            b"employee-one-photo": [1.0, 0.0, 0.0],
            b"employee-two-photo": [0.0, 1.0, 0.0],
            b"employee-one-live": [0.99, 0.01, 0.0],
            b"employee-two-live": [0.01, 0.99, 0.0],
            b"employee-three-photo": [0.0, 0.0, 1.0],
            b"employee-three-live": [0.01, 0.01, 0.99],
            b"unknown-face": [-1.0, 0.0, 0.0],
        }
        if image_bytes == b"no-face":
            raise HTTPException(status_code=422, detail="No face was found in the image")
        return np.asarray(vectors[image_bytes], dtype=np.float32)

    provider.embedding = MethodType(embedding, provider)
    monkeypatch.setattr("app.routes.employee.get_face_provider", lambda: provider)
    monkeypatch.setattr("app.routes.manager.get_face_provider", lambda: provider)

    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/api/employees").status_code == 401
    assert client.post("/api/attendance/recognize", data={"action": "check_in"}).status_code == 401

    manager_login = client.post(
        "/api/auth/login",
        json={"email": "manager@example.com", "password": "test-manager-password"},
    )
    assert manager_login.status_code == 200
    manager_headers = {"Authorization": f"Bearer {manager_login.json()['access_token']}"}

    def register(
        name,
        code,
        image,
        content_type="image/jpeg",
        email=None,
        password="employee-password",
    ):
        default_shift = client.get("/api/shifts", headers=manager_headers).json()[0]
        return client.post(
            "/api/employees",
            headers=manager_headers,
            data={
                "full_name": name,
                "employee_code": code,
                "department": "Design",
                "email": email or f"{code.lower()}@example.com",
                "password": password,
                "shift_id": str(default_shift["id"]),
            },
            files={"photo": ("employee.jpg", image, content_type)},
        )

    first = register("Taylor Employee", "EMP-100", b"employee-one-photo")
    second = register("Jordan Employee", "EMP-200", b"employee-two-photo")
    assert first.status_code == 201
    assert second.status_code == 201
    assert "face_embedding" not in first.json()
    assert "photo" not in first.json()

    assert register("No Face", "EMP-300", b"no-face").status_code == 422
    assert register("Bad type", "EMP-300", b"not an image", "text/plain").status_code == 415
    assert register("Too large", "EMP-300", b"x" * (6 * 1024 * 1024 + 1)).status_code == 413
    missing_email = client.post(
        "/api/employees",
        headers=manager_headers,
        data={
            "full_name": "Missing Email",
            "employee_code": "EMP-300",
            "password": "employee-password",
        },
        files={"photo": ("employee.jpg", b"employee-one-photo", "image/jpeg")},
    )
    assert missing_email.status_code == 422
    missing_password = client.post(
        "/api/employees",
        headers=manager_headers,
        data={
            "full_name": "Missing Password",
            "employee_code": "EMP-300",
            "email": "missing-password@example.com",
        },
        files={"photo": ("employee.jpg", b"employee-one-photo", "image/jpeg")},
    )
    assert missing_password.status_code == 422
    assert register("Bad email", "EMP-300", b"employee-one-photo", email="invalid").status_code == 422
    assert register(
        "Duplicate email",
        "EMP-300",
        b"employee-one-photo",
        email=" EMP-100@EXAMPLE.COM ",
    ).status_code == 409
    assert register("Duplicate", "EMP-100", b"employee-one-photo").status_code == 409

    people = client.get("/api/employees", headers=manager_headers).json()
    assert [person["employee_code"] for person in people] == ["EMP-200", "EMP-100"]
    assert all(person["shift_id"] is not None for person in people)
    employee_one = next(person for person in people if person["employee_code"] == "EMP-100")
    photo_response = client.get(employee_one["photo_url"], headers=manager_headers)
    assert photo_response.content == b"employee-one-photo"
    assert photo_response.headers["content-type"] == "image/jpeg"
    assert client.get(employee_one["photo_url"]).status_code == 401

    def recognize(action, image, latitude=12.9716, longitude=77.5946):
        data = {"action": action}
        if latitude is not None:
            data["latitude"] = str(latitude)
        if longitude is not None:
            data["longitude"] = str(longitude)
        return client.post(
            "/api/attendance/recognize",
            headers=manager_headers,
            data=data,
            files={"image": ("camera.jpg", image, "image/jpeg")},
        )

    assert recognize("check_in", b"unknown-face").status_code == 404
    assert client.get("/api/attendance", headers=manager_headers).json() == []

    checked_in = recognize("check_in", b"employee-one-live", 0, 0)
    assert checked_in.status_code == 200
    result = checked_in.json()
    assert result["employee_name"] == "Taylor Employee"
    assert result["employee_code"] == "EMP-100"
    assert result["attendance"]["check_out_at"] is None
    assert result["attendance"]["check_in_at"].endswith("+05:30")
    assert result["attendance"]["work_date"]
    assert result["attendance"]["check_in_latitude"] == 0
    assert result["attendance"]["check_in_longitude"] == 0

    assert recognize("check_in", b"employee-one-live").status_code == 409
    assert recognize("check_out", b"employee-two-live").status_code == 409
    checked_out = recognize("check_out", b"employee-one-live", 12.9722, 77.5951)
    assert checked_out.status_code == 200
    assert checked_out.json()["attendance"]["check_out_at"] is not None
    assert checked_out.json()["attendance"]["check_out_latitude"] == 12.9722
    assert checked_out.json()["attendance"]["check_out_longitude"] == 77.5951
    assert recognize("check_out", b"employee-one-live").status_code == 409

    records = client.get("/api/attendance", headers=manager_headers)
    assert records.status_code == 200
    assert len(records.json()) == 1
    assert records.json()[0]["working_seconds"] >= 0

    shifts = client.get("/api/shifts", headers=manager_headers)
    assert shifts.status_code == 200
    assert [shift["shift_name"] for shift in shifts.json()] == ["Shift 1", "Shift 2", "Shift 3"]
    employee_two_shift = shifts.json()[1]
    assigned = client.put(
        f"/api/employees/{employee_one['id']}/shift",
        headers=manager_headers,
        json={"shift_id": employee_two_shift["id"]},
    )
    assert assigned.status_code == 200
    assert assigned.json()["id"] == employee_two_shift["id"]
    assert client.put(
        "/api/grace-period",
        headers=manager_headers,
        json={"grace_period_minutes": 10},
    ).status_code == 200
    with SessionLocal() as db:
        scheduled_start = time(9, 30)
        scheduled_end = time(18, 0)
        check_in = datetime(2026, 12, 1, 9, 38, tzinfo=timezone.utc)
        check_out = datetime(2026, 12, 1, 18, 8, tzinfo=timezone.utc)
        assert attendance_status(db, check_in, check_out, scheduled_start, scheduled_end) == "Present"

    assert client.post(
        "/api/attendance/identify",
        files={"image": ("camera.jpg", b"employee-two-live", "image/jpeg")},
    ).status_code == 401
    assert client.post(
        "/api/attendance/identify",
        headers=manager_headers,
        files={"image": ("camera.jpg", b"unknown-face", "image/jpeg")},
    ).status_code == 404
    identified = client.post(
        "/api/attendance/identify",
        headers=manager_headers,
        files={"image": ("camera.jpg", b"employee-two-live", "image/jpeg")},
    )
    assert identified.status_code == 200
    identity = identified.json()
    assert identity["employee_name"] == "Jordan Employee"
    assert identity["employee_code"] == "EMP-200"
    assert identity["department"] == "Design"

    recorded_in = client.post(
        "/api/attendance/record",
        headers=manager_headers,
        data={
            "action": "check_in",
            "recognition_token": identity["recognition_token"],
            "latitude": "12.9716",
            "longitude": "77.5946",
        },
    )
    assert recorded_in.status_code == 200
    assert recorded_in.json()["attendance"]["check_out_at"] is None
    assert recorded_in.json()["attendance"]["check_in_latitude"] == 12.9716
    assert recorded_in.json()["attendance"]["check_in_longitude"] == 77.5946
    recorded_out = client.post(
        "/api/attendance/record",
        headers=manager_headers,
        data={
            "action": "check_out",
            "recognition_token": identity["recognition_token"],
            "latitude": "12.9716",
            "longitude": "77.5946",
        },
    )
    assert recorded_out.status_code == 200
    assert recorded_out.json()["attendance"]["check_out_at"] is not None
    assert client.post(
        "/api/attendance/record",
        headers=manager_headers,
        data={"action": "check_out", "recognition_token": "invalid-token"},
    ).status_code == 401

    with SessionLocal() as db:
        employee = db.get(User, employee_one["id"])
        assert employee.email == "emp-100@example.com"
        assert employee.role.value == "employee"
        assert employee.password_hash != "employee-password"
        assert verify_password("employee-password", employee.password_hash)

    employee_login = client.post(
        "/api/auth/login",
        json={"email": "EMP-100@EXAMPLE.COM", "password": "employee-password"},
    )
    assert employee_login.status_code == 200
    employee_headers = {"Authorization": f"Bearer {employee_login.json()['access_token']}"}
    assert client.get("/api/attendance/me", headers=manager_headers).status_code == 403
    assert client.get("/api/attendance", headers=employee_headers).status_code == 403
    assert client.post(
        "/api/attendance/identify",
        headers=employee_headers,
        files={"image": ("camera.jpg", b"employee-two-live", "image/jpeg")},
    ).status_code == 403
    assert client.post(
        "/api/attendance/record",
        headers=employee_headers,
        data={"action": "check_in", "recognition_token": identity["recognition_token"]},
    ).status_code == 403
    personal_history = client.get("/api/attendance/me", headers=employee_headers)
    assert personal_history.status_code == 200
    assert len(personal_history.json()) == 1
    assert personal_history.json()[0]["employee_code"] == "EMP-100"

    employee_two_login = client.post(
        "/api/auth/login",
        json={"email": "EMP-200@EXAMPLE.COM", "password": "employee-password"},
    )
    employee_two_headers = {"Authorization": f"Bearer {employee_two_login.json()['access_token']}"}
    adjustment = client.post(
        "/api/shift-adjustments",
        headers=employee_two_headers,
        json={
            "attendance_date": "2026-12-01",
            "requested_start_time": "08:00:00",
            "requested_end_time": "16:30:00",
            "reason": "Personal appointment",
        },
    )
    assert adjustment.status_code == 201
    adjustment_id = adjustment.json()["id"]
    assert client.post(
        f"/api/shift-adjustments/{adjustment_id}/approve",
        headers=manager_headers,
        json={"manager_comment": "Approved"},
    ).status_code == 200
    history = client.get("/api/my-shift-adjustments", headers=employee_two_headers)
    assert history.status_code == 200
    assert history.json()[0]["status"] == "approved"
    duplicate = client.post(
        "/api/shift-adjustments",
        headers=employee_two_headers,
        json={
            "attendance_date": "2026-12-01",
            "requested_start_time": "08:30:00",
            "requested_end_time": "17:00:00",
            "reason": "Duplicate request",
        },
    )
    assert duplicate.status_code == 409
    second_request = client.post(
        "/api/shift-adjustments",
        headers=employee_headers,
        json={
            "attendance_date": "2026-12-02",
            "requested_start_time": "10:00:00",
            "requested_end_time": "18:30:00",
            "reason": "Late shift request",
        },
    )
    assert second_request.status_code == 201
    assert client.post(
        f"/api/shift-adjustments/{second_request.json()['id']}/reject",
        headers=manager_headers,
        json={"manager_comment": "Original schedule must remain"},
    ).status_code == 200

    third = register(
        "Casey Employee",
        "EMP-300",
        b"employee-three-photo",
        email="emp-300@example.com",
    )
    assert third.status_code == 201
    employee_three = third.json()
    employee_three_login = client.post(
        "/api/auth/login",
        json={"email": "EMP-300@EXAMPLE.COM", "password": "employee-password"},
    )
    employee_three_headers = {
        "Authorization": f"Bearer {employee_three_login.json()['access_token']}"
    }

    assert client.get(
        "/api/attendance/location-policy", headers=manager_headers
    ).status_code == 404

    def self_identify(image, headers=employee_three_headers):
        return client.post(
            "/api/attendance/me/identify",
            headers=headers,
            files={"image": ("camera.jpg", image, "image/jpeg")},
        )

    def self_record(identity_token, action="check_in", latitude=0, longitude=0, headers=employee_three_headers):
        data = {"action": action, "recognition_token": identity_token}
        if latitude is not None:
            data["latitude"] = str(latitude)
        if longitude is not None:
            data["longitude"] = str(longitude)
        return client.post("/api/attendance/me/record", headers=headers, data=data)

    assert self_identify(b"unknown-face").status_code == 403
    assert self_identify(b"employee-two-live").status_code == 403
    assert self_identify(b"employee-three-live", manager_headers).status_code == 403
    assert self_record("invalid-token").status_code == 401
    assert self_record(identity["recognition_token"], headers=employee_three_headers).status_code == 401

    self_identity = self_identify(b"employee-three-live")
    assert self_identity.status_code == 200
    self_identity = self_identity.json()
    assert self_identity["employee_name"] == "Casey Employee"
    assert client.get("/api/attendance/me", headers=employee_three_headers).json() == []
    assert self_record(self_identity["recognition_token"], action="check_out").status_code == 409
    assert self_record(
        self_identity["recognition_token"], latitude=None, longitude=None
    ).status_code == 422
    assert self_record(self_identity["recognition_token"], latitude=91, longitude=0).status_code == 422
    assert self_record(
        self_identity["recognition_token"], headers=employee_two_headers
    ).status_code == 401
    self_checked_in = self_record(self_identity["recognition_token"])
    assert self_checked_in.status_code == 200
    self_attendance_id = self_checked_in.json()["attendance"]["id"]
    assert self_checked_in.json()["attendance"]["source"] == "employee_camera"
    assert self_checked_in.json()["attendance"]["check_in_latitude"] == 0
    assert self_checked_in.json()["attendance"]["check_in_longitude"] == 0
    assert self_record(self_identity["recognition_token"]).status_code == 409

    self_checked_out = self_record(
        self_identity["recognition_token"], action="check_out", latitude=40.7128, longitude=-74.006
    )
    assert self_checked_out.status_code == 200
    assert self_checked_out.json()["attendance"]["check_out_latitude"] == 40.7128

    today = datetime.now(ZoneInfo("Asia/Kolkata")).date()
    today_iso = today.isoformat()
    tomorrow_iso = (today + timedelta(days=1)).isoformat()
    day_after_iso = (today + timedelta(days=2)).isoformat()
    assert client.post(
        "/api/leave-requests",
        headers=employee_three_headers,
        json={
            "start_date": today_iso,
            "end_date": (today + timedelta(days=90)).isoformat(),
            "reason": "Extended leave",
        },
    ).status_code == 422
    leave_today = client.post(
        "/api/leave-requests",
        headers=employee_three_headers,
        json={"start_date": today_iso, "end_date": today_iso, "reason": "Medical appointment"},
    )
    assert leave_today.status_code == 201
    leave_tomorrow = client.post(
        "/api/leave-requests",
        headers=employee_three_headers,
        json={
            "start_date": tomorrow_iso,
            "end_date": tomorrow_iso,
            "request_type": "wfh",
            "reason": "Family commitment",
        },
    )
    assert leave_tomorrow.status_code == 201
    assert leave_tomorrow.json()["request_type"] == "wfh"
    assert client.post(
        "/api/leave-requests",
        headers=employee_three_headers,
        json={"start_date": tomorrow_iso, "end_date": day_after_iso, "reason": "Overlapping dates"},
    ).status_code == 409
    assert client.get("/api/leave-requests", headers=employee_three_headers).status_code == 403
    assert client.get(
        "/api/leave-requests/me", headers=manager_headers
    ).status_code == 403

    pending_attendance = client.get(
        "/api/attendance/me", headers=employee_three_headers
    ).json()
    assert not any(row["work_date"] == tomorrow_iso for row in pending_attendance)

    assert client.post(
        f"/api/leave-requests/{leave_today.json()['id']}/approve",
        headers=manager_headers,
        json={"manager_comment": "Approved"},
    ).status_code == 200
    assert client.post(
        f"/api/leave-requests/{leave_tomorrow.json()['id']}/approve",
        headers=manager_headers,
        json={"manager_comment": "Approved"},
    ).status_code == 200
    employee_attendance = client.get(
        "/api/attendance/me", headers=employee_three_headers
    ).json()
    today_attendance = next(row for row in employee_attendance if row["id"] == self_attendance_id)
    assert today_attendance["approved_leave"] is True
    assert today_attendance["check_in_at"] is not None
    leave_day = next(row for row in employee_attendance if row["work_date"] == tomorrow_iso)
    assert leave_day["attendance_status"] == "Work From Home"
    assert leave_day["record_type"] == "wfh"
    assert leave_day["approved_wfh"] is True
    assert leave_day["check_in_at"] is None
    wfh_identity = self_identify(b"employee-three-live").json()

    class NextDayDateTime(datetime):
        @classmethod
        def now(cls, tz=None):
            return cls.combine(today + timedelta(days=1), time(9), tzinfo=tz)

    monkeypatch.setattr("app.attendance.datetime", NextDayDateTime)
    wfh_checkin = self_record(wfh_identity["recognition_token"])
    assert wfh_checkin.status_code == 200
    assert wfh_checkin.json()["attendance"]["work_date"] == tomorrow_iso
    assert wfh_checkin.json()["attendance"]["check_in_latitude"] == 0
    employee_attendance = client.get(
        "/api/attendance/me", headers=employee_three_headers
    ).json()
    wfh_attendance = next(row for row in employee_attendance if row["work_date"] == tomorrow_iso)
    assert wfh_attendance["approved_wfh"] is True
    assert wfh_attendance["approved_leave"] is False
    class SameDayDateTime(datetime):
        @classmethod
        def now(cls, tz=None):
            return cls.combine(today, time(10), tzinfo=tz)

    monkeypatch.setattr("app.attendance.datetime", SameDayDateTime)
    approved_day_checkin = self_record(self_identity["recognition_token"])
    assert approved_day_checkin.status_code == 409
    assert "approved leave" in approved_day_checkin.json()["detail"].lower()

    rejected_leave = client.post(
        "/api/leave-requests",
        headers=employee_three_headers,
        json={"start_date": day_after_iso, "end_date": day_after_iso, "reason": "Personal leave"},
    )
    assert rejected_leave.status_code == 201
    assert client.post(
        f"/api/leave-requests/{rejected_leave.json()['id']}/reject",
        headers=manager_headers,
        json={"manager_comment": "Not approved"},
    ).status_code == 200
    employee_leave_history = client.get(
        "/api/leave-requests/me", headers=employee_three_headers
    ).json()
    assert {row["status"] for row in employee_leave_history} == {"approved", "rejected"}
    assert not any(row["work_date"] == day_after_iso for row in employee_attendance)

    assert client.delete(f"/api/employees/{employee_one['id']}", headers=employee_headers).status_code == 403
    assert client.delete(f"/api/employees/{employee_one['id']}").status_code == 401
    deleted = client.delete(f"/api/employees/{employee_one['id']}", headers=manager_headers)
    assert deleted.status_code == 204
    assert client.delete(f"/api/employees/{employee_one['id']}", headers=manager_headers).status_code == 404
    remaining = client.get("/api/employees", headers=manager_headers).json()
    assert employee_one["id"] not in [person["id"] for person in remaining]


def test_legacy_leave_schema_upgrade_preserves_review_data():
    legacy_engine = create_engine(
        f"sqlite+pysqlite:///{Path(test_database.name, 'legacy_leave.db').as_posix()}"
    )
    with legacy_engine.begin() as connection:
        connection.execute(text("CREATE TABLE users (id INTEGER PRIMARY KEY)"))
        connection.execute(
            text(
                """
                CREATE TABLE leave_requests (
                    id INTEGER PRIMARY KEY,
                    employee_id INTEGER NOT NULL,
                    start_date DATE NOT NULL,
                    end_date DATE NOT NULL,
                    reason VARCHAR(1000) NOT NULL,
                    status VARCHAR(8) NOT NULL,
                    manager_note VARCHAR(1000),
                    reviewed_by INTEGER,
                    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
        )
        connection.execute(
            text(
                """
                INSERT INTO leave_requests
                    (id, employee_id, start_date, end_date, reason, status, manager_note, reviewed_by)
                VALUES
                    (1, 10, '2026-12-10', '2026-12-10', 'Legacy request', 'approved', 'Reviewed', 20)
                """
            )
        )

    ensure_leave_request_columns(legacy_engine)
    ensure_leave_request_columns(legacy_engine)

    column_names = {
        column["name"] for column in inspect(legacy_engine).get_columns("leave_requests")
    }
    assert {"manager_id", "manager_comment", "request_type", "decided_at"} <= column_names
    with legacy_engine.connect() as connection:
        row = connection.execute(
            text(
                """
                SELECT employee_id, start_date, end_date, reason, status,
                       manager_id, manager_comment, request_type, decided_at
                FROM leave_requests WHERE id = 1
                """
            )
        ).one()
    assert tuple(row[:5]) == (10, "2026-12-10", "2026-12-10", "Legacy request", "approved")
    assert row.manager_id == 20
    assert row.manager_comment == "Reviewed"
    assert row.request_type == "leave"
    assert row.decided_at is None
    legacy_engine.dispose()


@pytest.fixture
def timesheet_users(client: TestClient):
    unique = uuid4().hex[:8]
    with SessionLocal() as db:
        employee = User(
            full_name="Timesheet Employee",
            employee_code=f"TS-{unique}",
            department="Engineering",
            role=Role.employee,
        )
        other_employee = User(
            full_name="Other Employee",
            employee_code=f"OTHER-{unique}",
            department="Finance",
            role=Role.employee,
        )
        db.add_all([employee, other_employee])
        db.flush()
        db.add_all(
            [
                Attendance(
                    employee_id=employee.id,
                    work_date=date(2026, 12, 1),
                    check_in_at=datetime(2026, 12, 1, 9, 0, tzinfo=ZoneInfo("Asia/Kolkata")),
                    check_out_at=datetime(2026, 12, 1, 17, 30, tzinfo=ZoneInfo("Asia/Kolkata")),
                    attendance_status="Present",
                    source="test",
                ),
                Attendance(
                    employee_id=employee.id,
                    work_date=date(2026, 12, 2),
                    check_in_at=datetime(2026, 12, 2, 10, 0, tzinfo=ZoneInfo("Asia/Kolkata")),
                    check_out_at=None,
                    attendance_status="Incomplete",
                    source="test",
                ),
                Attendance(
                    employee_id=other_employee.id,
                    work_date=date(2026, 12, 3),
                    check_in_at=datetime(2026, 12, 3, 9, 0, tzinfo=ZoneInfo("Asia/Kolkata")),
                    check_out_at=datetime(2026, 12, 3, 17, 0, tzinfo=ZoneInfo("Asia/Kolkata")),
                    attendance_status="Present",
                    source="test",
                ),
                Attendance(
                    employee_id=employee.id,
                    work_date=date(2027, 1, 1),
                    check_in_at=datetime(2027, 1, 1, 9, 0, tzinfo=ZoneInfo("Asia/Kolkata")),
                    check_out_at=datetime(2027, 1, 1, 13, 0, tzinfo=ZoneInfo("Asia/Kolkata")),
                    attendance_status="Present",
                    source="test",
                ),
            ]
        )
        db.commit()
        employee_id = employee.id
        employee_code = employee.employee_code

    manager_login = client.post(
        "/api/auth/login",
        json={"email": "manager@example.com", "password": "test-manager-password"},
    )
    manager_headers = {
        "Authorization": f"Bearer {manager_login.json()['access_token']}"
    }
    with SessionLocal() as db:
        employee = db.get(User, employee_id)
        employee_headers = {
            "Authorization": f"Bearer {create_access_token(employee)}"
        }
    return employee_headers, manager_headers, employee_code


def test_timesheet_filters_month_and_calculates_only_completed_attendance(
    client: TestClient,
    timesheet_users,
):
    employee_headers, _, employee_code = timesheet_users
    response = client.get(
        "/api/attendance/me/timesheet?month=12&year=2026",
        headers=employee_headers,
    )

    assert response.status_code == 200
    assert response.headers["content-type"].startswith(
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    assert f"Timesheet_{employee_code}_December_2026.xlsx" in response.headers["content-disposition"]

    from io import BytesIO

    from openpyxl import load_workbook

    sheet = load_workbook(BytesIO(response.content), data_only=True).active
    assert sheet["B3"].value == "Timesheet Employee"
    assert sheet["D3"].value == employee_code
    assert sheet["B4"].value == "Engineering"
    assert sheet["D4"].value == "December 2026"
    assert sheet["B5"].value == timedelta(hours=8, minutes=30)
    assert sheet["D5"].value == 2
    assert sheet["B6"].value == 1
    assert sheet.max_row == 10
    assert sheet["A9"].value.date() == date(2026, 12, 1)
    assert sheet["D9"].value == timedelta(hours=8, minutes=30)
    assert sheet["A10"].value.date() == date(2026, 12, 2)
    assert sheet["D10"].value is None
    assert sheet["E10"].value == "Incomplete"


def test_timesheet_requires_employee_auth_and_cannot_be_accessed_by_manager(
    client: TestClient,
    timesheet_users,
):
    _, manager_headers, _ = timesheet_users

    assert client.get("/api/attendance/me/timesheet?month=12&year=2026").status_code == 401
    assert client.get(
        "/api/attendance/me/timesheet?month=12&year=2026",
        headers=manager_headers,
    ).status_code == 403


def test_timesheet_returns_not_found_when_month_has_no_attendance(
    client: TestClient,
    timesheet_users,
):
    employee_headers, _, _ = timesheet_users
    response = client.get(
        "/api/attendance/me/timesheet?month=2&year=2026",
        headers=employee_headers,
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "No attendance records were found for the selected month"


@pytest.mark.parametrize(
    ("month", "year"),
    [(0, 2026), (13, 2026), (12, 1899), (12, 10000)],
)
def test_timesheet_rejects_invalid_month_and_year(
    client: TestClient,
    timesheet_users,
    month: int,
    year: int,
):
    employee_headers, _, _ = timesheet_users
    response = client.get(
        f"/api/attendance/me/timesheet?month={month}&year={year}",
        headers=employee_headers,
    )

    assert response.status_code == 422
