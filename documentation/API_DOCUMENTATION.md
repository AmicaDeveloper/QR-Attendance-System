# Kampala University QR Attendance Management System
## REST API Specification & Architecture Guide

> **Institutional Notice:** This is a proposed attendance management architecture and application for Kampala University (Uganda). All institutional workflows, schemas, and configurations require validation by relevant university authorities prior to deployment.

---

### 1. Architectural Overview & Protocols

The backend is built with **Django 5** and **Django REST Framework (DRF)**. All API endpoints communicate over HTTPS using standard JSON payloads, adhering to RESTful conventions.

- **Base URL:** `/api/v1/`
- **Interactive Documentation:** `/api/docs/` (Swagger UI via `drf-spectacular`)
- **OpenAPI Schema (JSON):** `/api/schema/`
- **Health Check:** `/api/v1/health/`

#### Standard Response Envelopes

Every successful JSON response is wrapped in a consistent envelope:

```json
{
  "success": true,
  "data": { ... },
  "pagination": {
    "count": 120,
    "page": 1,
    "page_size": 25,
    "next": "/api/v1/courses/?page=2",
    "previous": null
  }
}
```

#### Error Envelope Format

Standardized error payloads are returned for client and server errors:

```json
{
  "success": false,
  "error": {
    "code": "permission_denied",
    "message": "This department is outside your authorised scope.",
    "details": null
  }
}
```

Field validation errors include field-specific breakdown:

```json
{
  "success": false,
  "error": {
    "code": "validation_error",
    "message": "Invalid input.",
    "details": {
      "email": ["Enter a valid email address."],
      "password": ["This password is too common."]
    }
  }
}
```

---

### 2. Authentication & Session Management

Authentication uses **Django Simple JWT** with short-lived access tokens and secure HttpOnly refresh cookies.

- **Access Token:** Stored in browser memory only; included in request headers: `Authorization: Bearer <token>`. Lifetime: 15 minutes.
- **Refresh Token:** Stored in an `HttpOnly`, `SameSite=Strict`, `Secure` cookie named `kuqr_refresh`. Scoped strictly to `/api/v1/auth/`. Lifetime: 7 days.
- **Brute Force Protection:** Automatic IP throttling and account lockout after 5 consecutive failed attempts (locked for 30 minutes or until administrative unlock).

#### Auth Endpoints

| Method | Endpoint | Description | Auth Required |
|---|---|---|---|
| `POST` | `/api/v1/auth/login/` | Authenticate with email and password | No |
| `POST` | `/api/v1/auth/refresh/` | Issue new access token using refresh cookie | Cookie |
| `POST` | `/api/v1/auth/logout/` | Blacklist refresh token and clear cookie | Yes |
| `GET` | `/api/v1/auth/profile/` | Fetch authenticated user details and roles | Yes |
| `POST` | `/api/v1/auth/password-reset/` | Request password reset link via email | No |
| `POST` | `/api/v1/auth/password-reset/confirm/` | Reset password using emailed token | No |
| `POST` | `/api/v1/auth/change-password/` | Change password for current account | Yes |

---

### 3. Role-Based Access Control (RBAC)

The system implements 5 distinct roles:

1. `SUPER_ADMIN`: System-wide administration, academic calendar, user accounts, system configuration, audit logs.
2. `ACADEMIC_ADMIN`: Departmental administration, courses, student/lecturer assignments, departmental attendance.
3. `LECTURER`: Assigned courses, session scheduling, dynamic QR code generation, live monitoring, manual entries, corrections review.
4. `STUDENT`: Dashboard, course overview, mobile QR check-in, attendance statistics, correction requests.
5. `AUDIT_REVIEWER`: Read-only access to system audit logs, attendance revision history, and privacy workflows.

---

### 4. Core Module Endpoints

#### Academic Management

