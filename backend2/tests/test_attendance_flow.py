import os
import tempfile
from pathlib import Path
from types import MethodType

import numpy as np
import pytest
from cryptography.fernet import Fernet
from fastapi import HTTPException
from fastapi.testclient import TestClient

test_database = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = (
    f"sqlite+pysqlite:///{Path(test_database.name, 'attendance.db').as_posix()}"
)
os.environ["JWT_SECRET"] = "test-secret-with-more-than-thirty-two-characters"
os.environ["FACE_ENCRYPTION_KEY"] = Fernet.generate_key().decode()
os.environ["BOOTSTRAP_MANAGER_EMAIL"] = "manager@example.com"
os.environ["BOOTSTRAP_MANAGER_PASSWORD"] = "test-manager-password"

from app.identity import FaceRecognitionProvider
from app.database import SessionLocal
from app.main import app
from app.models import User
from app.security import verify_password


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client


def test_employee_registration_and_attendance_recognition(client: TestClient, monkeypatch):
    provider = object.__new__(FaceRecognitionProvider)

    def embedding(self, image_bytes):
        vectors = {
            b"employee-one-photo": [1.0, 0.0],
            b"employee-two-photo": [0.0, 1.0],
            b"employee-one-live": [0.99, 0.01],
            b"employee-two-live": [0.01, 0.99],
            b"unknown-face": [-1.0, 0.0],
        }
        if image_bytes == b"no-face":
            raise HTTPException(status_code=422, detail="No face was found in the image")
        return np.asarray(vectors[image_bytes], dtype=np.float32)

    provider.embedding = MethodType(embedding, provider)
    monkeypatch.setattr("app.routes.employee.get_face_provider", lambda: provider)
    monkeypatch.setattr("app.routes.manager.get_face_provider", lambda: provider)

    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/api/employees").status_code == 401
    assert client.post("/api/attendance/recognize", data={"action": "check_in"}).status_code == 422

    login = client.post(
        "/api/auth/login",
        json={"email": "manager@example.com", "password": "test-manager-password"},
    )
    assert login.status_code == 200
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    def register(
        name,
        code,
        image,
        content_type="image/jpeg",
        email=None,
        password="employee-password",
    ):
        return client.post(
            "/api/employees",
            headers=headers,
            data={
                "full_name": name,
                "employee_code": code,
                "department": "Design",
                "email": email or f"{code.lower()}@example.com",
                "password": password,
            },
            files={"photo": ("employee.jpg", image, content_type)},
        )

    first = register("Taylor Employee", "EMP-100", b"employee-one-photo")
    second = register("Jordan Employee", "EMP-200", b"employee-two-photo")
    assert first.status_code == 201
    assert second.status_code == 201
    assert "face_embedding" not in first.json()
    assert "photo" not in first.json()

    failed_enrollment = register("No Face", "EMP-300", b"no-face")
    assert failed_enrollment.status_code == 422
    assert register("Bad type", "EMP-300", b"not an image", "text/plain").status_code == 415
    assert register(
        "Too large",
        "EMP-300",
        b"x" * (6 * 1024 * 1024 + 1),
    ).status_code == 413
    missing_email = client.post(
        "/api/employees",
        headers=headers,
        data={
            "full_name": "Missing Email",
            "employee_code": "EMP-400",
            "password": "employee-password",
        },
        files={"photo": ("employee.jpg", b"employee-one-photo", "image/jpeg")},
    )
    assert missing_email.status_code == 422
    missing_password = client.post(
        "/api/employees",
        headers=headers,
        data={
            "full_name": "Missing Password",
            "employee_code": "EMP-400",
            "email": "missing-password@example.com",
        },
        files={"photo": ("employee.jpg", b"employee-one-photo", "image/jpeg")},
    )
    assert missing_password.status_code == 422
    assert register("Bad email", "EMP-400", b"employee-one-photo", email="invalid").status_code == 422
    assert register(
        "Duplicate email",
        "EMP-400",
        b"employee-one-photo",
        email=" EMP-100@EXAMPLE.COM ",
    ).status_code == 409
    assert len(client.get("/api/employees", headers=headers).json()) == 2
    assert register("Duplicate", "EMP-100", b"employee-one-photo").status_code == 409

    people = client.get("/api/employees", headers=headers).json()
    assert [person["employee_code"] for person in people] == ["EMP-200", "EMP-100"]
    employee_one = next(person for person in people if person["employee_code"] == "EMP-100")
    photo_response = client.get(employee_one["photo_url"], headers=headers)
    assert photo_response.content == b"employee-one-photo"
    assert photo_response.headers["content-type"] == "image/jpeg"
    assert client.get(employee_one["photo_url"]).status_code == 401

    def recognize(action, image):
        return client.post(
            "/api/attendance/recognize",
            data={"action": action},
            files={"image": ("camera.jpg", image, "image/jpeg")},
        )

    unknown = recognize("check_in", b"unknown-face")
    assert unknown.status_code == 404
    assert unknown.json()["detail"] == "No matching employee was found"
    assert client.get("/api/attendance", headers=headers).json() == []

    checked_in = recognize("check_in", b"employee-one-live")
    assert checked_in.status_code == 200
    result = checked_in.json()
    assert result["employee_name"] == "Taylor Employee"
    assert result["employee_code"] == "EMP-100"
    assert result["attendance"]["check_out_at"] is None
    assert result["attendance"]["check_in_at"].endswith("+05:30")
    assert result["attendance"]["work_date"]

    duplicate_in = recognize("check_in", b"employee-one-live")
    assert duplicate_in.status_code == 409
    no_check_in = recognize("check_out", b"employee-two-live")
    assert no_check_in.status_code == 409
    checked_out = recognize("check_out", b"employee-one-live")
    assert checked_out.status_code == 200
    assert checked_out.json()["attendance"]["check_out_at"] is not None
    duplicate_out = recognize("check_out", b"employee-one-live")
    assert duplicate_out.status_code == 409

    records = client.get("/api/attendance", headers=headers)
    assert records.status_code == 200
    assert len(records.json()) == 1
    assert records.json()[0]["working_seconds"] >= 0

    assert client.post("/api/attendance/identify", files={
        "image": ("camera.jpg", b"employee-two-live", "image/jpeg")
    }).status_code == 401
    unknown_identification = client.post(
        "/api/attendance/identify",
        headers=headers,
        files={"image": ("camera.jpg", b"unknown-face", "image/jpeg")},
    )
    assert unknown_identification.status_code == 404

    identified = client.post(
        "/api/attendance/identify",
        headers=headers,
        files={"image": ("camera.jpg", b"employee-two-live", "image/jpeg")},
    )
    assert identified.status_code == 200
    identity = identified.json()
    assert identity["employee_name"] == "Jordan Employee"
    assert identity["employee_code"] == "EMP-200"
    assert identity["department"] == "Design"

    recorded_in = client.post(
        "/api/attendance/record",
        headers=headers,
        data={
            "action": "check_in",
            "recognition_token": identity["recognition_token"],
        },
    )
    assert recorded_in.status_code == 200
    assert recorded_in.json()["attendance"]["check_out_at"] is None

    recorded_out = client.post(
        "/api/attendance/record",
        headers=headers,
        data={
            "action": "check_out",
            "recognition_token": identity["recognition_token"],
        },
    )
    assert recorded_out.status_code == 200
    assert recorded_out.json()["attendance"]["check_out_at"] is not None
    assert client.post(
        "/api/attendance/record",
        headers=headers,
        data={
            "action": "check_out",
            "recognition_token": "invalid-token",
        },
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
    employee_headers = {
        "Authorization": f"Bearer {employee_login.json()['access_token']}"
    }
    assert client.get("/api/attendance/me", headers=headers).status_code == 403
    assert client.get("/api/attendance", headers=employee_headers).status_code == 403
    assert client.post(
        "/api/attendance/identify",
        headers=employee_headers,
        files={"image": ("camera.jpg", b"employee-two-live", "image/jpeg")},
    ).status_code == 403
    assert client.post(
        "/api/attendance/record",
        headers=employee_headers,
        data={
            "action": "check_in",
            "recognition_token": identity["recognition_token"],
        },
    ).status_code == 403
    personal_history = client.get("/api/attendance/me", headers=employee_headers)
    assert personal_history.status_code == 200
    assert len(personal_history.json()) == 1
    assert personal_history.json()[0]["employee_code"] == "EMP-100"
