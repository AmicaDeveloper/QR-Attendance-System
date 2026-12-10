# Database Schema Documentation
## Proposed QR-Code University Attendance Management System — Kampala University (Uganda)

> [!IMPORTANT]
> **Institutional Notice:** This database schema is designed specifically for the proposed Kampala University Attendance Management System. Institutional workflows, course structures, and data retention configurations must be validated and authorized by university academic and ICT committees prior to production rollout.

---

## 1. Architectural Overview & Design Philosophy

The database architecture is engineered for a multi-campus, high-concurrency university environment running on **PostgreSQL 16+** (with full backward compatibility for SQLite in local test environments).

### Core Architectural Tenets
1. **Cryptographic & Nonce-driven Primary Keys:** All transactional and domain entities utilize universally unique identifiers (UUIDv4) generated server-side. This eliminates sequential enumeration attacks (IDOR) and permits distributed ingestion.
2. **Strict Foreign Key Referential Integrity:** Critical academic records (departments, programmes, courses, student profiles, attendance sessions) employ `ON DELETE RESTRICT` / `PROTECT` semantics, preventing accidental cascade destruction of historical student data.
3. **Database-Level Immutability (Append-Only Triggers):** Forensic tables (`audit_logs_auditevent` and `attendance_attendancerecordrevision`) are guarded at the database engine level via custom PL/pgSQL triggers that disallow `UPDATE` and `DELETE` operations, even if invoked by superusers or flawed application logic.
4. **Race-Condition & Idempotency Safeguards:** Attendance submissions leverage unique compound constraints (`session_id, student_id`) and client/server idempotency keys within atomic database transactions, preventing double-scanning and concurrent replay attacks.
5. **Configurable Rule Hierarchies:** Institutional attendance rules cascade from global defaults down to departmental and course-specific overrides (token TTL, grace windows, lateness thresholds, and low-attendance alerts).

---

## 2. Entity-Relationship Diagram (ERD)

```mermaid
erDiagram
    accounts_user ||--o{ accounts_userrole : has
    accounts_user ||--o| students_studentprofile : identifies
    accounts_user ||--o| lecturers_lecturerprofile : identifies
    accounts_user ||--o{ audit_logs_auditevent : acts_in
    departments_department ||--o{ programmes_programme : offers
    departments_department ||--o{ courses_course : owns
    departments_department ||--o{ accounts_userrole : scopes
    academics_academicyear ||--o{ academics_semester : contains
    programmes_programme ||--o{ courses_course : includes
    programmes_programme ||--o{ students_studentprofile : enrols
    courses_course ||--o{ courses_courseassignment : assigned_to
    lecturers_lecturerprofile ||--o{ courses_courseassignment : teaches
    courses_course ||--o{ enrolments_courseenrolment : enrols
    students_studentprofile ||--o{ enrolments_courseenrolment : takes
    courses_course ||--o{ qr_sessions_attendancesession : hosts
    lecturers_lecturerprofile ||--o{ qr_sessions_attendancesession : conducts
    qr_sessions_attendancesession ||--o{ qr_sessions_qrtoken : generates
    qr_sessions_attendancesession ||--o{ attendance_attendancerecord : captures
    students_studentprofile ||--o{ attendance_attendancerecord : attends
    attendance_attendancerecord ||--o{ attendance_attendancerecordrevision : tracks_history
    attendance_attendancerecord ||--o| attendance_attendancecorrectionrequest : disputes
    accounts_user ||--o{ notifications_notification : receives
    accounts_user ||--o{ notifications_announcement : broadcasts
    accounts_user ||--o{ reports_reportexport : downloads
```

---

## 3. Detailed Table Specifications

### 3.1 Authentication & Role-Based Access Control (RBAC)

#### Table: `accounts_user`
Stores institutional credentials, profile identities, and account lockout security states.

