# Employee Attendance Management System

A workforce attendance application for employees and managers, built with React, FastAPI, SQLAlchemy, and PostgreSQL. It supports face-verified attendance, location capture, shift scheduling, leave and work-from-home requests, and personal Excel timesheets.

## Features

### Manager workspace

- Role-protected sign-in and a responsive, collapsible dashboard navigation.
- Overview of registered employees, today's attendance, late arrivals, and pending requests.
- Data-based attendance activity chart, recent attendance activity, and requests needing attention.
- Employee search and department filters, employee registration with face enrollment, and employee removal.
- Attendance search and date filtering, with check-in/check-out locations and schedule information.
- Shift creation and editing, employee shift assignment, configurable grace periods, and shift adjustment review.
- Separate leave and work-from-home request queues with approve/reject actions.
- Reports page with filtered attendance CSV export.

### Employee workspace

- Personal overview with today's attendance, monthly totals, trend chart, and recent activity.
- Personal attendance history with month and year filters.
- Face-verified check-in/check-out using the webcam, with geolocation captured when an attendance action is submitted.
- Monthly Excel timesheet download with a summary and daily attendance details.
- Separate leave and work-from-home request forms and histories.
- Profile information, assigned shift, and shift adjustment requests.

### Attendance and access

- JWT authentication and role-based API authorization.
- Employees can access only their own attendance and timesheets; manager endpoints remain manager-only.
- Attendance records use Asia/Kolkata work dates and include check-in/check-out timestamps and optional device coordinates.
- Working-hour totals exclude incomplete attendance; missing check-out times are not inferred.
- Approved leave prevents attendance check-in on approved leave dates. Approved WFH is identified separately and permits attendance.
- Face embeddings are encrypted before being stored.

## Technology

- **Frontend:** React 18, Vite, JavaScript, CSS
- **Backend:** Python 3.12, FastAPI, SQLAlchemy, Pydantic
- **Database:** PostgreSQL (SQLite is used by the backend test suite)
- **Face recognition:** InsightFace, ONNX Runtime, OpenCV
- **Timesheets:** Excel `.xlsx` generated with OpenPyXL

## Project layout

```text
backend2/
  app/
    routes/       FastAPI authentication, employee, attendance, shift, and leave routes
    attendance.py Attendance status and working-time calculations
    models.py     SQLAlchemy entities
    timesheets.py Excel workbook generation
  tests/          Backend tests
  requirements.txt
  requirements-face.txt
frontend/
  src/
    App.jsx       Role-specific dashboards and reusable UI components
    api.js        API requests and JWT header handling
    styles.css    Shared responsive design system
database/         PostgreSQL migration scripts
databse/          PostgreSQL schema reference and initialization notes
```

`backend2/` is the active FastAPI application. The repository also contains older backend files; use `backend2/` for the current API.

## Prerequisites

- Python 3.12
- PostgreSQL
- Node.js and npm
- A modern browser; camera access requires `localhost` or another secure context

## Setup

### 1. Configure PostgreSQL and the backend

Create a PostgreSQL database and user, then set the backend connection string and secrets in `backend2\.env`.

```powershell
py -3.12 -m venv backend2\.venv
backend2\.venv\Scripts\python.exe -m pip install -r backend2\requirements-face.txt
Copy-Item backend2\.env.example backend2\.env
```

Set the following values in `backend2\.env`:

- `DATABASE_URL` — PostgreSQL SQLAlchemy URL, for example `postgresql+psycopg://user:password@localhost:5432/attendance`.
- `JWT_SECRET` — a random secret of at least 32 characters.
- `FACE_ENCRYPTION_KEY` — a generated Fernet key; keep it safe and do not lose it.
- `CORS_ORIGINS` — frontend origin, normally `http://localhost:5173`.
- `BOOTSTRAP_MANAGER_EMAIL` and `BOOTSTRAP_MANAGER_PASSWORD` — optional manager account credentials; use a strong password of at least 12 characters.
- `BOOTSTRAP_MANAGER_NAME` — optional manager display name.

Generate secrets with the installed backend environment:

