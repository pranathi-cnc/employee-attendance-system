import React, { useEffect, useRef, useState } from "react";
import { api } from "./api.js";

const SESSION_KEY = "attendance-manager-session";
const tabs = [
  ["attendance", "Attendance"],
  ["employees", "Employees"],
  ["register", "Register employee"],
  ["shifts", "Shifts"],
  ["adjustments", "Adjustment requests"],
  ["leaves", "Leave requests"],
];

function storedSession() {
  try {
    const session = JSON.parse(localStorage.getItem(SESSION_KEY) || "null");
    return session?.token && ["manager", "employee"].includes(session?.user?.role)
      ? session
      : null;
  } catch {
    return null;
  }
}

function formatTime(value) {
  return value
    ? new Intl.DateTimeFormat(undefined, {
        timeZone: "Asia/Kolkata",
        hour: "2-digit",
        minute: "2-digit",
      }).format(new Date(value))
    : "—";
}

function formatDate(value) {
  return new Intl.DateTimeFormat(undefined, {
    timeZone: "Asia/Kolkata",
    year: "numeric",
    month: "short",
    day: "numeric",
  }).format(new Date(`${value}T12:00:00+05:30`));
}

function formatDuration(seconds) {
  return `${Math.floor(seconds / 3600)}h ${Math.floor((seconds % 3600) / 60)}m`;
}

function formatTimeOnly(value) {
  if (!value) return "—";
  const [hours, minutes] = value.split(":").map(Number);
  const date = new Date(2000, 0, 1, hours, minutes);
  return new Intl.DateTimeFormat(undefined, { hour: "2-digit", minute: "2-digit" }).format(date);
}

function initials(name = "") {
  return name.split(/\s+/).slice(0, 2).map((part) => part[0] || "").join("").toUpperCase();
}

function getBrowserLocation() {
  if (!navigator.geolocation) {
    return Promise.reject(new Error("This browser does not support location access."));
  }
  return new Promise((resolve, reject) => {
    navigator.geolocation.getCurrentPosition(
      (position) => resolve({
        latitude: position.coords.latitude,
        longitude: position.coords.longitude,
      }),
      (error) => reject(new Error(
        error.code === 1
          ? "Allow location access to record attendance."
          : "Could not determine your location. Try again in an area with a clear GPS signal."
      )),
      { enableHighAccuracy: true, timeout: 8000, maximumAge: 60000 },
    );
  });
}