| Column | Type | Nullable | Default | Description |
|---|---|---|---|---|
| `id` | UUID | No | `gen_random_uuid()` | Primary Key |
| `email` | VARCHAR(255) | No | — | Unique institutional email address (case-insensitive login) |
| `password` | VARCHAR(128) | No | — | Argon2id / PBKDF2 SHA-256 hashed password string |
| `full_name` | VARCHAR(255) | No | — | Official student or staff legal name |
| `phone` | VARCHAR(32) | Yes | `""` | Contact phone number (+256 format for Uganda) |
| `is_active` | BOOLEAN | No | `TRUE` | Whether the account is active or deactivated |
| `is_staff` | BOOLEAN | No | `FALSE` | Administrative portal access flag |
| `is_superuser` | BOOLEAN | No | `FALSE` | Super administrator privilege override |
| `must_change_password`| BOOLEAN | No | `FALSE` | Requires password reset upon next login |
| `failed_login_count` | SMALLINT | No | `0` | Brute-force failure counter (threshold: 5 attempts) |
| `locked_until` | TIMESTAMPTZ | Yes | `NULL` | Lockout expiration timestamp for rate-throttling |
| `last_login` | TIMESTAMPTZ | Yes | `NULL` | Timestamp of most recent authenticated session |
| `created_at` | TIMESTAMPTZ | No | `CURRENT_TIMESTAMP` | Account provisioning timestamp |
| `updated_at` | TIMESTAMPTZ | No | `CURRENT_TIMESTAMP` | Last profile update timestamp |

#### Table: `accounts_role`
Enumerates standardized institutional roles.

| Column | Type | Nullable | Default | Description |
|---|---|---|---|---|
| `id` | BIGSERIAL | No | — | Auto-incrementing identifier |
| `code` | VARCHAR(32) | No | — | Role key: `SUPER_ADMIN`, `ACADEMIC_ADMIN`, `LECTURER`, `STUDENT`, `AUDIT_REVIEWER` |
| `description` | VARCHAR(255) | No | — | Formal responsibility description |

#### Table: `accounts_userrole`
Maps users to institutional roles with optional departmental scoping.

| Column | Type | Nullable | Constraints |
|---|---|---|---|
| `id` | UUID | No | Primary Key |
| `user_id` | UUID | No | FK -> `accounts_user.id` (`ON DELETE CASCADE`) |
| `role_id` | BIGINT | No | FK -> `accounts_role.id` (`ON DELETE RESTRICT`) |
| `department_id` | UUID | Yes | FK -> `departments_department.id` (`ON DELETE RESTRICT`) |
| `assigned_by_id` | UUID | Yes | FK -> `accounts_user.id` (`ON DELETE SET NULL`) |
| `created_at` | TIMESTAMPTZ | No | Timestamp |

**Constraints:**
- `uq_userrole_scoped`: Unique on `(user_id, role_id, department_id)` when `department_id IS NOT NULL`.
- `uq_userrole_unscoped`: Unique on `(user_id, role_id)` when `department_id IS NULL`.

---

### 3.2 Academic Hierarchy & Programme Registry

#### Table: `departments_department`
Academic units (e.g., Computer Science, Business Administration, Education).

| Column | Type | Nullable | Description |
|---|---|---|---|
| `id` | UUID | No | Primary Key |
| `name` | VARCHAR(128) | No | Department title (e.g. "Department of Computer Science") |
| `code` | VARCHAR(16) | No | Unique department code (e.g. "DCS", "CIT") |
| `description` | TEXT | Yes | Mission and curricular description |
| `admin_id` | UUID | Yes | FK -> `accounts_user.id` (Designated Academic Dean/Head) |
| `is_active` | BOOLEAN | No | Operational status (`TRUE`/`FALSE`) |

#### Table: `academics_academicyear`
Institutional academic calendars.

| Column | Type | Nullable | Description |
|---|---|---|---|
| `id` | UUID | No | Primary Key |
| `label` | VARCHAR(32) | No | Unique year label (e.g. "2026/2027") |
| `start_date` | DATE | No | Academic session commencement |
| `end_date` | DATE | No | Academic session conclusion |
| `is_active` | BOOLEAN | No | University active academic year indicator |