- `GET|POST /api/v1/departments/` - List/create departments
- `GET|PATCH /api/v1/departments/{id}/` - Department details and updates
- `GET|POST /api/v1/programmes/` - Degree and diploma programmes
- `GET|POST /api/v1/academic-years/` - Academic calendar years
- `POST /api/v1/academic-years/{id}/activate/` - Set current academic year
- `GET|POST /api/v1/semesters/` - Academic semesters
- `POST /api/v1/semesters/{id}/activate/` - Set current semester
- `GET|POST /api/v1/courses/` - Course catalog
- `GET|POST /api/v1/students/` - Student accounts and profiles
- `POST /api/v1/students/import-csv/` - Bulk student import via CSV
- `GET|POST /api/v1/lecturers/` - Lecturer profiles and staff accounts
- `POST /api/v1/lecturers/import-csv/` - Bulk lecturer import via CSV
- `GET|POST /api/v1/enrolments/` - Course enrolments
- `POST /api/v1/enrolments/bulk/` - Bulk enrolment by list or whole cohort
- `POST /api/v1/enrolments/{id}/drop/` - Drop student from course (keeps past records)

#### Dynamic QR Attendance Module

- `GET|POST /api/v1/attendance/sessions/` - Timetabled class sessions
- `POST /api/v1/attendance/sessions/{id}/open/` - Open attendance session and start QR rotation
- `POST /api/v1/attendance/sessions/{id}/close/` - Close session, mark unrecorded as ABSENT
- `POST /api/v1/attendance/sessions/{id}/cancel/` - Cancel scheduled session
- `POST /api/v1/attendance/sessions/{id}/qr/` - Fetch currently active rotating QR token & image
- `GET /api/v1/attendance/sessions/{id}/live/` - Live attendance stream (polling endpoint)
- `POST /api/v1/attendance/check-in/` - Student QR submission (validates token, expiry, enrolment)
- `POST /api/v1/attendance/records/manual/` - Lecturer manual check-in fallback

#### Attendance & Corrections

- `GET /api/v1/attendance/records/` - Attendance records with filtering
- `GET /api/v1/attendance/records/{id}/` - Attendance record with revision history
- `POST /api/v1/attendance/records/{id}/correct/` - Staff attendance correction with required reason
- `GET|POST /api/v1/attendance/corrections/` - Student correction requests
- `POST /api/v1/attendance/corrections/{id}/review/` - Lecturer/Admin decision (APPROVE/REJECT)
- `GET|POST|PATCH|DELETE /api/v1/attendance/rules/` - Attendance policies & rotation thresholds
- `GET /api/v1/attendance/revisions/` - Immutable audit revision history of status changes

#### Analytics & Dashboards

- `GET /api/v1/analytics/admin/` - Institutional attendance and usage analytics
- `GET /api/v1/analytics/academic/` - Departmental attendance, courses, and at-risk students
- `GET /api/v1/analytics/lecturer/` - Instructor courses, sessions, and student follow-up
- `GET /api/v1/analytics/student/` - Student personal attendance rate and course statistics
- `GET /api/v1/analytics/audit/` - Privacy reviewer security telemetry and trend stats

#### Reports & Notifications

- `GET /api/v1/reports/` - Available report types by role
- `POST /api/v1/reports/preview/` - In-browser report preview
- `POST /api/v1/reports/export/` - Background PDF / Excel export generation
- `GET /api/v1/reports/downloads/{id}/` - Download generated report file
- `GET /api/v1/notifications/` - User notifications inbox
- `GET /api/v1/notifications/unread-count/` - Unread badge count
- `POST /api/v1/notifications/{id}/read/` - Mark single notification as read
- `POST /api/v1/notifications/read-all/` - Mark all notifications as read
- `GET|POST /api/v1/announcements/` - Publish and review announcements

#### Audit Logs

- `GET /api/v1/audit-logs/` - Append-only system audit events
- `GET /api/v1/audit-logs/actions/` - Distinct action counts for filtering