```powershell
backend2\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(48))"
backend2\.venv\Scripts\python.exe -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

For an existing database, run the applicable migrations before starting the API:

```text
database/migrate_face_attendance.sql
database/migrate_leave_request_schema.sql
```

The leave-request migration is needed when upgrading a database created before the current manager-review and request-type fields. Backend startup creates missing tables and applies supported additive leave-request updates. See [databse/README.md](databse/README.md) for database initialization notes.

### 2. Configure and run the frontend

```powershell
Copy-Item frontend\.env.example frontend\.env
Set-Location frontend
npm install
npm run dev
```

Set `VITE_API_URL` in `frontend\.env` if the API is not at `http://localhost:8000`.

### 3. Run the backend

In another terminal:

```powershell
Set-Location backend2
..\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

The app is available at:

- Frontend: `http://localhost:5173`
- API: `http://localhost:8000`
- Swagger UI: `http://localhost:8000/docs`
- Health check: `http://localhost:8000/health`

## Using the application

1. Sign in using the **Manager** or **Employee** role selector. The selected role must match the account's role.
2. The manager workspace provides Overview, Employees, Attendance, Shifts, Leave Requests, WFH Requests, and Reports.
3. Register employees from the Employees page. Face enrollment requires a clear JPEG, PNG, or WebP photo with one visible face.
4. Managers can record attendance using face identification, or employees can use **Mark Attendance** to identify themselves before selecting check-in or check-out.
5. Employees can review their own attendance, request leave or WFH, and download a monthly timesheet from **My Timesheet**.
6. Use the sidebar to switch dashboard sections. Navigation updates the current view without a full-page reload.

## API overview

All authenticated endpoints use the JWT access token returned by `POST /api/auth/login` as a bearer token. Role access is enforced by the API, not only by the frontend.

| Area | Endpoint | Access | Purpose |
| --- | --- | --- | --- |
| Authentication | `POST /api/auth/login` | Public | Sign in as a manager or employee |
| Employees | `GET /api/employees` | Manager | List employees |
| Employees | `POST /api/employees` | Manager | Register an employee and enroll their face |
| Attendance | `GET /api/attendance` | Manager | View organization attendance |
| Attendance | `GET /api/attendance/me` | Employee | View personal attendance and approved leave/WFH |
| Attendance | `POST /api/attendance/identify`, `/api/attendance/record` | Manager | Identify an employee, then record an explicit attendance action |
| Attendance | `POST /api/attendance/me/identify`, `/api/attendance/me/record` | Employee | Face-verify and record personal attendance |
| Timesheets | `GET /api/attendance/me/timesheet?month=12&year=2026` | Employee | Download a personal monthly Excel timesheet |
| Shifts | `/api/shifts`, `/api/employees/{id}/shift` | Manager | List/create/update shifts and assign an employee's shift |
| Shift adjustments | `/api/shift-adjustments`, `/api/my-shift-adjustments` | Manager / Employee | Review all requests or view personal requests |
| Leave and WFH | `/api/leave-requests`, `/api/leave-requests/me` | Manager / Employee | Review all requests or view personal requests |
| Health | `GET /health` | Public | Check API and database connectivity |

The manager attendance endpoints and employee timesheet endpoint are intentionally separate. The timesheet endpoint accepts only the authenticated employee identity; it does not accept an employee ID.

## Tests and production build

Install backend test requirements and run the backend suite:

```powershell
backend2\.venv\Scripts\python.exe -m pip install -r backend2\requirements-dev.txt
Set-Location backend2
..\.venv\Scripts\python.exe -m pytest
```

Build the frontend:

```powershell
Set-Location frontend
npm run build
```

## Security and operational notes

- Do not commit `backend2\.env`, production credentials, JWT secrets, or face-encryption keys.
- Back up the database and retain the face-encryption key securely; encrypted face data cannot be recovered if its key is lost.
- Attendance coordinates are recorded as context and are not used to restrict attendance.
- Face recognition has no liveness or anti-spoofing protection. It requires a clear supported image and should not be treated as a standalone identity assurance mechanism.
- Configure HTTPS, CORS origins, database access, and secrets appropriately before deployment.

For backend-specific setup and API details, see [backend2/README.md](backend2/README.md).