**Constraints:**
- `ck_year_dates`: `CHECK (start_date < end_date)`.
- `uq_one_active_year`: Partial unique index enforcing at most one active academic year.

#### Table: `academics_semester`
Operational teaching semesters within an academic year.

| Column | Type | Nullable | Description |
|---|---|---|---|
| `id` | UUID | No | Primary Key |
| `academic_year_id` | UUID | No | FK -> `academics_academicyear.id` (`ON DELETE CASCADE`) |
| `number` | SMALLINT | No | Semester index (typically 1 or 2; recess 3) |
| `start_date` | DATE | No | Semester teaching start date |
| `end_date` | DATE | No | Semester examination conclusion date |
| `registration_start`| DATE | No | Course enrolment open date |
| `registration_end` | DATE | No | Course enrolment deadline |
| `is_active` | BOOLEAN | No | Currently active semester flag |

**Constraints:**
- `uq_semester_year_number`: Unique on `(academic_year_id, number)`.
- `ck_semester_dates`: `CHECK (start_date < end_date AND registration_start <= registration_end)`.
- `uq_one_active_semester`: Partial unique index enforcing at most one active semester.

#### Table: `programmes_programme`
Degree and diploma programmes.

| Column | Type | Nullable | Description |
|---|---|---|---|
| `id` | UUID | No | Primary Key |
| `name` | VARCHAR(128) | No | Programme name (e.g. "BSc. Information Technology") |
| `code` | VARCHAR(16) | No | Unique curriculum code (e.g. "BIT", "BCS") |
| `department_id` | UUID | No | FK -> `departments_department.id` (`ON DELETE RESTRICT`) |
| `duration_years` | SMALLINT | No | Curriculum length (1 to 5 years) |
| `qualification_level`| VARCHAR(32) | No | Degree tier: `CERTIFICATE`, `DIPLOMA`, `BACHELORS`, `MASTERS`, `PHD` |
| `is_active` | BOOLEAN | No | Enrolment availability flag |

**Constraints:**
- `ck_programme_duration`: `CHECK (duration_years BETWEEN 1 AND 7)`.

#### Table: `courses_course`
Unit courses taught within programmes and semesters.

| Column | Type | Nullable | Description |
|---|---|---|---|
| `id` | UUID | No | Primary Key |
| `code` | VARCHAR(16) | No | Course code (e.g. "BIT1101", "CSC2104") |
| `title` | VARCHAR(128) | No | Course syllabus name |
| `description` | TEXT | Yes | Course objectives and outline |
| `credit_units` | SMALLINT | No | Credit weight (e.g. 3, 4 CU) |
| `department_id` | UUID | No | FK -> `departments_department.id` (`ON DELETE RESTRICT`) |
| `programme_id` | UUID | No | FK -> `programmes_programme.id` (`ON DELETE RESTRICT`) |
| `year_of_study` | SMALLINT | No | Cohort year (1, 2, 3, etc.) |
| `semester_id` | UUID | No | FK -> `academics_semester.id` (`ON DELETE RESTRICT`) |
| `is_active` | BOOLEAN | No | Course delivery status |

**Constraints:**
- `uq_course_code_semester`: Unique on `(code, semester_id)`.

#### Table: `courses_courseassignment`
Staff teaching allocations.

| Column | Type | Nullable | Description |
|---|---|---|---|
| `id` | UUID | No | Primary Key |
| `course_id` | UUID | No | FK -> `courses_course.id` (`ON DELETE CASCADE`) |
| `lecturer_id` | UUID | No | FK -> `lecturers_lecturerprofile.id` (`ON DELETE RESTRICT`) |
| `is_primary` | BOOLEAN | No | Lead course instructor flag |
| `ended_at` | TIMESTAMPTZ | Yes | De-allocation timestamp (if reassigned) |

