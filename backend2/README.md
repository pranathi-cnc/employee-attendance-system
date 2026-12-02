# Employee Attendance System

FastAPI, PostgreSQL, SQLAlchemy, React, Vite, OpenCV, and InsightFace attendance application.

## Features

- Manager and employee sign-in with JWT authentication.
- Manager employee registration with photo-based face enrollment.
- Encrypted face embeddings stored in PostgreSQL.
- Live face recognition for check-in and check-out.
- Manager-recognized attendance with short-lived, manager-bound tokens.
- One check-in/check-out record per employee per Asia/Kolkata work date.
- Check-in and check-out latitude/longitude when browser location is available.
- Employee attendance history and manager attendance dashboard.
- Employee shift adjustment requests with manager approval or rejection.
- Duplicate check-in/check-out and unknown-face validation.

Face recognition requires a clear JPEG, PNG, or WebP image with exactly one face. The system provides no liveness/anti-spoofing protection.

## Setup

Requirements: Python 3.12, PostgreSQL, and Node.js.

```powershell
py -3.12 -m venv backend2\.venv
backend2\.venv\Scripts\python.exe -m pip install -r backend2\requirements-face.txt
Copy-Item backend2\.env.example backend2\.env
Set-Location frontend
npm install
```

Configure `backend2\.env`:

- `DATABASE_URL`
- `JWT_SECRET` (at least 32 characters)
- `FACE_ENCRYPTION_KEY` (Fernet key)
- `CORS_ORIGINS`
- Manager bootstrap credentials

Generate secrets:

```powershell
backend2\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(48))"
backend2\.venv\Scripts\python.exe -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

For an existing PostgreSQL database, run `database/migrate_face_attendance.sql` before starting the backend.

The migration creates default shifts, assigns Shift 1 to existing employees, adds a 10-minute grace-period setting, and extends attendance records with shift/status/location fields. It is repeatable and preserves existing records.

## Run

```powershell
# API
Set-Location backend2
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload

# Frontend - run in another terminal
Set-Location frontend
npm run dev
```

- API: `http://localhost:8000`
- Swagger UI: `http://localhost:8000/docs`
- Frontend: `http://localhost:5173`

Set `VITE_API_URL` when the API is hosted elsewhere. Camera access requires localhost or another secure browser context.

## API

| Method | Endpoint | Purpose |
| --- | --- | --- |
| `POST` | `/api/auth/login` | Manager or employee sign-in |
| `POST` | `/api/employees` | Register a face-enrolled employee |
| `GET` | `/api/employees` | List employees |
| `GET` | `/api/employees/{id}/photo` | Get an employee photo |
| `POST` | `/api/attendance/identify` | Recognize an employee and create a two-minute record token |
| `POST` | `/api/attendance/record` | Record manager-identified attendance |
| `POST` | `/api/attendance/recognize` | Public kiosk check-in/check-out recognition |
| `GET` | `/api/attendance` | Manager attendance records |
| `GET` | `/api/attendance/me` | Employee attendance history |
| `GET` | `/health` | Database health |

## Database

`users` stores both managers and employees. Employee rows use `role = 'employee'` and may contain a photo and Fernet-encrypted face embedding.

`attendance` stores one row per employee and work date with check-in, check-out, and source. New records use Asia/Kolkata timestamps and display working duration.

Back up the PostgreSQL database and keep the face encryption key safe.

## Test

```powershell
backend2\.venv\Scripts\python.exe -m pip install -r backend2\requirements-dev.txt
Set-Location backend2
.\.venv\Scripts\python.exe -m pytest
Set-Location ..\frontend
npm run build
```
