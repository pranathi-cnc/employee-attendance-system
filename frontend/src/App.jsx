import React, { useEffect, useRef, useState } from "react";
import { api } from "./api.js";

const SESSION_KEY = "attendance-manager-session";
const managerNavigation = [
  { id: "overview", label: "Overview", icon: "overview" },
  { id: "employees", label: "Employees", icon: "employees" },
  { id: "attendance", label: "Attendance", icon: "attendance" },
  { id: "shifts", label: "Shifts", icon: "shifts" },
  { id: "leave", label: "Leave Requests", icon: "leave" },
  { id: "wfh", label: "WFH Requests", icon: "home" },
  { id: "reports", label: "Reports", icon: "reports" },
];
const employeeNavigation = [
  { id: "overview", label: "Overview", icon: "overview" },
  { id: "attendance", label: "My Attendance", icon: "attendance" },
  { id: "mark", label: "Mark Attendance", icon: "camera" },
  { id: "timesheet", label: "My Timesheet", icon: "download" },
  { id: "leave", label: "Leave Requests", icon: "leave" },
  { id: "wfh", label: "WFH Requests", icon: "home" },
  { id: "profile", label: "My Profile", icon: "profile" },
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

function Icon({ name, size = 18 }) {
  const paths = {
    overview: <><rect x="3" y="3" width="7" height="7" rx="1" /><rect x="14" y="3" width="7" height="7" rx="1" /><rect x="14" y="14" width="7" height="7" rx="1" /><rect x="3" y="14" width="7" height="7" rx="1" /></>,
    employees: <><path d="M16 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2" /><circle cx="10" cy="7" r="4" /><path d="M20 21v-2a4 4 0 0 0-3-3.87M16 3.13a4 4 0 0 1 0 7.75" /></>,
    attendance: <><rect x="3" y="4" width="18" height="17" rx="2" /><path d="M16 2v4M8 2v4M3 10h18M8 15h3" /></>,
    shifts: <><circle cx="12" cy="12" r="9" /><path d="M12 7v5l3 2" /></>,
    leave: <><path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20" /><path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2Z" /><path d="m9 10 2 2 4-4" /></>,
    home: <><path d="m3 10 9-7 9 7" /><path d="M5 9v11h14V9M9 20v-6h6v6" /></>,
    reports: <><path d="M4 19V5M4 19h17" /><path d="m7 15 4-4 3 2 6-7" /></>,
    camera: <><path d="M14 4h-4l-2 3H5a2 2 0 0 0-2 2v10a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2V9a2 2 0 0 0-2-2h-3l-2-3Z" /><circle cx="12" cy="13" r="3" /></>,
    download: <><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4" /><path d="m7 10 5 5 5-5M12 15V3" /></>,
    profile: <><circle cx="12" cy="8" r="4" /><path d="M5 21a7 7 0 0 1 14 0" /></>,
    logout: <><path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4" /><path d="m16 17 5-5-5-5M21 12H9" /></>,
    menu: <><path d="M4 6h16M4 12h16M4 18h16" /></>,
    chevron: <><path d="m9 18 6-6-6-6" /></>,
    search: <><circle cx="11" cy="11" r="7" /><path d="m20 20-4-4" /></>,
    bell: <><path d="M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9" /><path d="M10 21h4" /></>,
    clock: <><circle cx="12" cy="12" r="9" /><path d="M12 7v5l3 2" /></>,
    arrow: <><path d="M7 17 17 7M7 7h10v10" /></>,
    close: <><path d="m18 6-12 12M6 6l12 12" /></>,
  };
  return (
    <svg aria-hidden="true" width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round">
      {paths[name] || paths.overview}
    </svg>
  );
}

function DashboardLayout({ title, user, role, section, onNavigate, onSignOut, children, badges = {} }) {
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const navigation = role === "manager" ? managerNavigation : employeeNavigation;
  const current = navigation.find((item) => item.id === section);

  return (
    <div className={`workspace ${collapsed ? "sidebar-collapsed" : ""}`}>
      {mobileOpen && <button className="sidebar-backdrop" aria-label="Close navigation" onClick={() => setMobileOpen(false)} />}
      <aside className={`sidebar ${mobileOpen ? "sidebar-open" : ""}`}>
        <div className="sidebar-brand">
          <span className="brand-symbol">C</span>
          <span className="sidebar-brand-copy"><strong>CONCAVE</strong><small>WORKFORCE</small></span>
          <button className="icon-button sidebar-collapse" aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"} onClick={() => setCollapsed(!collapsed)}>
            <Icon name="chevron" />
          </button>
        </div>
        <div className="sidebar-section-label">WORKSPACE</div>
        <nav className="side-nav" aria-label={`${role} navigation`}>
          {navigation.map((item) => (
            <button
              key={item.id}
              title={collapsed ? item.label : undefined}
              className={`side-nav-item ${section === item.id ? "active" : ""}`}
              aria-current={section === item.id ? "page" : undefined}
              onClick={() => {
                onNavigate(item.id);
                setMobileOpen(false);
              }}
            >
              <Icon name={item.icon} />
              <span className="side-nav-label">{item.label}</span>
              {badges[item.id] > 0 && <span className="nav-count">{badges[item.id]}</span>}
            </button>
          ))}
        </nav>
        <div className="sidebar-bottom">
          <div className="sidebar-user">
            <span className="avatar">{initials(user.full_name)}</span>
            <span className="sidebar-user-copy"><strong>{user.full_name}</strong><small>{role === "manager" ? "Manager" : "Employee"} · {user.employee_code}</small></span>
          </div>
          <button className="side-nav-item signout-item" onClick={onSignOut} title={collapsed ? "Sign out" : undefined}>
            <Icon name="logout" /><span className="side-nav-label">Sign out</span>
          </button>
        </div>
      </aside>
      <div className="workspace-main">
        <header className="topbar">
          <button className="icon-button mobile-menu" aria-label="Open navigation" onClick={() => setMobileOpen(true)}><Icon name="menu" /></button>
          <div className="header-title">
            <p className="eyebrow">{role === "manager" ? "MANAGER WORKSPACE" : "EMPLOYEE WORKSPACE"}</p>
            <h1>{title}</h1>
          </div>
          <div className="header-actions">
            <span className="today-date">{new Intl.DateTimeFormat(undefined, { weekday: "short", month: "short", day: "numeric" }).format(new Date())}</span>
            <span className="header-divider" />
            <span className="header-greeting">Welcome, <strong>{user.full_name.split(" ")[0]}</strong></span>
            <span className="avatar avatar-small">{initials(user.full_name)}</span>
          </div>
        </header>
        <main className="content-area">
          <div className="content-intro">
            <div><h2>{current?.label || title}</h2><p>{role === "manager" ? "Manage your team and daily operations." : "Your attendance and workplace information, all in one place."}</p></div>
          </div>
          {children}
        </main>
      </div>
    </div>
  );
}

function ManagerDashboard({ session, onSignOut }) {
  const [section, setSection] = useState("overview");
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

  const pendingLeave = leaveRequests.filter((request) => request.status === "pending");
  const pendingAdjustments = adjustments.filter((request) => request.status === "pending");
  const pendingLeaveCount = pendingLeave.filter((request) => request.request_type === "leave").length;
  const pendingWfhCount = pendingLeave.filter((request) => request.request_type === "wfh").length;
  const titles = {
    overview: "Overview",
    employees: "Employees",
    attendance: "Attendance",
    shifts: "Shifts & adjustments",
    leave: "Leave requests",
    wfh: "Work from home",
    reports: "Reports",
  };
  const today = todayInAttendanceTimezone();
  const todayRows = attendance.filter((row) => row.work_date === today && row.record_type === "attendance");
  const presentToday = new Set(todayRows.filter((row) => row.check_in_at).map((row) => row.employee_id)).size;
  const lateToday = new Set(todayRows.filter((row) => String(row.attendance_status).toLowerCase().includes("late")).map((row) => row.employee_id)).size;
  const pendingTotal = pendingLeave.length + pendingAdjustments.length;

  return (
    <DashboardLayout
      title={titles[section]}
      user={session.user}
      role="manager"
      section={section}
      onNavigate={setSection}
      onSignOut={onSignOut}
      badges={{ leave: pendingLeaveCount, wfh: pendingWfhCount }}
    >
      {notice && <div className="toast toast-success" role="status">{notice}<button className="icon-button" aria-label="Dismiss notification" onClick={() => setNotice("")}><Icon name="close" size={16} /></button></div>}
      {pageError && <p className="error page-error" role="alert">{pageError}</p>}
      {section === "overview" && (
        <ManagerOverview
          employees={employees}
          attendance={attendance}
          todayRows={todayRows}
          presentToday={presentToday}
          lateToday={lateToday}
          pendingTotal={pendingTotal}
          pendingLeave={pendingLeave}
          pendingAdjustments={pendingAdjustments}
          loading={loading}
          onNavigate={setSection}
        />
      )}
      {section === "employees" && (
        <>
          <div className="section-toolbar">
            <div><strong>{employees.length}</strong><span> team members</span></div>
            <button className="button primary" onClick={() => document.getElementById("employee-registration")?.scrollIntoView({ behavior: "smooth" })}>Add employee</button>
          </div>
          <EmployeeList rows={employees} token={session.token} loading={loading} onDeleted={async (message) => { setNotice(message); await refresh(); }} />
          <PageHeading title="Register employee" text="Add a team member and enroll their face for attendance." />
          <div id="employee-registration"><RegistrationForm token={session.token} shifts={shifts} onRegistered={async (message) => { setNotice(message); await refresh(); }} /></div>
        </>
      )}
      {section === "attendance" && (
        <>
          <PageHeading title="Record attendance" text="Identify an employee, then choose the explicit check-in or check-out action." />
          <RecognitionCamera token={session.token} onRecorded={async (message) => { setNotice(message); await refresh(); }} />
          <PageHeading title="Attendance records" text="Review attendance, working hours, locations, and status." />
          <AttendanceExplorer rows={attendance} loading={loading} />
        </>
      )}
      {section === "shifts" && (
        <>
          <PageHeading title="Shift management" text="Manage schedules, employee assignments, and grace period." />
          <ShiftManager token={session.token} shifts={shifts} employees={employees} gracePeriod={gracePeriod} onChanged={refresh} />
          <PageHeading title={`Shift adjustment requests · ${pendingAdjustments.length} pending`} text="Review date-specific schedule change requests." />
          <AdjustmentManager adjustments={adjustments} onChanged={async (message) => { setNotice(message); await refresh(); }} />
        </>
      )}
      {section === "leave" && <LeaveManager token={session.token} requests={leaveRequests} requestType="leave" onChanged={async (message) => { setNotice(message); await refresh(); }} />}
      {section === "wfh" && <LeaveManager token={session.token} requests={leaveRequests} requestType="wfh" onChanged={async (message) => { setNotice(message); await refresh(); }} />}
      {section === "reports" && (
        <>
          <div className="report-banner"><div><p className="eyebrow">ATTENDANCE REPORT</p><h3>Team attendance export</h3><p>Filter attendance records and export the current view as a CSV report.</p></div><Icon name="reports" size={28} /></div>
          <AttendanceExplorer rows={attendance} loading={loading} exportCsv />
        </>
      )}
    </DashboardLayout>
  );
}

function EmployeeDashboard({ session, onSignOut }) {
  const [currentYear, currentMonth] = todayInAttendanceTimezone().split("-").map(Number);
  const [section, setSection] = useState("overview");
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
  const titles = {
    overview: "Overview",
    attendance: "My attendance",
    mark: "Mark attendance",
    timesheet: "My timesheet",
    leave: "Leave requests",
    wfh: "Work from home",
    profile: "My profile",
  };
  const filteredAttendance = attendance.filter((row) => {
    const [year, month] = row.work_date.split("-").map(Number);
    return year === Number(timesheetYear) && month === Number(timesheetMonth) && row.record_type === "attendance";
  });
  const monthSeconds = filteredAttendance.reduce(
    (total, row) => total + (row.check_in_at && row.check_out_at ? row.working_seconds : 0),
    0,
  );
  const incompleteThisMonth = filteredAttendance.filter((row) => !row.check_in_at || !row.check_out_at).length;

  return (
    <DashboardLayout
      title={titles[section]}
      user={session.user}
      role="employee"
      section={section}
      onNavigate={setSection}
      onSignOut={onSignOut}
      badges={{
        leave: leaveRequests.filter((request) => request.request_type === "leave" && request.status === "pending").length,
        wfh: leaveRequests.filter((request) => request.request_type === "wfh" && request.status === "pending").length,
      }}
    >
      {error && <p className="error page-error" role="alert">{error}</p>}
      {notice && <div className="toast toast-success" role="status">{notice}<button className="icon-button" aria-label="Dismiss notification" onClick={() => setNotice("")}><Icon name="close" size={16} /></button></div>}
      {section === "overview" && (
        <EmployeeOverview
          user={session.user}
          attendance={attendance}
          todayRecord={todayRecord}
          monthSeconds={monthSeconds}
          monthRecords={filteredAttendance}
          loading={loading}
          onNavigate={setSection}
        />
      )}
      {section === "attendance" && (
        <>
          <div className="filter-bar">
            <MonthYearFilter month={timesheetMonth} year={timesheetYear} onMonth={setTimesheetMonth} onYear={setTimesheetYear} currentYear={currentYear} />
          </div>
          <AttendanceList rows={filteredAttendance} loading={loading} personal />
        </>
      )}
      {section === "mark" && (
        <>
          <div className="camera-intro"><div><p className="eyebrow">SECURE SELF-SERVICE</p><h3>Face-verified attendance</h3><p>Identify yourself with your enrolled face, then choose the action. Location is captured when attendance is submitted.</p></div><div className="camera-state"><span className="status-dot" /> Camera access is required</div></div>
          <RecognitionCamera token={session.token} selfService todayRecord={todayRecord} onRecorded={async (message) => { setNotice(message); await refresh(); }} />
        </>
      )}
      {section === "timesheet" && (
        <>
          <div className="timesheet-overview">
            <div className="timesheet-copy"><span className="file-mark"><Icon name="download" size={23} /></span><div><p className="eyebrow">PERSONAL REPORT</p><h3>Monthly timesheet</h3><p>Download your attendance summary as a formatted Excel workbook.</p></div></div>
            <div className="timesheet-summary">
              <div><span>Attendance days</span><strong>{filteredAttendance.length}</strong></div>
              <div><span>Working hours</span><strong>{formatDuration(monthSeconds)}</strong></div>
              <div><span>Incomplete</span><strong>{incompleteThisMonth}</strong></div>
            </div>
            <form className="timesheet-form" onSubmit={downloadTimesheet}>
              <MonthYearFilter month={timesheetMonth} year={timesheetYear} onMonth={setTimesheetMonth} onYear={setTimesheetYear} currentYear={currentYear} />
              <button className="button primary" disabled={timesheetBusy}><Icon name="download" size={16} />{timesheetBusy ? "Generating…" : "Generate & Download"}</button>
              {timesheetError && <p className="error timesheet-message" role="alert">{timesheetError}</p>}
              {timesheetSuccess && <p className="success timesheet-message" role="status">{timesheetSuccess}</p>}
            </form>
          </div>
          <PageHeading title="Selected month attendance" text="Review the records included in your report." />
          <AttendanceList rows={filteredAttendance} loading={loading} personal />
        </>
      )}
      {(section === "leave" || section === "wfh") && (
        <>
          <div className="request-layout">
            <div><PageHeading title={section === "leave" ? "Request time off" : "Request work from home"} text={section === "leave" ? "Submit leave dates for manager review." : "Request to work remotely for selected dates."} />
              <LeaveRequestForm token={session.token} initialType={section === "wfh" ? "wfh" : "leave"} onSubmitted={async (type) => { setNotice(`${type === "wfh" ? "WFH" : "Leave"} request submitted.`); await refresh(); }} />
            </div>
            <div><PageHeading title="Request history" text="Track your requests and manager decisions." /><LeaveHistory requests={leaveRequests.filter((request) => request.request_type === (section === "wfh" ? "wfh" : "leave"))} /></div>
          </div>
        </>
      )}
      {section === "profile" && (
        <>
          <PageHeading title="Personal information" text="Your account details and assigned schedule." />
          <div className="panel profile-card profile-card-modern">
            <span className="profile-avatar">{initials(session.user.full_name)}</span>
            <div className="profile-primary"><h3>{session.user.full_name}</h3><p>{session.user.department} · {session.user.employee_code}</p><StatusBadge status="active" /></div>
            <dl className="profile-details">
              <div><dt>Employee code</dt><dd>{session.user.employee_code}</dd></div>
              <div><dt>Department</dt><dd>{session.user.department}</dd></div>
              <div><dt>Work email</dt><dd>{session.user.email}</dd></div>
              <div><dt>Assigned shift</dt><dd>{assignedShift ? `${assignedShift.shift_name} · ${formatTimeOnly(assignedShift.start_time)} - ${formatTimeOnly(assignedShift.end_time)}` : "No shift assigned"}</dd></div>
            </dl>
          </div>
          <div className="profile-tools">
            <div><PageHeading title="Shift adjustment request" text="Request a date-specific schedule change." /><ShiftAdjustmentForm token={session.token} assignedShift={assignedShift} onSubmitted={async () => { const requests = await api("/api/my-shift-adjustments", { token: session.token }); if (!Array.isArray(requests)) throw new Error("Unexpected shift adjustment history response."); setAdjustments(requests); setNotice("Shift adjustment request submitted."); }} /></div>
            <div><PageHeading title="Adjustment history" text="View the status of your shift requests." /><AdjustmentHistory adjustments={adjustments} /></div>
          </div>
          <p className="help-text">Attendance grace period: {gracePeriod} minutes.</p>
        </>
      )}
    </DashboardLayout>
  );
}

function PageHeading({ title, text }) {
  return <div className="page-heading"><h2>{title}</h2><p>{text}</p></div>;
}

function MetricCard({ label, value, detail, icon, tone = "green", onClick }) {
  const Tag = onClick ? "button" : "div";
  return (
    <Tag className={`metric-card metric-${tone} ${onClick ? "metric-action" : ""}`} onClick={onClick}>
      <span className="metric-icon"><Icon name={icon} /></span>
      <span className="metric-label">{label}</span>
      <strong className="metric-value">{value}</strong>
      <span className="metric-detail">{detail}</span>
    </Tag>
  );
}

function ManagerOverview({ employees, attendance, todayRows, presentToday, lateToday, pendingTotal, pendingLeave, pendingAdjustments, loading, onNavigate }) {
  const completeToday = todayRows.filter((row) => row.check_in_at && row.check_out_at).length;
  const rate = todayRows.length ? Math.round((completeToday / todayRows.length) * 100) : 0;
  const recent = attendance.filter((row) => row.record_type === "attendance").slice(0, 6);
  const pendingItems = [
    ...pendingLeave.map((request) => ({ ...request, kind: request.request_type === "wfh" ? "WFH" : "Leave" })),
    ...pendingAdjustments.map((request) => ({ ...request, kind: "Shift change", start_date: request.attendance_date })),
  ].sort((a, b) => String(b.start_date).localeCompare(String(a.start_date))).slice(0, 5);
  return (
    <>
      <div className="welcome-strip">
        <div><p className="eyebrow">TEAM SNAPSHOT</p><h3>Your workforce, at a glance.</h3><p>Attendance and requests for {formatDate(todayInAttendanceTimezone())}.</p></div>
        <span className="welcome-date"><Icon name="attendance" /> {new Intl.DateTimeFormat(undefined, { weekday: "long", month: "long", day: "numeric" }).format(new Date())}</span>
      </div>
      <div className="metrics-grid">
        <MetricCard label="Total employees" value={loading ? "—" : employees.length} detail="Registered team members" icon="employees" onClick={() => onNavigate("employees")} />
        <MetricCard label="Present today" value={loading ? "—" : presentToday} detail={`${todayRows.length} attendance record${todayRows.length === 1 ? "" : "s"} today`} icon="attendance" tone="blue" onClick={() => onNavigate("attendance")} />
        <MetricCard label="Late arrivals" value={loading ? "—" : lateToday} detail="Based on shift schedule" icon="clock" tone="amber" onClick={() => onNavigate("attendance")} />
        <MetricCard label="Pending requests" value={loading ? "—" : pendingTotal} detail="Requests awaiting review" icon="bell" tone="violet" onClick={() => onNavigate("leave")} />
      </div>
      <div className="overview-grid">
        <section className="panel chart-panel">
          <div className="panel-heading"><div><h3>Attendance activity</h3><p>Daily check-in records · last 7 days</p></div><span className="chart-legend"><i /> Attendance</span></div>
          <TrendChart rows={attendance.filter((row) => row.record_type === "attendance")} />
        </section>
        <section className="panel stat-panel">
          <div className="panel-heading"><div><h3>Today’s attendance</h3><p>Team attendance snapshot</p></div><Icon name="attendance" /></div>
          <div className="attendance-rate"><strong>{rate}%</strong><span>completed check-in/out</span></div>
          <div className="progress-track"><span style={{ width: `${rate}%` }} /></div>
          <div className="stat-breakdown"><span>Completed records <strong>{completeToday}</strong></span><span>Incomplete records <strong>{todayRows.length - completeToday}</strong></span></div>
        </section>
        <section className="panel activity-panel">
          <div className="panel-heading"><div><h3>Recent attendance</h3><p>Latest team activity</p></div><button className="text-button" onClick={() => onNavigate("attendance")}>View all <Icon name="arrow" size={14} /></button></div>
          <ActivityList rows={recent} emptyText="Attendance activity will appear here." />
        </section>
        <section className="panel attention-panel">
          <div className="panel-heading"><div><h3>Needs your attention</h3><p>{pendingTotal} pending item{pendingTotal === 1 ? "" : "s"}</p></div><Icon name="bell" /></div>
          {pendingItems.length ? <div className="attention-list">{pendingItems.map((request) => (
            <button key={`${request.kind}-${request.id}`} className="attention-item" onClick={() => onNavigate(request.kind === "WFH" ? "wfh" : request.kind === "Shift change" ? "shifts" : "leave")}>
              <span className="attention-mark"><Icon name={request.kind === "WFH" ? "home" : request.kind === "Shift change" ? "shifts" : "leave"} size={16} /></span>
              <span><strong>{request.employee_name}</strong><small>{request.kind} · {formatDate(request.start_date)}</small></span><Icon name="chevron" size={16} />
            </button>
          ))}</div> : <div className="panel-empty-inline"><span className="empty-check">✓</span><strong>You’re all caught up</strong><p>No pending requests need your attention.</p></div>}
        </section>
      </div>
    </>
  );
}

function EmployeeOverview({ user, attendance, todayRecord, monthSeconds, monthRecords, loading, onNavigate }) {
  const [year, month] = todayInAttendanceTimezone().split("-").map(Number);
  const currentMonthRecords = attendance.filter((row) => {
    const [rowYear, rowMonth] = row.work_date.split("-").map(Number);
    return rowYear === year && rowMonth === month && row.record_type === "attendance";
  });
  const completedDays = currentMonthRecords.filter((row) => row.check_in_at && row.check_out_at).length;
  const recent = attendance.filter((row) => row.record_type === "attendance").slice(0, 5);
  const status = todayRecord?.attendance_status || "Not checked in";
  const todayTime = todayRecord?.check_in_at
    ? todayRecord.check_out_at
      ? `${formatTime(todayRecord.check_in_at)} – ${formatTime(todayRecord.check_out_at)}`
      : `Checked in at ${formatTime(todayRecord.check_in_at)}`
    : "No attendance recorded yet";
  return (
    <>
      <div className="employee-welcome">
        <div><p className="eyebrow">YOUR WORKSPACE</p><h3>Good day, {user.full_name.split(" ")[0]}.</h3><p>Here’s your attendance overview and recent activity.</p></div>
        <button className="button primary" onClick={() => onNavigate("mark")}><Icon name="camera" size={16} /> Mark attendance</button>
      </div>
      <div className="today-hero">
        <div className="today-hero-main"><span className="today-icon"><Icon name="clock" size={22} /></span><div><p className="eyebrow">TODAY · {new Intl.DateTimeFormat(undefined, { month: "short", day: "numeric" }).format(new Date())}</p><h3>{status}</h3><p>{todayTime}</p></div><StatusBadge status={todayRecord?.attendance_status || "pending"} /></div>
        <div className="today-hero-hours"><span>Working time</span><strong>{todayRecord?.working_seconds ? formatDuration(todayRecord.working_seconds) : "—"}</strong>{todayRecord?.approved_leave && <small>Approved leave</small>}{todayRecord?.approved_wfh && <small>Approved WFH</small>}</div>
      </div>
      <div className="metrics-grid employee-metrics">
        <MetricCard label="Days attended" value={loading ? "—" : completedDays} detail={new Intl.DateTimeFormat(undefined, { month: "long" }).format(new Date())} icon="attendance" />
        <MetricCard label="Working hours" value={loading ? "—" : formatDuration(currentMonthRecords.reduce((sum, row) => sum + (row.check_in_at && row.check_out_at ? row.working_seconds : 0), 0))} detail="Completed records this month" icon="clock" tone="blue" />
        <MetricCard label="Incomplete days" value={loading ? "—" : currentMonthRecords.filter((row) => !row.check_in_at || !row.check_out_at).length} detail="This month" icon="bell" tone="amber" />
      </div>
      <div className="overview-grid employee-overview-grid">
        <section className="panel chart-panel">
          <div className="panel-heading"><div><h3>My attendance trend</h3><p>Daily records · last 7 days</p></div><span className="chart-legend"><i /> Attendance</span></div>
          <TrendChart rows={attendance.filter((row) => row.record_type === "attendance")} />
        </section>
        <section className="panel activity-panel">
          <div className="panel-heading"><div><h3>Recent activity</h3><p>Your latest attendance records</p></div><button className="text-button" onClick={() => onNavigate("attendance")}>View history <Icon name="arrow" size={14} /></button></div>
          <ActivityList rows={recent} emptyText="Your recent attendance activity will appear here." />
        </section>
      </div>
      {monthRecords.length === 0 && <p className="sr-only">No attendance records for this month.</p>}
    </>
  );
}

function TrendChart({ rows }) {
  const days = Array.from({ length: 7 }, (_, index) => {
    const value = new Date();
    value.setDate(value.getDate() - (6 - index));
    const dateKey = new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Kolkata" }).format(value);
    return { dateKey, label: new Intl.DateTimeFormat(undefined, { timeZone: "Asia/Kolkata", weekday: "short" }).format(value), count: rows.filter((row) => row.work_date === dateKey).length };
  });
  const max = Math.max(1, ...days.map((day) => day.count));
  const points = days.map((day, index) => `${36 + index * 64},${118 - (day.count / max) * 82}`).join(" ");
  const area = `36,118 ${points} 420,118`;
  if (!rows.length) return <div className="chart-empty">Attendance records will appear here once they’re available.</div>;
  return (
    <div className="trend-chart">
      <svg viewBox="0 0 456 150" role="img" aria-label="Attendance activity trend for the last seven days" preserveAspectRatio="none">
        <line x1="30" y1="36" x2="430" y2="36" /><line x1="30" y1="76" x2="430" y2="76" /><line x1="30" y1="118" x2="430" y2="118" />
        <polygon points={area} className="chart-area" /><polyline points={points} className="chart-line" />
        {days.map((day, index) => <circle key={day.dateKey} cx={36 + index * 64} cy={118 - (day.count / max) * 82} r="3.5" className="chart-point"><title>{day.label}: {day.count} records</title></circle>)}
      </svg>
      <div className="chart-labels">{days.map((day) => <span key={day.dateKey}>{day.label}</span>)}</div>
    </div>
  );
}

function ActivityList({ rows, emptyText }) {
  if (!rows.length) return <div className="panel-empty-inline"><span className="empty-clock"><Icon name="clock" /></span><p>{emptyText}</p></div>;
  return (
    <div className="activity-list">{rows.map((row) => (
      <div className="activity-row" key={`${row.id}-${row.work_date}`}>
        <span className={`activity-dot ${row.check_out_at ? "complete" : "incomplete"}`} />
        <div className="activity-detail"><strong>{row.employee_name}</strong><small>{formatDate(row.work_date)} · {row.check_in_at ? formatTime(row.check_in_at) : "No check-in"}</small></div>
        <span className="activity-duration">{row.check_out_at ? formatDuration(row.working_seconds) : "In progress"}</span>
      </div>
    ))}</div>
  );
}

function MonthYearFilter({ month, year, onMonth, onYear, currentYear }) {
  return (
    <div className="month-year-filter">
      <label>Month<select value={month} onChange={(event) => onMonth(event.target.value)}>{Array.from({ length: 12 }, (_, index) => {
        const value = String(index + 1);
        return <option key={value} value={value}>{new Intl.DateTimeFormat("en-US", { month: "long" }).format(new Date(2000, index, 1))}</option>;
      })}</select></label>
      <label>Year<select value={year} onChange={(event) => onYear(event.target.value)}>{Array.from({ length: currentYear - 1899 }, (_, index) => currentYear - index).map((value) => <option key={value} value={value}>{value}</option>)}</select></label>
    </div>
  );
}

function AttendanceExplorer({ rows, loading, exportCsv = false }) {
  const [query, setQuery] = useState("");
  const [date, setDate] = useState("");
  const filtered = rows.filter((row) => {
    const text = `${row.employee_name} ${row.employee_code} ${row.department || ""}`.toLowerCase();
    return (!query || text.includes(query.toLowerCase())) && (!date || row.work_date === date);
  });
  function downloadCsv() {
    const headings = ["Employee", "Employee code", "Department", "Date", "Check-in", "Check-out", "Working hours", "Status", "Check-in latitude", "Check-in longitude", "Check-out latitude", "Check-out longitude"];
    const quote = (value) => `"${String(value ?? "").replace(/"/g, '""')}"`;
    const lines = [
      headings,
      ...filtered.map((row) => [
        row.employee_name, row.employee_code, row.department, row.work_date,
        row.check_in_at ? formatTime(row.check_in_at) : "",
        row.check_out_at ? formatTime(row.check_out_at) : "",
        row.check_in_at && row.check_out_at ? formatDuration(row.working_seconds) : "",
        row.attendance_status, row.check_in_latitude, row.check_in_longitude, row.check_out_latitude, row.check_out_longitude,
      ]),
    ].map((line) => line.map(quote).join(",")).join("\r\n");
    const url = URL.createObjectURL(new Blob([lines], { type: "text/csv;charset=utf-8" }));
    const link = document.createElement("a");
    link.href = url;
    link.download = `attendance-report-${todayInAttendanceTimezone()}.csv`;
    link.click();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
  return (
    <>
      <div className="filter-bar">
        <label className="search-field"><Icon name="search" size={17} /><input type="search" placeholder="Search employee or code" value={query} onChange={(event) => setQuery(event.target.value)} /></label>
        <label className="date-filter">Date<input type="date" value={date} onChange={(event) => setDate(event.target.value)} /></label>
        {exportCsv && <button className="button secondary" onClick={downloadCsv} disabled={!filtered.length}><Icon name="download" size={16} /> Export CSV</button>}
        {(query || date) && <button className="text-button" onClick={() => { setQuery(""); setDate(""); }}>Clear filters</button>}
      </div>
      <AttendanceList rows={filtered} loading={loading} />
    </>
  );
}

function StatusBadge({ status }) {
  const normalized = String(status || "pending").toLowerCase();
  const label = normalized.charAt(0).toUpperCase() + normalized.slice(1);
  const statusClass = normalized.replace(/[^a-z0-9-]/g, "-");
  return <span className={`status-badge status-${statusClass}`}>{label}</span>;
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
  const [query, setQuery] = useState("");
  const [department, setDepartment] = useState("");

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

  const departments = [...new Set(rows.map((employee) => employee.department).filter(Boolean))].sort();
  const filteredRows = rows.filter((employee) => {
    const text = `${employee.full_name} ${employee.employee_code} ${employee.department}`.toLowerCase();
    return (!query || text.includes(query.toLowerCase())) && (!department || employee.department === department);
  });
  if (loading) return <p className="panel empty">Loading employees…</p>;
  return (
    <>
      {error && <p className="error page-error" role="alert">{error}</p>}
      <div className="filter-bar">
        <label className="search-field"><Icon name="search" size={17} /><input type="search" placeholder="Search name, code, or department" value={query} onChange={(event) => setQuery(event.target.value)} /></label>
        <label className="department-filter">Department<select value={department} onChange={(event) => setDepartment(event.target.value)}><option value="">All departments</option>{departments.map((item) => <option key={item} value={item}>{item}</option>)}</select></label>
      </div>
      <div className="panel table-wrap">
        <table>
          <thead><tr><th>Employee</th><th>Employee code</th><th>Department</th><th>Account</th><th>Action</th></tr></thead>
          <tbody>
            {filteredRows.map((employee) => (
              <tr key={employee.id}>
                <td><div className="employee-cell"><EmployeePhoto employee={employee} token={token} /><span><strong>{employee.full_name}</strong><small>{employee.shift_name || "No assigned shift"}</small></span></div></td>
                <td><span className="code-label">{employee.employee_code}</span></td>
                <td>{employee.department}</td>
                <td><StatusBadge status="active" /></td>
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
        {!filteredRows.length && <div className="empty-table">No employees match your search.</div>}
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

function LeaveRequestForm({ token, onSubmitted, initialType }) {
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
    let requestType = initialType || "leave";
    setError("");
    setSuccess("");
    setBusy(true);
    try {
      const form = new FormData(formElement);
      requestType = initialType || form.get("request_type");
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
      {initialType ? <input type="hidden" name="request_type" value={initialType} /> : <label>Request type<select name="request_type" required defaultValue="leave"><option value="leave">Leave</option><option value="wfh">Work From Home (WFH)</option></select></label>}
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

function LeaveManager({ token, requests, requestType, onChanged }) {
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
      await onChanged(`${request.employee_name}'s ${request.request_type === "wfh" ? "WFH" : "leave"} request was ${action === "approve" ? "approved" : "rejected"}.`);
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setBusyId(null);
    }
  }

  const filteredRequests = requests.filter((request) => !requestType || request.request_type === requestType);
  const pendingCount = filteredRequests.filter((request) => request.status === "pending").length;
  if (!filteredRequests.length) return <div className="panel empty-state"><span className="empty-clock"><Icon name={requestType === "wfh" ? "home" : "leave"} /></span><strong>No {requestType === "wfh" ? "WFH" : "leave"} requests yet</strong><p>New requests will appear here for review.</p></div>;
  return (
    <>
      {error && <p className="error page-error" role="alert">{error}</p>}
      <div className="panel table-wrap">
        <table>
          <thead><tr><th>Employee</th><th>Code</th><th>Type</th><th>Dates</th><th>Reason</th><th>Status</th><th>Manager comment</th><th>Action</th></tr></thead>
          <tbody>
            {filteredRequests.map((request) => (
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
      <div className="request-count">{pendingCount} pending request{pendingCount === 1 ? "" : "s"} · {filteredRequests.length} total</div>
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

function AttendanceList({ rows, loading, personal = false }) {
  if (loading) return <p className="panel empty">Loading attendance…</p>;
  if (!rows.length) return <p className="panel empty">No attendance records yet.</p>;
  return (
    <div className="panel table-wrap">
      <table>
        <thead>
          <tr>
            {!personal && <><th>Employee</th><th>Code</th></>}
            <th>Date</th><th>Check in</th>{!personal && <th>Check-in location</th>}
            <th>Check out</th>{!personal && <th>Check-out location</th>}
            {!personal && <><th>Scheduled start</th><th>Scheduled end</th></>}
            <th>Status</th><th>Working time</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={`${row.record_type}-${row.id}-${row.work_date}`}>
              {!personal && <><td><div className="table-person"><span className="avatar avatar-tiny">{initials(row.employee_name)}</span>{row.employee_name}</div></td><td><span className="code-label">{row.employee_code}</span></td></>}
              <td>{formatDate(row.work_date)}</td>
              <td>{formatTime(row.check_in_at)}</td>
              {!personal && <td><LocationLink latitude={row.check_in_latitude} longitude={row.check_in_longitude} /></td>}
              <td>{formatTime(row.check_out_at)}</td>
              {!personal && <td><LocationLink latitude={row.check_out_latitude} longitude={row.check_out_longitude} /></td>}
              {!personal && <><td>{formatTimeOnly(row.scheduled_start_time)}</td><td>{formatTimeOnly(row.scheduled_end_time)}</td></>}
              <td>
                <StatusBadge status={row.attendance_status || "Incomplete"} />
                {row.approved_leave && row.record_type === "attendance" ? <small className="table-note">Approved leave</small> : ""}
                {row.approved_wfh && row.record_type === "attendance" ? <small className="table-note">Approved WFH</small> : ""}
              </td>
              <td>{row.check_in_at && row.check_out_at ? formatDuration(row.working_seconds) : row.check_in_at ? "In progress" : "—"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