**Constraints:**
- `uq_active_course_lecturer`: Partial unique constraint on `(course_id, lecturer_id)` where `ended_at IS NULL`.

---

### 3.3 Profiles & Course Enrolments

#### Table: `students_studentprofile`
Student academic dossier linked one-to-one with login identity and locked hardware device.

| Column | Type | Nullable | Description |
|---|---|---|---|
| `id` | UUID | No | Primary Key |
| `user_id` | UUID | No | FK -> `accounts_user.id` (`UNIQUE`, `ON DELETE RESTRICT`) |
| `registration_number`| VARCHAR(32)| No | Official university reg number (e.g. "KU0049922023", at least 12 chars, case-insensitive login identifier) |
| `student_no` | VARCHAR(60) | Yes | Secondary student number (e.g. "BCSIT/04/028D/AUG/2026", min 22 characters, unique) |
| `programme_id` | UUID | No | FK -> `programmes_programme.id` (`ON DELETE RESTRICT`) |
| `department_id` | UUID | No | FK -> `departments_department.id` (`ON DELETE RESTRICT`) |
| `year_of_study` | SMALLINT | No | Academic progress year (1 to 6) |
| `intake_year_id` | UUID | No | FK -> `academics_academicyear.id` (`ON DELETE RESTRICT`) |
| `device_id` | VARCHAR(128) | Yes | Unique persistent client device identifier locked on first successful QR scan |
| `device_info` | VARCHAR(255) | Yes | Browser and hardware platform metadata (e.g. "Samsung Galaxy A54 / Chrome Mobile") |
| `device_registered_at`| TIMESTAMPTZ | Yes | Exact server timestamp when the physical device was locked to this student account |

#### Table: `lecturers_lecturerprofile`
Faculty academic dossier linked one-to-one with login identity.

| Column | Type | Nullable | Description |
|---|---|---|---|
| `id` | UUID | No | Primary Key |
| `user_id` | UUID | No | FK -> `accounts_user.id` (`UNIQUE`, `ON DELETE RESTRICT`) |
| `staff_id` | VARCHAR(32) | No | Official university employee ID |
| `department_id` | UUID | No | FK -> `departments_department.id` (`ON DELETE RESTRICT`) |

#### Table: `enrolments_courseenrolment`
Course registration roster validating student scan eligibility.

| Column | Type | Nullable | Description |
|---|---|---|---|
| `id` | UUID | No | Primary Key |
| `student_id` | UUID | No | FK -> `students_studentprofile.id` (`ON DELETE RESTRICT`) |
| `course_id` | UUID | No | FK -> `courses_course.id` (`ON DELETE RESTRICT`) |
| `status` | VARCHAR(16) | No | Enrolment state: `ACTIVE`, `DROPPED`, `AUDIT` |

**Constraints:**
- `uq_enrolment_student_course`: Unique on `(student_id, course_id)`.

---

### 3.4 Dynamic QR Attendance Engine

#### Table: `qr_sessions_attendancerule`
Cascading policy governance for attendance parameters.

| Column | Type | Nullable | Description |
|---|---|---|---|
| `id` | UUID | No | Primary Key |
| `department_id` | UUID | Yes | FK -> `departments_department.id` (Department override) |
| `course_id` | UUID | Yes | FK -> `courses_course.id` (Course override) |
| `late_after_minutes`| SMALLINT | No | Minutes after session start after which scans are `LATE` (Default: 15) |
| `token_ttl_seconds` | SMALLINT | No | QR code cryptotoken lifespan in seconds (Default: 30) |
| `token_grace_seconds`| SMALLINT | No | Clock skew & network transmission grace window (Default: 5) |
| `refresh_interval_seconds`| SMALLINT| No | UI auto-rotation period on lecturer display (Default: 25) |
| `low_attendance_threshold`| SMALLINT| No | At-risk percentage threshold triggering alerts (Default: 75) |
| `correction_window_days`| SMALLINT| No | Post-session duration allowing corrections (Default: 14) |

