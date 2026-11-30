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

from app.database import SessionLocal
from app.identity import FaceRecognitionProvider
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
    assert client.get("/api/employees").status_code == 403
    assert client.post("/api/attendance/recognize", data={"action": "check_in"}).status_code == 422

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
        return client.post(
            "/api/employees",
            headers=manager_headers,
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
    employee_one = next(person for person in people if person["employee_code"] == "EMP-100")
    photo_response = client.get(employee_one["photo_url"], headers=manager_headers)
    assert photo_response.content == b"employee-one-photo"
    assert photo_response.headers["content-type"] == "image/jpeg"
    assert client.get(employee_one["photo_url"]).status_code == 403

    def recognize(action, image, latitude=None, longitude=None):
        data = {"action": action}
        if latitude is not None:
            data["latitude"] = str(latitude)
        if longitude is not None:
            data["longitude"] = str(longitude)
        return client.post(
            "/api/attendance/recognize",
            data=data,
            files={"image": ("camera.jpg", image, "image/jpeg")},
        )

    assert recognize("check_in", b"unknown-face").status_code == 404
    assert client.get("/api/attendance", headers=manager_headers).json() == []

    checked_in = recognize("check_in", b"employee-one-live", 12.9716, 77.5946)
    assert checked_in.status_code == 200
    result = checked_in.json()
    assert result["employee_name"] == "Taylor Employee"
    assert result["employee_code"] == "EMP-100"
    assert result["attendance"]["check_out_at"] is None
    assert result["attendance"]["check_in_at"].endswith("+05:30")
    assert result["attendance"]["work_date"]
    assert result["attendance"]["check_in_latitude"] == 12.9716
    assert result["attendance"]["check_in_longitude"] == 77.5946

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

    assert client.post(
        "/api/attendance/identify",
        files={"image": ("camera.jpg", b"employee-two-live", "image/jpeg")},
    ).status_code == 403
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

    assert client.delete(f"/api/employees/{employee_one['id']}", headers=employee_headers).status_code == 403
    assert client.delete(f"/api/employees/{employee_one['id']}").status_code == 403
    deleted = client.delete(f"/api/employees/{employee_one['id']}", headers=manager_headers)
    assert deleted.status_code == 204
    assert client.delete(f"/api/employees/{employee_one['id']}", headers=manager_headers).status_code == 404
    remaining = client.get("/api/employees", headers=manager_headers).json()
    assert employee_one["id"] not in [person["id"] for person in remaining]
