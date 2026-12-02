# Employee Attendance System

Face-based employee attendance application with FastAPI, PostgreSQL, React, and InsightFace.

## Current Features

- Manager and employee JWT sign-in.
- Employee registration with face photos and login credentials.
- Encrypted face embeddings in PostgreSQL.
- Webcam check-in and check-out with duplicate and unknown-face checks.
- Employee self-service attendance with identify-first face verification and explicit check-in/check-out.
- Asia/Kolkata work dates and working-hours calculation.
- Check-in and check-out location coordinates in attendance records.
- Separate manager and employee dashboards.
- Manager approval or rejection for shift adjustments.
- Employee leave requests, manager decisions, and approved-leave attendance records.
- Work-from-home (WFH) requests with manager decisions and WFH attendance status.
- Device coordinates recorded at check-in and check-out without location-based restrictions.

## Run

See [backend2/README.md](backend2/README.md) for complete setup, environment variables, database migration, API details, and test commands.

```powershell
# API
Set-Location backend2
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload

# Frontend
Set-Location frontend
npm install
npm run dev
```

Face recognition does not provide liveness or anti-spoofing protection.