**Constraints:**
- `ck_rule_single_scope`: `CHECK (NOT (department_id IS NOT NULL AND course_id IS NOT NULL))`.
- `ck_rule_refresh_le_ttl`: `CHECK (refresh_interval_seconds <= token_ttl_seconds)`.

#### Table: `qr_sessions_attendancesession`
Scheduled or impromptu classroom lectures.

| Column | Type | Nullable | Description |
|---|---|---|---|
| `id` | UUID | No | Primary Key |
| `course_id` | UUID | No | FK -> `courses_course.id` (`ON DELETE RESTRICT`) |
| `lecturer_id` | UUID | No | FK -> `lecturers_lecturerprofile.id` (`ON DELETE RESTRICT`) |
| `title` | VARCHAR(128) | No | Lecture topic (e.g. "Lecture 4: Database Normalisation") |
| `scheduled_start` | TIMESTAMPTZ | No | Planned lecture start |
| `scheduled_end` | TIMESTAMPTZ | No | Planned lecture conclusion |
| `status` | VARCHAR(16) | No | Lifecycle state: `SCHEDULED`, `OPEN`, `CLOSED`, `CANCELLED` |
| `opened_at` | TIMESTAMPTZ | Yes | Timestamp lecturer clicked "Open Attendance" |
| `closed_at` | TIMESTAMPTZ | Yes | Timestamp attendance was sealed |
| `late_after_minutes`| SMALLINT | Yes | Resolved snapshot of the lateness threshold |
| `created_by_id` | UUID | No | FK -> `accounts_user.id` |

**Constraints:**
- `ck_session_times`: `CHECK (scheduled_start < scheduled_end)`.
- `uq_one_open_session_per_course`: Partial unique constraint ensuring only one `OPEN` session per course at any given instant.

#### Table: `qr_sessions_qrtoken`
Short-lived HMAC/SHA-256 tokens backing dynamic QR projections.

| Column | Type | Nullable | Description |
|---|---|---|---|
| `id` | UUID | No | Primary Key |
| `session_id` | UUID | No | FK -> `qr_sessions_attendancesession.id` (`ON DELETE CASCADE`) |
| `token_hash` | VARCHAR(64) | No | SHA-256 digest of secret random nonce |
| `expires_at` | TIMESTAMPTZ | No | Expiration boundary (issued_at + TTL) |
| `revoked_at` | TIMESTAMPTZ | Yes | Immediate invalidation timestamp upon manual session termination |

#### Table: `qr_sessions_checkinattempt`
Telemetry log recording all check-in attempts (successful, rejected, device mismatches, and proxy fraud prevention).

| Column | Type | Nullable | Description |
|---|---|---|---|
| `id` | UUID | No | Primary Key |
| `session_id` | UUID | No | FK -> `qr_sessions_attendancesession.id` (`ON DELETE CASCADE`) |
| `student_id` | UUID | Yes | FK -> `students_studentprofile.id` (`ON DELETE SET NULL`) |
| `outcome` | VARCHAR(20) | No | Outcome code: `ACCEPTED`, `EXPIRED`, `INVALID`, `DUPLICATE`, `NOT_ENROLLED`, `CLOSED`, `DEVICE_MISMATCH`, `DEVICE_IN_USE` |
| `metadata` | JSONB | No | Request context (IP address, User-Agent, device_id, device_info, latency) |

---

### 3.5 Attendance Records, Forensic Revisions & Corrections

#### Table: `attendance_attendancerecord`
Primary attendance ledger documenting each student's attendance outcome per session.

