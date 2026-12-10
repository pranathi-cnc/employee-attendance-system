# Employee Attendance System

FastAPI, PostgreSQL, SQLAlchemy, React, Vite, OpenCV, and InsightFace attendance application.

## Features

- Manager and employee sign-in with JWT authentication.
- Manager employee registration with photo-based face enrollment.
- Encrypted face embeddings stored in PostgreSQL.
- Live face recognition for check-in and check-out.
- Manager-recognized attendance with short-lived, manager-bound tokens.
- One check-in/check-out record per employee per Asia/Kolkata work date.
- Check-in and check-out device latitude/longitude, captured through browser geolocation without location-based restrictions.
- Employee attendance history and manager attendance dashboard.
- Employee monthly timesheet downloads in Excel format.
- Separate responsive manager and employee workspaces with collapsible navigation.
- Manager overview with attendance summaries, activity trends, recent activity, and pending requests.
- Searchable employee and attendance views, department/date filters, and filtered attendance CSV export.
- Employee dashboard with monthly attendance summary, attendance history filters, and personal activity trend.
- Separate manager and employee views for leave and WFH requests.
- Employee shift adjustment requests with manager approval or rejection.
- Employee face-verified self-service check-in/out through separate identification and explicit attendance actions.
- Employee leave and WFH requests with manager approval/rejection and distinct attendance records.
- Leave requests are limited to 90 consecutive calendar days.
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

For an existing PostgreSQL database, run `database/migrate_face_attendance.sql` before starting the backend. If `leave_requests` predates the model's manager-review fields, also run `database/migrate_leave_request_schema.sql`. Both migrations are repeatable and preserve existing records; legacy `reviewed_by` and `manager_note` values are copied to `manager_id` and `manager_comment`. Existing leave requests receive `request_type = 'leave'`; existing location-policy columns and settings are retained but no longer used.

`Base.metadata.create_all()` does not alter an existing table. Backend startup now also applies additive leave-request column/FK/index updates and copies legacy review fields, while the SQL migration supports explicit deployment-time upgrades.

Browser geolocation is requested only when an attendance action is submitted. Coordinates are stored separately for check-in and check-out and do not determine whether attendance is allowed. Employees can submit either Leave or Work From Home requests; approved leave prevents check-in on the approved dates, while approved WFH dates are identified as WFH and still allow attendance.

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
| `POST` | `/api/attendance/me/identify` | Identify the signed-in employee and create a two-minute token |
| `POST` | `/api/attendance/me/record` | Record the signed-in employee's explicit action and coordinates |
| `POST` | `/api/attendance/identify` | Recognize an employee and create a two-minute record token |
| `POST` | `/api/attendance/record` | Record manager-identified attendance |
| `POST` | `/api/attendance/recognize` | Manager-only combined recognition and action compatibility endpoint |
| `GET` | `/api/attendance` | Manager attendance records |
| `GET` | `/api/attendance/me` | Employee attendance and approved-leave history |
| `GET` | `/api/attendance/me/timesheet?month=12&year=2026` | Download the signed-in employee's monthly Excel timesheet |
| `GET` | `/api/shifts` | List shifts (manager) |
| `POST` | `/api/shifts` | Create a shift (manager) |
| `PUT` | `/api/shifts/{id}` | Update a shift (manager) |
| `PUT` | `/api/employees/{id}/shift` | Assign an employee's shift (manager) |
| `GET` | `/api/my-shift` | View the signed-in employee's shift |
| `GET` | `/api/grace-period` | View the attendance grace period (authenticated) |
| `PUT` | `/api/grace-period` | Update the grace period (manager) |
| `POST` | `/api/shift-adjustments` | Submit a shift adjustment request (employee) |
| `GET` | `/api/my-shift-adjustments` | View personal shift adjustment requests (employee) |
| `GET` | `/api/shift-adjustments` | View all shift adjustment requests (manager) |
| `POST` | `/api/shift-adjustments/{id}/approve` | Approve a shift adjustment (manager) |
| `POST` | `/api/shift-adjustments/{id}/reject` | Reject a shift adjustment (manager) |
| `POST` | `/api/leave-requests` | Submit a leave or WFH request |
| `GET` | `/api/leave-requests/me` | View personal leave request history |
| `GET` | `/api/leave-requests` | Manager view of all leave requests |
| `POST` | `/api/leave-requests/{id}/approve` | Approve a pending leave request (manager) |
| `POST` | `/api/leave-requests/{id}/reject` | Reject a pending leave request (manager) |
| `DELETE` | `/api/employees/{id}` | Delete an employee and their associated records (manager) |
| `GET` | `/health` | Database health |

The manager Reports page exports the currently filtered attendance records to CSV in the browser; it uses the existing manager attendance API and does not add a separate report endpoint. Employee timesheet downloads use `GET /api/attendance/me/timesheet` with required `month` (1–12) and `year` query parameters. The endpoint returns `404` when that employee has no attendance records for the selected month.

## Database

`users` stores both managers and employees. Employee rows use `role = 'employee'` and may contain a photo and Fernet-encrypted face embedding.

`attendance` stores one row per employee and work date with check-in, check-out, coordinates, and source. New records use Asia/Kolkata timestamps and display working duration. Approved leave appears as `On Leave` and blocks check-in on dates without attendance; if approval comes after attendance was recorded, the historical record is retained and marked as approved leave. Approved WFH appears as `Work From Home` when there is no attendance record, or is marked as approved WFH alongside an existing attendance record.

Back up the PostgreSQL database and keep the face encryption key safe.

## Test

```powershell
backend2\.venv\Scripts\python.exe -m pip install -r backend2\requirements-dev.txt
Set-Location backend2
.\.venv\Scripts\python.exe -m pytest
Set-Location ..\frontend
npm run build
```
