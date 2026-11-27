# Employee Attendance System

The application uses FastAPI, PostgreSQL, SQLAlchemy, React, OpenCV, InsightFace,
and NumPy. A manager registers employees with a photo; the API stores the
original image as PostgreSQL `BYTEA` and a Fernet-encrypted InsightFace
embedding. The kiosk camera identifies the employee across all enrolled
employees and records the explicitly selected check-in or check-out action.

The application does not implement liveness or anti-spoofing. Face recognition
alone does not guarantee identity. Obtain consent, protect biometric data, and
validate camera placement and the match threshold before use.

## Database and migration

Create a PostgreSQL database and user. A fresh database is initialized by
SQLAlchemy when the backend starts. For an existing database, back it up and
run [`../database/migrate_face_attendance.sql`](../database/migrate_face_attendance.sql)
before starting the updated backend. The migration adds nullable photo and
encrypted-embedding columns and allows employees to have no manager-login
email/password; it does not delete or rewrite existing records, columns, or
tables. Existing `face_template`, leave, and passkey data/tables are left in
place but are no longer used.

The existing table remains named `users` so employee and attendance IDs remain
compatible. Employee rows are identified by `role = 'employee'`; the same
table retains manager accounts for authentication. `attendance` has one row
per employee and Asia/Kolkata work date, enforced by a unique constraint.
Timestamps use PostgreSQL `TIMESTAMPTZ`. New attendance dates and API display
times use Asia/Kolkata; existing historical `work_date` values are preserved.

Employee data uses `users.id`, `full_name`, `employee_code`, `department`,
`photo BYTEA`, `photo_content_type`, `face_embedding BYTEA`, and `created_at`.
Manager authentication retains nullable `email` and `password_hash` columns
and the `role` discriminator. Attendance contains `id`, `employee_id`,
`work_date`, `check_in_at`, `check_out_at`, and `source`.

## Windows setup

Python 3.12 is recommended for the native InsightFace/ONNX dependencies.
From the repository root, create the environment and install backend plus
face-recognition dependencies:

```powershell
py -3.12 -m venv backend2\.venv
backend2\.venv\Scripts\python.exe -m pip install -r backend2\requirements-face.txt
if (!(Test-Path backend2\.env)) { Copy-Item backend2\.env.example backend2\.env }
```

Edit `backend2\.env` with the PostgreSQL URL and unique secrets. Generate
secrets using:

```powershell
backend2\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(48))"
backend2\.venv\Scripts\python.exe -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Set `JWT_SECRET` to a random value of at least 32 characters and
`FACE_ENCRYPTION_KEY` to a generated Fernet key. Configure
`BOOTSTRAP_MANAGER_EMAIL` and `BOOTSTRAP_MANAGER_PASSWORD` (at least 12
characters) to create the initial manager. Keep the encryption key backed up:
losing it makes stored face embeddings unreadable. Never commit `.env`.

Run the API from the `backend2` directory:

```powershell
Set-Location backend2
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

It serves at `http://localhost:8000`; OpenAPI documentation is at
`http://localhost:8000/docs`.

In another terminal, from the repository root:

```powershell
Set-Location frontend
npm install
npm run dev
```

Open `http://localhost:5173`. Set `VITE_API_URL` if the API is hosted elsewhere
and update `CORS_ORIGINS` to include the frontend origin. Camera access requires
a secure browser context (localhost is allowed).

## APIs

| Method | Endpoint | Access |
| --- | --- | --- |
| `POST` | `/api/auth/login` | Manager or employee login |
| `POST` | `/api/employees` | Manager; multipart employee details, email, password, and `photo` |
| `GET` | `/api/employees` | Manager |
| `GET` | `/api/employees/{id}/photo` | Manager; employee-list photo support |
| `POST` | `/api/attendance/identify` | Manager; multipart webcam `image`, returns a two-minute recognition token |
| `POST` | `/api/attendance/record` | Manager; `action` and recognition token from identify |
| `POST` | `/api/attendance/recognize` | Kiosk; multipart `image` and `action` (`check_in` or `check_out`) |
| `GET` | `/api/attendance` | Manager |
| `GET` | `/api/attendance/me` | Employee; only the authenticated employee's history |
| `GET` | `/health` | Database connectivity |

Unknown faces are not recorded. Duplicate check-ins, check-outs without
check-in, and duplicate check-outs return HTTP 409. Face uploads must be JPEG,
PNG, or WebP, no larger than 6 MB, and contain exactly one visible face.
`FACE_MATCH_THRESHOLD` configures cosine-similarity matching. Attendance
uses Asia/Kolkata timestamps. The kiosk recognize endpoint and manager-only
identify/record flow both use the existing face enrollment.

The React sign-in screen accepts manager and employee accounts through the same
login endpoint and routes by the returned role. Manager employee registration
creates employee login credentials along with face enrollment. The webcam
identify route requires manager authentication. Its short-lived signed token
is bound to the manager and recognized employee, and the record route uses that
token instead of accepting an employee-supplied ID or an uploaded attendance
photo.

## Tests

Install test dependencies and run the backend integration tests from
`backend2`:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest
```

Build the frontend from `frontend` with `npm run build`.

## Manual workflow test

1. Start PostgreSQL, the API, and the frontend; sign in using the configured
   bootstrap manager credentials.
2. Register two employees with distinct employee codes and clear photos
   containing exactly one face each. Confirm both appear in Employees with
   their photos.
3. Open Attendance, enable the camera, identify an enrolled employee, and
   choose **Check in**. Confirm the result shows their name/code and check-in
   record.
4. Try checking that employee in again; confirm the API reports a duplicate.
   Try **Check out** for an employee who has not checked in; confirm it is
   rejected.
5. Choose **Check out** for the checked-in employee. Confirm the attendance
   table shows both times and elapsed hours in Asia/Kolkata.
6. Present an unknown face; confirm the API reports no match and adds no
   attendance record.