| Column | Type | Nullable | Description |
|---|---|---|---|
| `id` | UUID | No | Primary Key |
| `session_id` | UUID | No | FK -> `qr_sessions_attendancesession.id` (`ON DELETE RESTRICT`) |
| `student_id` | UUID | No | FK -> `students_studentprofile.id` (`ON DELETE RESTRICT`) |
| `course_id` | UUID | No | FK -> `courses_course.id` (`ON DELETE RESTRICT`) |
| `status` | VARCHAR(16) | No | State: `PRESENT`, `LATE`, `ABSENT`, `EXCUSED`, `PENDING_REVIEW`, `MANUAL_ENTRY` |
| `method` | VARCHAR(16) | No | Origin: `QR`, `MANUAL`, `SYSTEM` (auto-absent on session close) |
| `validation_outcome`| VARCHAR(16)| No | Security outcome: `VALID`, `MANUAL`, `SYSTEM` |
| `recorded_at` | TIMESTAMPTZ | No | Exact server timestamp of registration |
| `operator_id` | UUID | Yes | FK -> `accounts_user.id` (Lecturer/Admin if manual entry) |
| `reason` | VARCHAR(255) | Yes | Justification if manual entry or administrative modification |
| `idempotency_key` | VARCHAR(64) | Yes | Unique submission token preventing double-posting |

**Constraints:**
- `uq_record_session_student`: Unique on `(session_id, student_id)`. Guarantees exactly one record per student per session.
- `uq_record_idempotency`: Unique on `(idempotency_key)` where `idempotency_key IS NOT NULL`.
- `ck_manual_has_operator_reason`: `CHECK (method != 'MANUAL' OR (operator_id IS NOT NULL AND reason != ''))`.

#### Table: `attendance_attendancerecordrevision` (APPEND-ONLY)
Complete immutable change trail documenting every modification to an attendance record.

| Column | Type | Nullable | Description |
|---|---|---|---|
| `id` | UUID | No | Primary Key |
| `record_id` | UUID | No | FK -> `attendance_attendancerecord.id` (`ON DELETE RESTRICT`) |
| `previous_status` | VARCHAR(16) | No | Attendance status before change |
| `new_status` | VARCHAR(16) | No | Attendance status after change |
| `actor_id` | UUID | No | FK -> `accounts_user.id` (User who performed correction) |
| `reason` | VARCHAR(255) | No | Mandatory justification for change |
| `correction_request_id`| UUID | Yes | FK -> `attendance_attendancecorrectionrequest.id` |
| `created_at` | TIMESTAMPTZ | No | Immutable timestamp of modification |

> **Trigger Protection:** Protected by PostgreSQL trigger `attendance_attendancerecordrevision_append_only`. Any `UPDATE` or `DELETE` statement triggers a database exception.

#### Table: `attendance_attendancecorrectionrequest`
Student-initiated disputes regarding attendance status.

| Column | Type | Nullable | Description |
|---|---|---|---|
| `id` | UUID | No | Primary Key |
| `record_id` | UUID | No | FK -> `attendance_attendancerecord.id` (`ON DELETE CASCADE`) |
| `requested_by_id` | UUID | No | FK -> `accounts_user.id` (Student initiating request) |
| `requested_status`| VARCHAR(16) | No | Target status: `PRESENT`, `EXCUSED`, `LATE` |
| `reason` | TEXT | No | Detailed explanation / medical note reference |
| `status` | VARCHAR(16) | No | Review status: `PENDING`, `APPROVED`, `REJECTED` |
| `reviewed_by_id` | UUID | Yes | FK -> `accounts_user.id` (Lecturer or Academic Admin) |
| `review_note` | VARCHAR(255) | Yes | Feedback or explanation from reviewer |
| `reviewed_at` | TIMESTAMPTZ | Yes | Decision timestamp |

**Constraints:**
- `uq_one_pending_correction`: Partial unique constraint ensuring only one `PENDING` request exists per record at any time.

---

### 3.6 Forensic Audit Logs

#### Table: `audit_logs_auditevent` (APPEND-ONLY)
Central institutional audit ledger capturing authentication, privilege escalation, rule modification, and data export events.