function todayInAttendanceTimezone() {
  const parts = new Intl.DateTimeFormat("en-CA", {
    timeZone: "Asia/Kolkata",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).formatToParts(new Date());
  const values = Object.fromEntries(parts.map(({ type, value }) => [type, value]));
  return `${values.year}-${values.month}-${values.day}`;
}

function dateAfter(startDate, days) {
  if (!startDate) return undefined;
  const [year, month, day] = startDate.split("-").map(Number);
  const value = new Date(Date.UTC(year, month - 1, day + days));
  return `${value.getUTCFullYear()}-${String(value.getUTCMonth() + 1).padStart(2, "0")}-${String(value.getUTCDate()).padStart(2, "0")}`;
}

function LocationLink({ latitude, longitude, label }) {
  if (latitude == null || longitude == null) return <span>—</span>;
  const url = `https://www.google.com/maps?q=${latitude},${longitude}`;
  return (
    <a href={url} target="_blank" rel="noreferrer" title="Open location in Google Maps">
      {label || `${latitude.toFixed(5)}, ${longitude.toFixed(5)}`}
    </a>
  );
}

export default function App() {
  const [session, setSession] = useState(storedSession);

  function signIn(nextSession) {
    localStorage.setItem(SESSION_KEY, JSON.stringify(nextSession));
    setSession(nextSession);
  }

  function signOut() {
    localStorage.removeItem(SESSION_KEY);
    setSession(null);
  }

  if (!session) return <Login onSuccess={signIn} />;
  if (session.user.role === "manager") {
    return <ManagerDashboard session={session} onSignOut={signOut} />;
  }
  return <EmployeeDashboard session={session} onSignOut={signOut} />;
}

function Login({ onSuccess }) {
  const [role, setRole] = useState("manager");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(event) {
    event.preventDefault();
    setError("");
    setBusy(true);
    try {
      const result = await api("/api/auth/login", {
        method: "POST",
        body: { email, password },
      });
      if (result.user.role !== role) {
        throw new Error(`This account is not a ${role} account. Choose the correct sign-in type.`);
      }
      onSuccess({ token: result.access_token, user: result.user });
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="login-page">
      <div className="login-brand">
        <span className="brand-mark" aria-hidden="true">C</span>
        <span className="brand-wordmark">
          <strong>CONCAVE</strong>
          <small>TECHNOLOGIES PVT. LIMITED</small>
        </span>
      </div>
      <form className="login-card" onSubmit={submit}>
        <div>
          <p className="eyebrow">EMPLOYEE ATTENDANCE</p>
          <h1>{role === "manager" ? "Manager" : "Employee"}</h1>
          <p>Sign in to continue to your attendance workspace.</p>
        </div>
        <div className="role-switch" aria-label="Choose account type">
          {["manager", "employee"].map((item) => (
            <button
              key={item}
              type="button"
              className={role === item ? "role-option active" : "role-option"}
              aria-pressed={role === item}
              onClick={() => {
                setRole(item);
                setError("");
              }}
            >
              {item === "manager" ? "Manager" : "Employee"}
            </button>
          ))}
        </div>
        <label>
          Work email
          <input
            type="email"
            autoComplete="username"
            required
            value={email}
            onChange={(event) => setEmail(event.target.value)}
          />
        </label>
        <label>
          Password
          <input
            type="password"
            autoComplete="current-password"
            required
            value={password}
            onChange={(event) => setPassword(event.target.value)}
          />
        </label>
        {error && <p className="error" role="alert">{error}</p>}
        <button className="button primary" disabled={busy}>
          {busy ? "Signing in…" : "Sign in"}
        </button>
      </form>
    </main>
  );
}

function AppHeader({ title, user, onSignOut }) {
  return (
    <header className="topbar">
      <div className="header-identity">
        <div className="dashboard-brand">
          <span className="dashboard-brand-mark" aria-hidden="true">C</span>
          <span className="dashboard-wordmark">
            <strong>CONCAVE</strong>
            <small>TECHNOLOGIES PVT. LIMITED</small>
          </span>
        </div>
        <div className="header-title">
          <p className="eyebrow">EMPLOYEE ATTENDANCE</p>
          <h1>{title}</h1>
        </div>
      </div>
      <div className="manager-info">
        <span>{user.full_name}</span>
        <button className="button secondary" onClick={onSignOut}>Sign out</button>
      </div>
    </header>
  );
}

function ManagerDashboard({ session, onSignOut }) {
  const [tab, setTab] = useState("attendance");
  const [employees, setEmployees] = useState([]);
  const [attendance, setAttendance] = useState([]);
  const [loading, setLoading] = useState(true);
  const [notice, setNotice] = useState("");
  const [pageError, setPageError] = useState("");
  const [shifts, setShifts] = useState([]);
  const [adjustments, setAdjustments] = useState([]);
  const [leaveRequests, setLeaveRequests] = useState([]);
  const [gracePeriod, setGracePeriod] = useState(10);

  async function refresh() {
    setLoading(true);
    setPageError("");
    try {
      const [people, records, shiftRows, adjustmentRows, grace, leaveRows] = await Promise.all([
        api("/api/employees", { token: session.token }),
        api("/api/attendance", { token: session.token }),
        api("/api/shifts", { token: session.token }),
        api("/api/shift-adjustments", { token: session.token }),
        api("/api/grace-period", { token: session.token }),
        api("/api/leave-requests", { token: session.token }),
      ]);
      if (
        ![people, records, shiftRows, adjustmentRows, leaveRows].every(Array.isArray) ||
        !Number.isInteger(grace?.grace_period_minutes)
      ) {
        throw new Error("The server returned unexpected dashboard data. Please refresh and try again.");
      }
      setEmployees(people);
      setAttendance(records);
      setShifts(shiftRows);
      setAdjustments(adjustmentRows);
      setGracePeriod(grace.grace_period_minutes);
      setLeaveRequests(leaveRows);
    } catch (error) {
      if (error.status === 401) onSignOut();
      else setPageError(error.message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    refresh();
  }, [session.token]);

  return (
    <main className="app">
      <AppHeader title="Attendance desk" user={session.user} onSignOut={onSignOut} />
      <nav className="tabs" aria-label="Management">
        {tabs.map(([id, label]) => (
          <button
            key={id}
            className={tab === id ? "tab active" : "tab"}
            aria-current={tab === id ? "page" : undefined}
            onClick={() => setTab(id)}
          >
            {label}
          </button>
        ))}
      </nav>
      {notice && <div className="notice" role="status">{notice}</div>}
      {pageError && <p className="error page-error" role="alert">{pageError}</p>}
      {tab === "attendance" && (
        <section>
          <PageHeading title="Record attendance" text="Identify an employee first, then choose an explicit check-in or check-out action." />
          <RecognitionCamera
            token={session.token}
            onRecorded={async (message) => {
              setNotice(message);
              await refresh();
            }}
          />
          <PageHeading title="Attendance records" text="Organization-wide check-in and check-out activity, including approved leave and WFH." />
          <AttendanceList rows={attendance} loading={loading} />
        </section>
      )}
      {tab === "employees" && (
        <section>
          <PageHeading title="Employees" text={`${employees.length} registered employees`} />
          <EmployeeList
            rows={employees}
            token={session.token}
            loading={loading}
            onDeleted={async (message) => {
              setNotice(message);
              await refresh();
            }}
          />
        </section>
      )}
      {tab === "register" && (
        <section>
          <PageHeading title="Register employee" text="Employee details and a valid single-face photo are required for enrollment." />
          <RegistrationForm
            token={session.token}
            shifts={shifts}
            onRegistered={async (message) => {
              setNotice(message);
              setTab("employees");
              await refresh();
            }}
          />
        </section>
      )}
      {tab === "shifts" && (
        <section>
          <PageHeading title="Shift management" text="Create shifts, edit timings, and assign employees." />
          <ShiftManager
            token={session.token}
            shifts={shifts}
            employees={employees}
            gracePeriod={gracePeriod}
            onChanged={refresh}
          />
        </section>
      )}
      {tab === "adjustments" && (
        <section>
          <PageHeading title="Shift adjustment requests" text="Approve or reject date-specific shift changes." />
          <AdjustmentManager
            token={session.token}
            adjustments={adjustments}
            onChanged={async (message) => {
              setNotice(message);
              await refresh();
            }}
          />
        </section>
      )}
      {tab === "leaves" && (
        <section>
          <PageHeading title="Leave and WFH requests" text="Review pending requests and view previous decisions." />
          <LeaveManager
            token={session.token}
            requests={leaveRequests}
            onChanged={async (message) => {
              setNotice(message);
              await refresh();
            }}
          />
        </section>
      )}
    </main>
  );
}

function EmployeeDashboard({ session, onSignOut }) {
  const [currentYear, currentMonth] = todayInAttendanceTimezone().split("-").map(Number);
  const [attendance, setAttendance] = useState([]);
  const [assignedShift, setAssignedShift] = useState(null);
  const [adjustments, setAdjustments] = useState([]);
  const [leaveRequests, setLeaveRequests] = useState([]);
  const [gracePeriod, setGracePeriod] = useState(10);
  const [timesheetMonth, setTimesheetMonth] = useState(String(currentMonth));
  const [timesheetYear, setTimesheetYear] = useState(String(currentYear));
  const [timesheetBusy, setTimesheetBusy] = useState(false);
  const [timesheetError, setTimesheetError] = useState("");
  const [timesheetSuccess, setTimesheetSuccess] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  async function downloadTimesheet(event) {
    event.preventDefault();
    setTimesheetError("");
    setTimesheetSuccess("");
    setTimesheetBusy(true);
    try {
      const query = new URLSearchParams({ month: timesheetMonth, year: timesheetYear });
      const file = await api(`/api/attendance/me/timesheet?${query}`, { token: session.token });
      if (!(file instanceof Blob)) {
        throw new Error("The server returned an invalid timesheet file.");
      }
      const monthName = new Intl.DateTimeFormat("en-US", { month: "long" })
        .format(new Date(Number(timesheetYear), Number(timesheetMonth) - 1, 1));
      const employeeCode = String(session.user.employee_code || "employee")
        .replace(/[^A-Za-z0-9_-]/g, "_");
      const filename = `Timesheet_${employeeCode}_${monthName}_${timesheetYear}.xlsx`;
      const downloadUrl = URL.createObjectURL(file);
      const link = document.createElement("a");
      link.href = downloadUrl;
      link.download = filename;
      document.body.appendChild(link);
      link.click();
      link.remove();
      window.setTimeout(() => URL.revokeObjectURL(downloadUrl), 1000);
      setTimesheetSuccess(`${filename} downloaded successfully.`);
    } catch (requestError) {
      if (requestError.status === 401) onSignOut();
      else setTimesheetError(requestError.message || "Could not generate the timesheet.");
    } finally {
      setTimesheetBusy(false);
    }
  }

  async function refresh() {
    setError("");
    try {
      const [records, shift, adjustmentRows, grace, leaveRows] = await Promise.all([
        api("/api/attendance/me", { token: session.token }),
        api("/api/my-shift", { token: session.token }).catch((requestError) => {
          if (requestError.status === 409) return null;
          throw requestError;
        }),
        api("/api/my-shift-adjustments", { token: session.token }),
        api("/api/grace-period", { token: session.token }),
        api("/api/leave-requests/me", { token: session.token }),
      ]);
      if (
        ![records, adjustmentRows, leaveRows].every(Array.isArray) ||
        (shift !== null && (typeof shift !== "object" || Array.isArray(shift))) ||
        !Number.isInteger(grace?.grace_period_minutes)
      ) {
        throw new Error("The server returned unexpected dashboard data. Please refresh and try again.");
      }
      setAttendance(records);
      setAssignedShift(shift);
      setAdjustments(adjustmentRows);
      setGracePeriod(grace.grace_period_minutes);
      setLeaveRequests(leaveRows);
    } catch (requestError) {
      if (requestError.status === 401) onSignOut();
      else setError(requestError.message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    refresh();
  }, [session.token]);

  const todayRecord = attendance.find((row) => row.work_date === todayInAttendanceTimezone());

  return (
    <main className="app">
      <AppHeader title="My attendance" user={session.user} onSignOut={onSignOut} />
      <section>
        {error && <p className="error page-error" role="alert">{error}</p>}
        {notice && <div className="notice" role="status">{notice}</div>}
        <PageHeading title="Personal details" text="Your account and attendance information." />
        <div className="panel profile-card">
          <span className="profile-avatar">{initials(session.user.full_name)}</span>
          <dl className="profile-details">
            <div><dt>Name</dt><dd>{session.user.full_name}</dd></div>
            <div><dt>Employee code</dt><dd>{session.user.employee_code}</dd></div>
            <div><dt>Department</dt><dd>{session.user.department}</dd></div>
            <div><dt>Email</dt><dd>{session.user.email}</dd></div>
          </dl>
        </div>
        <PageHeading title="Today's attendance" text="Your attendance status and current working time." />
        <div className="panel today-summary">
          <strong>{todayRecord?.attendance_status || "Not checked in"}</strong>
          <span>{todayRecord?.check_in_at ? `Checked in at ${formatTime(todayRecord.check_in_at)}` : "No check-in recorded today."}</span>
          {todayRecord?.check_in_at && <span>Working time: {formatDuration(todayRecord.working_seconds)}</span>}
          {todayRecord?.approved_leave && <span>Approved leave: {todayRecord.leave_reason}</span>}
          {todayRecord?.approved_wfh && <span>Approved WFH: {todayRecord.leave_reason}</span>}
        </div>
        <PageHeading title="Attendance" text="Enable your camera, identify yourself, then choose Check In or Check Out. Device location is recorded with each action." />
        <RecognitionCamera
          token={session.token}
          selfService
          todayRecord={todayRecord}
          onRecorded={async (message) => {
            setNotice(message);
            await refresh();
          }}
        />
        <PageHeading title="Attendance history" text="Your attendance records, approved leave, and approved WFH dates, newest first." />
        <AttendanceList rows={attendance} loading={loading} />
        <PageHeading title="My Timesheet" text="Download an Excel report of your attendance for a selected month." />
        <form className="panel timesheet-form" onSubmit={downloadTimesheet}>
          <label>
            Month
            <select
              value={timesheetMonth}
              onChange={(event) => setTimesheetMonth(event.target.value)}
              disabled={timesheetBusy}
            >
              {Array.from({ length: 12 }, (_, index) => {
                const month = String(index + 1);
                const label = new Intl.DateTimeFormat("en-US", { month: "long" })
                  .format(new Date(2000, index, 1));
                return <option key={month} value={month}>{label}</option>;
              })}
            </select>
          </label>
          <label>
            Year
            <select
              value={timesheetYear}
              onChange={(event) => setTimesheetYear(event.target.value)}
              disabled={timesheetBusy}
            >
              {Array.from(
                { length: currentYear - 1899 },
                (_, index) => currentYear - index,
              ).map((year) => <option key={year} value={year}>{year}</option>)}
            </select>
          </label>
          <button className="button primary" disabled={timesheetBusy}>
            {timesheetBusy ? "Generating timesheet…" : "Generate & Download Timesheet"}
          </button>
          {timesheetError && <p className="error timesheet-message" role="alert">{timesheetError}</p>}
          {timesheetSuccess && <p className="success timesheet-message" role="status">{timesheetSuccess}</p>}
        </form>
        {assignedShift && (
          <div className="panel profile-card">
            <div>
              <p className="eyebrow">MY ASSIGNED SHIFT</p>
              <h3>{assignedShift.shift_name}</h3>
              <p>{formatTimeOnly(assignedShift.start_time)} - {formatTimeOnly(assignedShift.end_time)}</p>
              <p className="help-text">Grace period: {gracePeriod} minutes</p>
            </div>
          </div>
        )}
        <PageHeading title="Shift adjustment request" text="Request date-specific start and end times." />
        <ShiftAdjustmentForm
          token={session.token}
          assignedShift={assignedShift}
          onSubmitted={async () => {
            setNotice("Shift adjustment request submitted successfully.");
            const requests = await api("/api/my-shift-adjustments", { token: session.token });
            if (!Array.isArray(requests)) {
              throw new Error("Unexpected shift adjustment history response.");
            }
            setAdjustments(requests);
          }}
        />
        <PageHeading title="Adjustment request history" text="Your pending, approved, and rejected requests." />
        <AdjustmentHistory adjustments={adjustments} />
        <PageHeading title="Apply for leave or WFH" text="Submit a date or date range for manager approval." />
        <LeaveRequestForm
          token={session.token}
          onSubmitted={async (requestType) => {
            setNotice(`${requestType === "wfh" ? "WFH" : "Leave"} request submitted successfully.`);
            await refresh();
          }}
        />
        <PageHeading title="Leave and WFH request history" text="Track pending requests and manager decisions." />
        <LeaveHistory requests={leaveRequests} />
      </section>
    </main>
  );
}

function PageHeading({ title, text }) {
  return <div className="page-heading"><h2>{title}</h2><p>{text}</p></div>;
}

function StatusBadge({ status }) {
  const normalized = String(status || "pending").toLowerCase();
  const label = normalized.charAt(0).toUpperCase() + normalized.slice(1);
  return <span className={`status-badge status-${normalized}`}>{label}</span>;
}

function RecognitionCamera({ token, selfService = false, todayRecord, onRecorded }) {
  const videoRef = useRef(null);
  const streamRef = useRef(null);
  const [cameraReady, setCameraReady] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState("");
  const [identifiedEmployee, setIdentifiedEmployee] = useState(null);

  useEffect(() => () => {
    streamRef.current?.getTracks().forEach((track) => track.stop());
  }, []);

  async function startCamera() {
    setError("");
    try {
      if (!navigator.mediaDevices?.getUserMedia) {
        throw new Error("Camera access requires a supported browser and a secure connection.");
      }
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: "user" },
        audio: false,
      });
      streamRef.current?.getTracks().forEach((track) => track.stop());
      streamRef.current = stream;
      if (videoRef.current) videoRef.current.srcObject = stream;
      setCameraReady(true);
    } catch (cameraError) {
      setError(cameraError.message || "Camera access was denied.");
    }
  }

  function stopCamera() {
    streamRef.current?.getTracks().forEach((track) => track.stop());
    streamRef.current = null;
    if (videoRef.current) videoRef.current.srcObject = null;
    setCameraReady(false);
    setIdentifiedEmployee(null);
  }

  async function captureImage() {
    const video = videoRef.current;
    if (!video || video.readyState < 2 || !video.videoWidth) {
      throw new Error("Start the camera and wait for the preview before identifying.");
    }
    const canvas = document.createElement("canvas");
    canvas.width = video.videoWidth;
    canvas.height = video.videoHeight;
    const context = canvas.getContext("2d");
    if (!context) throw new Error("Could not capture an image from the camera.");
    context.drawImage(video, 0, 0);
    const image = await new Promise((resolve) => canvas.toBlob(resolve, "image/jpeg", 0.9));
    if (!image) throw new Error("Could not capture an image from the camera.");
    return image;
  }

  async function identify() {
    setBusy(true);
    setError("");
    setResult("");
    try {
      const image = await captureImage();
      const body = new FormData();
      body.append("image", image, "attendance-camera.jpg");
      const identity = await api(
        selfService ? "/api/attendance/me/identify" : "/api/attendance/identify",
        { method: "POST", token, body },
      );
      if (
        !identity ||
        typeof identity.employee_name !== "string" ||
        typeof identity.employee_code !== "string" ||
        typeof identity.recognition_token !== "string"
      ) {
        throw new Error("The server returned an invalid face identification response. Please try again.");
      }
      setIdentifiedEmployee(identity);
    } catch (requestError) {
      setIdentifiedEmployee(null);
      setError(requestError.message || "Face identification failed.");
    } finally {
      setBusy(false);
    }
  }

  async function record(action) {
    if (!identifiedEmployee?.recognition_token) {
      setError("Identify the employee before recording attendance.");
      return;
    }
    setBusy(true);
    setError("");
    setResult("");
    try {
      const location = await getBrowserLocation();
      const body = new FormData();
      body.append("action", action);
      body.append("recognition_token", identifiedEmployee.recognition_token);
      body.append("latitude", String(location.latitude));
      body.append("longitude", String(location.longitude));
      const response = await api(
        selfService ? "/api/attendance/me/record" : "/api/attendance/record",
        { method: "POST", token, body },
      );
      const message = typeof response?.message === "string"
        ? response.message
        : "Attendance recorded successfully.";
      setResult(message);
      setIdentifiedEmployee(null);
      await onRecorded(message);
    } catch (requestError) {
      setError(requestError.message || "Could not record attendance.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="panel camera-panel">
      <div className="camera-frame">
        <video ref={videoRef} autoPlay muted playsInline />
        {!cameraReady && <span className="camera-placeholder">Camera preview</span>}
      </div>
      <div className="camera-controls">
        {!cameraReady ? (
          <button className="button secondary" onClick={startCamera}>Enable camera</button>
        ) : (
          <>
            <button className="button secondary" disabled={busy} onClick={stopCamera}>Turn camera off</button>
            <button className="button primary" disabled={busy} onClick={identify}>
              {busy && !identifiedEmployee ? "Identifying…" : "Identify Employee"}
            </button>
          </>
        )}
      </div>
      {identifiedEmployee && (
        <div className="identified-employee">
          <div>
            <p className="eyebrow">IDENTIFIED EMPLOYEE</p>
            <strong>{identifiedEmployee.employee_name}</strong>
            <span>{identifiedEmployee.employee_code} · {identifiedEmployee.department || "—"}</span>
          </div>
          <div className="camera-controls action-controls">
            <button
              className="button primary"
              disabled={busy || (selfService && (todayRecord?.approved_leave || Boolean(todayRecord?.check_in_at)))}
              onClick={() => record("check_in")}
            >
              {busy ? "Recording…" : "Check In"}
            </button>
            <button
              className="button primary"
              disabled={busy || (selfService && (!todayRecord?.check_in_at || Boolean(todayRecord?.check_out_at)))}
              onClick={() => record("check_out")}
            >
              {busy ? "Recording…" : "Check Out"}
            </button>
          </div>
        </div>
      )}
      {error && <p className="error camera-message" role="alert">{error}</p>}
      {todayRecord?.attendance_status === "On Leave" && <p className="help-text">You have approved leave today, so attendance is not required.</p>}
      <p className="help-text">Location is captured when an attendance action is submitted; it is not used to restrict attendance.</p>
      {result && <p className="success camera-message" role="status">{result}</p>}
    </section>
  );
}

function RegistrationForm({ token, shifts, onRegistered }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function submit(event) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const formElement = event.currentTarget;
      const employee = await api("/api/employees", {
        method: "POST",
        token,
        body: new FormData(formElement),
      });
      formElement.reset();
      await onRegistered(`${employee.full_name} (${employee.employee_code}) was registered.`);
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="panel registration-form" onSubmit={submit}>
      <label>Full name<input name="full_name" required minLength="2" maxLength="160" /></label>
      <label>Employee code<input name="employee_code" required maxLength="40" /></label>
      <label>Department<input name="department" maxLength="120" placeholder="General" /></label>
      <label>Email<input name="email" type="email" autoComplete="email" required maxLength="320" /></label>
      <label>Password<input name="password" type="password" autoComplete="new-password" required maxLength="128" /></label>
      <label>
        Assigned shift
        <select name="shift_id" required>
          <option value="">Select shift</option>
          {shifts.map((shift) => (
            <option key={shift.id} value={shift.id}>
              {shift.shift_name} ({formatTimeOnly(shift.start_time)} - {formatTimeOnly(shift.end_time)})
            </option>
          ))}
        </select>
      </label>
      <label>Employee photo<input name="photo" type="file" accept="image/jpeg,image/png,image/webp" required /></label>
      <p className="help-text">Use a clear JPEG, PNG, or WebP image with exactly one visible face (maximum 6 MB). Attendance uses the live webcam, not this photo.</p>
      {error && <p className="error" role="alert">{error}</p>}
      <button className="button primary" disabled={busy}>{busy ? "Enrolling face…" : "Register employee"}</button>
    </form>
  );
}

function EmployeeList({ rows, token, loading, onDeleted }) {
  const [deletingId, setDeletingId] = useState(null);
  const [error, setError] = useState("");

  async function deleteEmployee(employee) {
    if (!window.confirm(`Delete ${employee.full_name} (${employee.employee_code}) and all their attendance records?`)) {
      return;
    }

    setDeletingId(employee.id);
    setError("");
    try {
      await api(`/api/employees/${employee.id}`, {
        method: "DELETE",
        token,
      });
      await onDeleted(`${employee.full_name} (${employee.employee_code}) was deleted.`);
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setDeletingId(null);
    }
  }

  if (loading) return <p className="panel empty">Loading employees…</p>;
  if (!rows.length) return <p className="panel empty">No employees are registered yet.</p>;
  return (
    <>
      {error && <p className="error page-error" role="alert">{error}</p>}
      <div className="panel table-wrap">
        <table>
          <thead><tr><th>Photo</th><th>Name</th><th>Employee code</th><th>Department</th><th>Action</th></tr></thead>
          <tbody>
            {rows.map((employee) => (
              <tr key={employee.id}>
                <td><EmployeePhoto employee={employee} token={token} /></td>
                <td>{employee.full_name}</td>
                <td>{employee.employee_code}</td>
                <td>{employee.department}</td>
                <td>
                  <button
                    type="button"
                    className="button danger"
                    disabled={deletingId !== null}
                    onClick={() => deleteEmployee(employee)}
                  >
                    {deletingId === employee.id ? "Deleting…" : "Delete"}
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}

function EmployeePhoto({ employee, token }) {
  const [url, setUrl] = useState("");
  const [unavailable, setUnavailable] = useState(false);

  useEffect(() => {
    setUrl("");
    setUnavailable(false);
    if (!employee.photo_url) return undefined;
    let active = true;
    let objectUrl = "";
    api(employee.photo_url, { token })
      .then((blob) => {
        objectUrl = URL.createObjectURL(blob);
        if (active) setUrl(objectUrl);
        else URL.revokeObjectURL(objectUrl);
      })
      .catch(() => {
        if (active) setUnavailable(true);
      });
    return () => {
      active = false;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [employee.photo_url, token]);

  if (url) return <img className="employee-photo" src={url} alt={employee.full_name} />;
  if (unavailable) return <span className="employee-initials" title="Photo could not be loaded">!</span>;
  return <span className="employee-initials">{initials(employee.full_name)}</span>;
}

function ShiftManager({ token, shifts, employees, gracePeriod, onChanged }) {
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [editingId, setEditingId] = useState("");

  async function saveShift(event) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const form = new FormData(event.currentTarget);
      const payload = {
        shift_name: form.get("shift_name"),
        start_time: form.get("start_time"),
        end_time: form.get("end_time"),
      };
      await api(editingId ? `/api/shifts/${editingId}` : "/api/shifts", {
        method: editingId ? "PUT" : "POST",
        token,
        body: payload,
      });
      event.currentTarget.reset();
      setEditingId("");
      await onChanged();
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setBusy(false);
    }
  }

  async function assignShift(employeeId, shiftId) {
    setError("");
    try {
      await api(`/api/employees/${employeeId}/shift`, {
        method: "PUT",
        token,
        body: { shift_id: Number(shiftId) },
      });
      await onChanged();
    } catch (requestError) {
      setError(requestError.message);
    }
  }

  async function updateGrace(event) {
    event.preventDefault();
    setError("");
    try {
      await api("/api/grace-period", {
        method: "PUT",
        token,
        body: { grace_period_minutes: Number(new FormData(event.currentTarget).get("grace")) },
      });
      await onChanged();
    } catch (requestError) {
      setError(requestError.message);
    }
  }

  return (
    <>
      {error && <p className="error page-error" role="alert">{error}</p>}
      <form key={editingId || "new"} className="panel registration-form" onSubmit={saveShift}>
        <label>Shift name<input name="shift_name" required maxLength="80" defaultValue={editingId ? shifts.find((shift) => String(shift.id) === editingId)?.shift_name || "" : ""} /></label>
        <label>Start time<input name="start_time" type="time" required defaultValue={editingId ? shifts.find((shift) => String(shift.id) === editingId)?.start_time || "" : ""} /></label>
        <label>End time<input name="end_time" type="time" required defaultValue={editingId ? shifts.find((shift) => String(shift.id) === editingId)?.end_time || "" : ""} /></label>
        {editingId && (
          <button type="button" className="button secondary" onClick={() => setEditingId("")}>Cancel edit</button>
        )}
        <button className="button primary" disabled={busy}>{busy ? "Saving…" : editingId ? "Update shift" : "Create shift"}</button>
      </form>
      <div className="panel table-wrap">
        <table>
          <thead><tr><th>Shift</th><th>Start</th><th>End</th><th>Action</th></tr></thead>
          <tbody>
            {shifts.map((shift) => (
              <tr key={shift.id}>
                <td>{shift.shift_name}</td>
                <td>{formatTimeOnly(shift.start_time)}</td>
                <td>{formatTimeOnly(shift.end_time)}</td>
                <td><button type="button" className="button secondary" onClick={() => setEditingId(String(shift.id))}>Edit</button></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <form className="panel registration-form" onSubmit={updateGrace}>
        <label>Grace period (minutes)<input name="grace" type="number" min="0" max="120" defaultValue={gracePeriod} required /></label>
        <button className="button primary">Save grace period</button>
      </form>
      <div className="panel table-wrap">
        <table>
          <thead><tr><th>Employee</th><th>Code</th><th>Assigned shift</th></tr></thead>
          <tbody>
            {employees.map((employee) => (
              <tr key={employee.id}>
                <td>{employee.full_name}</td>
                <td>{employee.employee_code}</td>
                <td>
                  <select value={employee.shift_id || ""} onChange={(event) => assignShift(employee.id, event.target.value)}>
                    {shifts.map((shift) => <option key={shift.id} value={shift.id}>{shift.shift_name}</option>)}
                  </select>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}

function AdjustmentManager({ token, adjustments, onChanged }) {
  const [error, setError] = useState("");
  const [busyId, setBusyId] = useState(null);
  async function decide(request, action) {
    const comment = window.prompt("Optional manager comment:", "") ?? "";
    setError("");
    setBusyId(request.id);
    try {
      await api(`/api/shift-adjustments/${request.id}/${action}`, {
        method: "POST",
        token,
        body: { manager_comment: comment || null },
      });
      await onChanged(`${request.employee_name}'s shift adjustment was ${action}d.`);
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setBusyId(null);
    }
  }
  const pending = adjustments.filter((request) => request.status === "pending");
  const approved = adjustments.filter((request) => request.status === "approved");
  const rejected = adjustments.filter((request) => request.status === "rejected");
  function requestTable(rows, allowDecisions) {
    if (!rows.length) return <p className="panel empty">No requests in this section.</p>;
    return (
      <div className="panel table-wrap">
        <table>
          <thead><tr><th>Employee</th><th>Date</th><th>Original</th><th>Requested</th><th>Reason</th><th>Status</th><th>Comment</th><th>Action</th></tr></thead>
          <tbody>
            {rows.map((request) => (
              <tr key={request.id}>
                <td>{request.employee_name}</td>
                <td>{formatDate(request.attendance_date)}</td>
                <td>{request.original_shift_name}</td>
                <td>{formatTimeOnly(request.requested_start_time)} - {formatTimeOnly(request.requested_end_time)}</td>
                <td>{request.reason}</td>
                <td><StatusBadge status={request.status} /></td>
                <td>{request.manager_comment || "—"}</td>
                <td>
                  {allowDecisions && (
                    <>
                      <button className="button primary" disabled={busyId !== null} onClick={() => decide(request, "approve")}>Approve</button>{" "}
                      <button className="button danger" disabled={busyId !== null} onClick={() => decide(request, "reject")}>Reject</button>
                    </>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    );
  }
  return (
    <>
      {error && <p className="error page-error" role="alert">{error}</p>}
      <PageHeading title={`Pending requests (${pending.length})`} text="Requests requiring a manager decision." />
      {requestTable(pending, true)}
      <PageHeading title={`Approved requests (${approved.length})`} text="Requests approved by a manager." />
      {requestTable(approved, false)}
      <PageHeading title={`Rejected requests (${rejected.length})`} text="Requests rejected by a manager." />
      {requestTable(rejected, false)}
    </>
  );
}

function ShiftAdjustmentForm({ token, assignedShift, onSubmitted }) {
  const submitting = useRef(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const [busy, setBusy] = useState(false);
  async function submit(event) {
    event.preventDefault();
    if (submitting.current) return;
    submitting.current = true;
    const formElement = event.currentTarget;
    setBusy(true);
    setError("");
    setSuccess("");
    try {
      const form = new FormData(formElement);
      await api("/api/shift-adjustments", {
        method: "POST",
        token,
        body: {
          attendance_date: form.get("attendance_date"),
          requested_start_time: form.get("requested_start_time"),
          requested_end_time: form.get("requested_end_time"),
          reason: form.get("reason"),
        },
      });
      formElement.reset();
      setSuccess("Shift adjustment request submitted successfully.");
    } catch (requestError) {
      setError(requestError.message);
      setBusy(false);
      submitting.current = false;
      return;
    }
    try {
      await onSubmitted();
    } catch {
      setError("Request submitted successfully, but the request history could not be refreshed.");
    } finally {
      setBusy(false);
      submitting.current = false;
    }
  }
  return (
    <form className="panel registration-form" onSubmit={submit}>
      {assignedShift && <p className="help-text">Assigned shift: {assignedShift.shift_name} ({formatTimeOnly(assignedShift.start_time)} - {formatTimeOnly(assignedShift.end_time)})</p>}
      <label>Attendance date<input name="attendance_date" type="date" required /></label>
      <label>Requested start time<input name="requested_start_time" type="time" required /></label>
      <label>Requested end time<input name="requested_end_time" type="time" required /></label>
      <label>Reason<textarea name="reason" minLength="3" maxLength="500" required /></label>
      {error && <p className="error" role="alert">{error}</p>}
      {success && <p className="success" role="status">{success}</p>}
      <button className="button primary" disabled={busy}>{busy ? "Submitting…" : "Submit request"}</button>
    </form>
  );
}

function LeaveRequestForm({ token, onSubmitted }) {
  const submitting = useRef(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const [busy, setBusy] = useState(false);
  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");

  async function submit(event) {
    event.preventDefault();
    if (submitting.current) return;
    submitting.current = true;
    const formElement = event.currentTarget;
    let requestType = "leave";
    setError("");
    setSuccess("");
    setBusy(true);
    try {
      const form = new FormData(formElement);
      requestType = form.get("request_type");
      await api("/api/leave-requests", {
        method: "POST",
        token,
        body: {
          start_date: form.get("start_date"),
          end_date: form.get("end_date"),
          request_type: requestType,
          reason: form.get("reason"),
        },
      });
      formElement.reset();
      setStartDate("");
      setEndDate("");
      setSuccess(`${requestType === "wfh" ? "WFH" : "Leave"} request submitted successfully.`);
    } catch (requestError) {
      setError(requestError.message);
      setBusy(false);
      submitting.current = false;
      return;
    }
    try {
      await onSubmitted(requestType);
    } catch {
      setError("Request submitted successfully, but the request history could not be refreshed.");
    } finally {
      setBusy(false);
      submitting.current = false;
    }
  }

  return (
    <form className="panel registration-form" onSubmit={submit}>
      <label>Request type<select name="request_type" required defaultValue="leave"><option value="leave">Leave</option><option value="wfh">Work From Home (WFH)</option></select></label>
      <label>First requested date<input name="start_date" type="date" min={todayInAttendanceTimezone()} value={startDate} onChange={(event) => {
        const nextStartDate = event.target.value;
        setStartDate(nextStartDate);
        if (endDate && endDate > dateAfter(nextStartDate, 89)) setEndDate("");
      }} required /></label>
      <label>Last requested date<input name="end_date" type="date" min={startDate || todayInAttendanceTimezone()} max={dateAfter(startDate, 89)} value={endDate} onChange={(event) => setEndDate(event.target.value)} required /></label>
      <p className="help-text">A single request can cover up to 90 consecutive calendar days.</p>
      <label>Reason<textarea name="reason" minLength="3" maxLength="500" required /></label>
      {error && <p className="error" role="alert">{error}</p>}
      {success && <p className="success" role="status">{success}</p>}
      <button className="button primary" disabled={busy}>{busy ? "Submitting…" : "Submit request"}</button>
    </form>
  );
}

function LeaveHistory({ requests }) {
  if (!requests.length) return <p className="panel empty">No leave requests yet.</p>;
  return (
    <div className="panel table-wrap">
      <table>
        <thead><tr><th>Type</th><th>Dates</th><th>Reason</th><th>Status</th><th>Manager comment</th></tr></thead>
        <tbody>
          {requests.map((request) => (
            <tr key={request.id}>
              <td>{request.request_type === "wfh" ? "Work From Home (WFH)" : "Leave"}</td>
              <td>{formatDate(request.start_date)}{request.end_date !== request.start_date && ` - ${formatDate(request.end_date)}`}</td>
              <td>{request.reason}</td>
              <td><StatusBadge status={request.status} /></td>
              <td>{request.manager_comment || "—"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function LeaveManager({ token, requests, onChanged }) {
  const [error, setError] = useState("");
  const [busyId, setBusyId] = useState(null);

  async function decide(request, action) {
    const comment = window.prompt("Optional manager comment:", "") ?? "";
    setError("");
    setBusyId(request.id);
    try {
      await api(`/api/leave-requests/${request.id}/${action}`, {
        method: "POST",
        token,
        body: { manager_comment: comment || null },
      });
      await onChanged(`${request.employee_name}'s leave request was ${action}d.`);
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setBusyId(null);
    }
  }

  if (!requests.length) return <p className="panel empty">No leave requests.</p>;
  return (
    <>
      {error && <p className="error page-error" role="alert">{error}</p>}
      <div className="panel table-wrap">
        <table>
          <thead><tr><th>Employee</th><th>Code</th><th>Type</th><th>Dates</th><th>Reason</th><th>Status</th><th>Manager comment</th><th>Action</th></tr></thead>
          <tbody>
            {requests.map((request) => (
              <tr key={request.id}>
                <td>{request.employee_name}</td>
                <td>{request.employee_code}</td>
                <td>{request.request_type === "wfh" ? "Work From Home (WFH)" : "Leave"}</td>
                <td>{formatDate(request.start_date)}{request.end_date !== request.start_date && ` - ${formatDate(request.end_date)}`}</td>
                <td>{request.reason}</td>
                <td><StatusBadge status={request.status} /></td>
                <td>{request.manager_comment || "—"}</td>
                <td>
                  {request.status === "pending" && (
                    <>
                      <button className="button primary" disabled={busyId !== null} onClick={() => decide(request, "approve")}>Approve</button>{" "}
                      <button className="button danger" disabled={busyId !== null} onClick={() => decide(request, "reject")}>Reject</button>
                    </>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}

function AdjustmentHistory({ adjustments }) {
  if (!adjustments.length) return <p className="panel empty">No adjustment requests.</p>;
  return (
    <div className="panel table-wrap">
      <table>
        <thead><tr><th>Date</th><th>Requested</th><th>Reason</th><th>Status</th><th>Manager comment</th></tr></thead>
        <tbody>
          {adjustments.map((request) => (
            <tr key={request.id}>
              <td>{formatDate(request.attendance_date)}</td>
              <td>{formatTimeOnly(request.requested_start_time)} - {formatTimeOnly(request.requested_end_time)}</td>
              <td>{request.reason}</td>
              <td><StatusBadge status={request.status} /></td>
              <td>{request.manager_comment || "—"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function AttendanceList({ rows, loading }) {
  if (loading) return <p className="panel empty">Loading attendance…</p>;
  if (!rows.length) return <p className="panel empty">No attendance records yet.</p>;
  return (
    <div className="panel table-wrap">
      <table>
        <thead>
          <tr>
            <th>Employee</th><th>Code</th><th>Date</th><th>Check in</th>
            <th>Check-in location</th><th>Check out</th><th>Check-out location</th>
            <th>Scheduled start</th><th>Scheduled end</th><th>Attendance status</th><th>Hours</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={`${row.record_type}-${row.id}-${row.work_date}`}>
              <td>{row.employee_name}</td>
              <td>{row.employee_code}</td>
              <td>{formatDate(row.work_date)}</td>
              <td>{formatTime(row.check_in_at)}</td>
              <td><LocationLink latitude={row.check_in_latitude} longitude={row.check_in_longitude} /></td>
              <td>{formatTime(row.check_out_at)}</td>
              <td><LocationLink latitude={row.check_out_latitude} longitude={row.check_out_longitude} /></td>
              <td>{formatTimeOnly(row.scheduled_start_time)}</td>
              <td>{formatTimeOnly(row.scheduled_end_time)}</td>
              <td>
                {row.attendance_status || "Incomplete"}
                {row.approved_leave && row.record_type === "attendance" ? " · Approved leave" : ""}
                {row.approved_wfh && row.record_type === "attendance" ? " · Approved WFH" : ""}
              </td>
              <td>{formatDuration(row.working_seconds)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