| Column | Type | Nullable | Description |
|---|---|---|---|
| `id` | UUID | No | Primary Key |
| `actor_id` | UUID | Yes | FK -> `accounts_user.id` (`ON DELETE SET NULL`) |
| `actor_label` | VARCHAR(255) | No | Human-readable actor identity snapshot (e.g. "admin@ku.ac.ug") |
| `action` | VARCHAR(64) | No | Action verb (e.g. `AUTH_LOGIN`, `SESSION_OPEN`, `RECORD_UPDATE`) |
| `target_type` | VARCHAR(64) | No | Entity category (e.g. `USER`, `SESSION`, `ATTENDANCE_RECORD`) |
| `target_id` | VARCHAR(64) | No | String identifier of affected record |
| `outcome` | VARCHAR(16) | No | Result code: `SUCCESS`, `DENIED`, `FAILURE`, `ERROR` |
| `ip_address` | INET | Yes | Client IP address (supporting IPv4 and IPv6) |
| `metadata` | JSONB | No | Structured contextual payload (diffs, filters, user agent) |
| `created_at` | TIMESTAMPTZ | No | Immutable timestamp of event |

> **Trigger Protection:** Protected by PostgreSQL trigger `audit_logs_auditevent_append_only`. Disallows `UPDATE` and `DELETE` operations.

---

### 3.7 Notifications, Announcements & Export Caching

#### Table: `notifications_notification`
Personalized student and staff alerts (low-attendance warnings, correction resolutions).

| Column | Type | Nullable | Description |
|---|---|---|---|
| `id` | UUID | No | Primary Key |
| `recipient_id` | UUID | No | FK -> `accounts_user.id` (`ON DELETE CASCADE`) |
| `type` | VARCHAR(32) | No | Classification (e.g. `LOW_ATTENDANCE`, `CORRECTION_APPROVED`) |
| `title` | VARCHAR(128) | No | Summary subject line |
| `body` | TEXT | No | Notification message content |
| `payload` | JSONB | No | Machine-readable deep link references (e.g. `{session_id: "..."}`) |
| `read_at` | TIMESTAMPTZ | Yes | Acknowledgement timestamp (`NULL` if unread) |
| `created_at` | TIMESTAMPTZ | No | Dispatch timestamp |

#### Table: `notifications_announcement`
Broadcast messages from Academic Administrators or Lecturers.

| Column | Type | Nullable | Description |
|---|---|---|---|
| `id` | UUID | No | Primary Key |
| `author_id` | UUID | No | FK -> `accounts_user.id` (`ON DELETE RESTRICT`) |
| `title` | VARCHAR(128) | No | Announcement headline |
| `body` | TEXT | No | Announcement text |
| `audience_role` | VARCHAR(32) | Yes | Target role filter: `ALL`, `STUDENTS`, `LECTURERS` |
| `department_id` | UUID | Yes | FK -> `departments_department.id` (Target department) |
| `course_id` | UUID | Yes | FK -> `courses_course.id` (Target course) |
| `published_at` | TIMESTAMPTZ | No | Publication timestamp |
| `recipient_count`| INTEGER | No | Number of target inboxes addressed |

#### Table: `reports_reportexport`
Metadata and temporary storage for background-generated PDF and Excel reports.

| Column | Type | Nullable | Description |
|---|---|---|---|
| `id` | UUID | No | Primary Key |
| `requested_by_id`| UUID | No | FK -> `accounts_user.id` (`ON DELETE RESTRICT`) |
| `status` | VARCHAR(16) | No | Generation state: `PENDING`, `READY`, `FAILED` |
| `error` | VARCHAR(255) | Yes | Error message if generation failed |
| `report_type` | VARCHAR(32) | No | Category: `COURSE_SUMMARY`, `STUDENT_ATTENDANCE`, `AUDIT_LOG` |
| `file_format` | VARCHAR(8) | No | Output format: `PDF`, `EXCEL` |
| `parameters` | JSONB | No | Applied filter configuration |
| `file` | VARCHAR(255) | Yes | Filepath to generated document |
| `row_count` | INTEGER | No | Data rows included in report |
| `file_size` | INTEGER | No | Document file size in bytes |
| `expires_at` | TIMESTAMPTZ | No | Scheduled purge deadline (Default: created_at + 24 hours) |

---

## 4. Append-Only Database Triggers

To fulfill strict regulatory audit compliance under the **Uganda Data Protection and Privacy Act 2019**, historical audit logs and record revisions are guaranteed immutable at the storage engine tier.

### PostgreSQL Implementation
```sql
CREATE OR REPLACE FUNCTION kuqr_prevent_modification() RETURNS trigger AS $$
BEGIN
    RAISE EXCEPTION '% rows are append-only (% blocked)', TG_TABLE_NAME, TG_OP;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER audit_logs_auditevent_append_only
BEFORE UPDATE OR DELETE ON audit_logs_auditevent
FOR EACH ROW EXECUTE FUNCTION kuqr_prevent_modification();

CREATE TRIGGER attendance_attendancerecordrevision_append_only
BEFORE UPDATE OR DELETE ON attendance_attendancerecordrevision
FOR EACH ROW EXECUTE FUNCTION kuqr_prevent_modification();
```

### SQLite Equivalent (Local Development/Unit Testing)
```sql
CREATE TRIGGER audit_logs_auditevent_no_update BEFORE UPDATE ON audit_logs_auditevent
BEGIN SELECT RAISE(ABORT, 'audit_logs_auditevent rows are append-only'); END;

CREATE TRIGGER audit_logs_auditevent_no_delete BEFORE DELETE ON audit_logs_auditevent
BEGIN SELECT RAISE(ABORT, 'audit_logs_auditevent rows are append-only'); END;

CREATE TRIGGER attendance_attendancerecordrevision_no_update BEFORE UPDATE ON attendance_attendancerecordrevision
BEGIN SELECT RAISE(ABORT, 'attendance_attendancerecordrevision rows are append-only'); END;

CREATE TRIGGER attendance_attendancerecordrevision_no_delete BEFORE DELETE ON attendance_attendancerecordrevision
BEGIN SELECT RAISE(ABORT, 'attendance_attendancerecordrevision rows are append-only'); END;
```

---

## 5. Performance Indexing Matrix

High-volume query patterns (real-time live attendance counters, student mobile dashboards, and auditor query logs) are supported by targeted single and compound B-tree indexes:

| Table | Index Columns | Purpose |
|---|---|---|
| `accounts_userrole` | `(user_id)` | Fast role resolution on token authentication |
| `students_studentprofile` | `(department_id)` | Cohort filtering and departmental reporting |
| `courses_course` | `(department_id)` | Departmental course catalog lookups |
| `enrolments_courseenrolment` | `(course_id, status)` | Fast course roster check-in eligibility queries |
| `qr_sessions_attendancesession` | `(course_id, status)` | Live lecture queries and active session discovery |
| `qr_sessions_attendancesession` | `(status)` | Automated session expiration cron sweep |
| `attendance_attendancerecord` | `(student_id)` | Instant student history & aggregate percentage queries |
| `attendance_attendancerecord` | `(course_id, status)` | Course absenteeism and analytics dashboards |
| `attendance_attendancerecord` | `(session_id, status)` | Live attendance counter on lecturer display |
| `attendance_attendancecorrectionrequest` | `(status)` | Pending correction review queues |
| `audit_logs_auditevent` | `(actor_id, created_at)` | Auditor investigations by specific staff member |
| `audit_logs_auditevent` | `(action, created_at)` | Forensic tracking of high-risk actions (e.g. `USER_LOCKED`) |
| `audit_logs_auditevent` | `(target_type, target_id)` | Full change trail lookups for specific courses or sessions |
| `notifications_notification` | `(recipient_id, read_at)` | Instant calculation of unread notification badge counter |
