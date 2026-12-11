# System Architecture, Data Flow Diagrams (DFD) & Entity-Relationship Diagram (ERD)
## Proposed QR-Code University Attendance Management System — Kampala University (Uganda)

> [!IMPORTANT]
> **Institutional Notice:**
> This architectural specification and design documentation represents the proposed Kampala University Attendance Management System. All workflows, data protection measures, and system integrations conform to university specifications and the Uganda Data Protection and Privacy Act 2019.

---

## 1. System Architecture

The system is architected as a modern, decoupled, multi-tier cloud application engineered for high concurrency, security, and accessibility.

### 1.1 High-Level Architectural Diagram

```mermaid
flowchart TB
    subgraph ClientTier ["1. Presentation & Client Tier"]
        direction TB
        MobileUser["Student Mobile Device\n(Chrome / Safari / Firefox)"]
        LecturerDisplay["Lecturer PC / Auditorium Projector\n(Projector Mode + Screen Wake Lock)"]
        AdminStation["Administrator & Auditor Workstation\n(Desktop Browser)"]
    end

    subgraph EdgeTier ["2. Edge & Ingress Tier (Vercel CDN)"]
        direction TB
        VercelEdge["Vercel Edge Network\n(SSL Termination, Global Anycast CDN)"]
        EdgeHeaders["Security Headers\n(Permissions-Policy: camera=(self),\nCSP, X-Frame-Options: DENY)"]
        EdgeProxy["Reverse Proxy Layer\n(Rewrite /api/v1/:path* -> Vercel Django API)"]
    end

    subgraph AppTier ["3. Application & API Tier (Vercel Python Function)"]
        direction TB
        DjangoREST["Django 5 + Django REST Framework\n(Vercel WSGI Function)"]
        
        subgraph DjangoModules ["Core Modular Subsystems"]
            AuthMod["Authentication & RBAC\n(SimpleJWT, Lockout Throttling)"]
            AcademicMod["Academic Registry\n(Depts, Programmes, Courses, Enrolments)"]
            QRMod["Dynamic QR Engine\n(HMAC-SHA256, 30s TTL, 25s Rotation)"]
            AttendanceMod["Attendance Ledger\n(Atomic Transactions, Lateness Logic)"]
            AuditMod["Forensic Audit Engine\n(IP Tracking, Event Telemetry)"]
            ReportMod["Reporting Engine\n(ReportLab PDF & openpyxl Excel)"]
        end
    end

    subgraph AsyncTier ["4. Asynchronous & Maintenance Tier"]
        direction TB
        SupabaseCron1["Cron: close_expired_sessions (*/5 min)"]
        SupabaseCron2["Cron: send_low_attendance_warnings (15:00 UTC)"]
        SupabaseCron3["Cron: purge_expired_exports (Hourly)"]
        SupabaseCron4["Cron: purge_old_records (Weekly)"]
        SMTPGateway["Institutional SMTP Mailer\n(Password Resets, Attendance Alerts)"]
    end

    subgraph DataTier ["5. Data & Persistence Tier (Supabase PostgreSQL)"]
        direction TB
        ConnectionPool["Supavisor Transaction Pooler\n(psycopg3, SSL)"]
        RelationalDB[("PostgreSQL Engine\n(ACID, Compound Indexes, Foreign Keys)")]
        AppendOnlyTriggers["Database-Level Append-Only Triggers\n(PL/pgSQL: Prevent UPDATE & DELETE\non Audit Events and Record Revisions)"]
    end

    %% Connections
    MobileUser -->|"HTTPS (SPA Assets)"| VercelEdge
    LecturerDisplay -->|"HTTPS (SPA Assets)"| VercelEdge
    AdminStation -->|"HTTPS (SPA Assets)"| VercelEdge

    VercelEdge --- EdgeHeaders
    VercelEdge --> EdgeProxy
    EdgeProxy -->|"HTTPS REST API / JSON"| DjangoREST
    
    DjangoREST --> DjangoModules

    DjangoModules --> ConnectionPool
    ConnectionPool --> RelationalDB
    RelationalDB --- AppendOnlyTriggers

    SupabaseCron1 -->|"Vault secret + HTTP"| DjangoREST
    SupabaseCron2 -->|"Vault secret + HTTP"| DjangoREST
    SupabaseCron3 -->|"Vault secret + HTTP"| DjangoREST
    SupabaseCron4 -->|"Vault secret + HTTP"| DjangoREST

    DjangoModules -.->|"TLS SMTP"| SMTPGateway
```

---

### 1.2 Tier-by-Tier Architectural Breakdown

#### 1. Presentation Tier (Frontend SPA)
- **Framework:** React 19 bootstrapped with Vite 8.
- **Styling Architecture:** **Pure CSS** using custom design tokens (`tokens.css`, `index.css`). **Zero Tailwind CSS** to ensure high-performance, predictable cascading, and adherence to strict university styling standards.
- **Hardware Integration:**
  - `html5-qrcode` drives the browser camera viewport for cross-platform barcode/QR scanning on Android and iOS.
  - **Screen Wake Lock API:** Prevents auditorium projector displays from sleeping during active lectures.
- **State & Communication:** Axios instance with automatic request interceptor for JWT injection and response interceptor for seamless `401 Unauthorized` token refreshing; React Context API for global authentication state.

#### 2. Application & API Tier (Backend)
- **Framework:** Python 3.12 + Django 5 + Django REST Framework.
- **Serving Architecture:** Vercel Python WSGI Function; Vercel builds and serves Django static assets through its CDN.
- **Authentication & Security:** Django Simple JWT with Argon2id/PBKDF2 password hashing, IP-aware brute-force rate-limiting, and account lockout after 5 consecutive failed attempts.
- **Document Generation:** Native Python ReportLab engine rendering official university PDF attendance sheets and openpyxl generating multi-tab Excel workbooks.

#### 3. Data & Storage Tier (Supabase PostgreSQL)
- **Storage Engine:** Supabase PostgreSQL using `psycopg3` through the Supavisor transaction pooler.
- **File storage:** Django's current local file storage is not durable across Vercel Function invocations; Supabase Storage integration is required before production use of persisted report/import files.
- **Database Immutability:** PL/pgSQL triggers (`kuqr_prevent_modification`) enforce strict append-only constraints on `audit_logs_auditevent` and `attendance_attendancerecordrevision`. Any attempt to `UPDATE` or `DELETE` these rows generates an uncatchable database exception.
- **Referential Integrity:** `ON DELETE RESTRICT` / `PROTECT` semantics on all academic structure and identity tables prevent cascading data loss.

---

## 2. Data Flow Diagrams (DFD)

### 2.1 DFD Level 0: Context Diagram

The Context Diagram defines the system boundary, external human and system actors, and high-level input/output data flows.

```mermaid
flowchart TD
    subgraph ExternalEntities ["External Entities"]
        Student["Student"]
        Lecturer["Lecturer / Instructor"]
        AcademicAdmin["Academic Administrator"]
        SuperAdmin["Super Administrator"]
        Auditor["Privacy / Audit Reviewer"]
        SMTP["Email Gateway (SMTP)"]
    end

    System(("0.0\nKampala University\nQR-Code Attendance\nManagement System"))

    %% Student Flows
    Student -->|"Credentials, Dynamic QR Scan Tokens,\nCorrection Dispute Requests"| System
    System -->|"Validation Feedback, Attendance History,\nAttendance %, Dispute Notifications"| Student

    %% Lecturer Flows
    Lecturer -->|"Session Details, Session Start/End Commands,\nManual Attendance Entries, Dispute Approvals"| System
    System -->|"Rotating QR Images, Live Attendance Counts,\nStudent Rosters, Course PDF Reports"| Lecturer

    %% Academic Admin Flows
    AcademicAdmin -->|"Course Allocations, Enrolment Rosters,\nDepartment Announcements, Policy Settings"| System
    System -->|"Departmental Analytics, At-Risk Student Lists,\nOfficial Examination Reports"| AcademicAdmin

    %% Super Admin Flows
    SuperAdmin -->|"System Configurations, User Provisions,\nAttendance Rules, Academic Calendar"| System
    System -->|"System-wide Telemetry, Security Alerts,\nUser Audits, Health Status"| SuperAdmin

    %% Privacy Reviewer Flows
    Auditor -->|"Audit Log Queries, Revision Filter Requests"| System
    System -->|"Immutable Audit Logs, Record Revision Trails,\nForensic Event Diffs"| Auditor

    %% External System Flows
    System -->|"Dispatch Password Reset Links,\nLow-Attendance Warning Emails"| SMTP
```

---

### 2.2 DFD Level 1: System Operational Decomposition

Decomposes the core system into seven interconnected sub-processes and five central data stores.

```mermaid
flowchart TB
    %% Entities
    Student["Student"]
    Lecturer["Lecturer"]
    Admin["Administrator\n(Super / Academic)"]
    Auditor["Audit Reviewer"]

    %% Data Stores
    subgraph DataStores ["Data Stores"]
        D1[("D1: Users, Roles & Credentials")]
        D2[("D2: Academic Hierarchy & Enrolments")]
        D3[("D3: Class Sessions & QR Tokens")]
        D4[("D4: Attendance Records & Revisions")]
        D5[("D5: Forensic Audit Logs")]
    end

    %% Sub-Processes
    P1(("1.0\nAuthentication\n& RBAC"))
    P2(("2.0\nAcademic Structure\n& Enrolment"))
    P3(("3.0\nSession & Dynamic\nQR Generation"))
    P4(("4.0\nAttendance Capture\n& Validation"))
    P5(("5.0\nDispute &\nCorrection Review"))
    P6(("6.0\nReporting &\nAnalytics"))
    P7(("7.0\nForensic Audit\nLogging"))

    %% Process 1.0 Flows
    Student & Lecturer & Admin & Auditor -->|"Login (email, password)"| P1
    P1 <-->|"Validate credentials, fetch roles"| D1
    P1 -->|"JWT Access/Refresh tokens"| Student & Lecturer & Admin & Auditor
    P1 -.->|"Log auth attempts, lockouts"| D5

    %% Process 2.0 Flows
    Admin -->|"Departments, Programmes, Courses, Rosters"| P2
    P2 <-->|"Read / Write course & student dossiers"| D2
    P2 -.->|"Log curriculum/roster modifications"| D5

    %% Process 3.0 Flows
    Lecturer -->|"Schedule session, Open attendance"| P3
    P3 <-->|"Verify course assignment"| D2
    P3 <-->|"Write session status, write cryptotokens"| D3
    P3 -->|"Dynamic QR code stream (25s refresh)"| Lecturer

    %% Process 4.0 Flows
    Student -->|"Submit scanned QR token"| P4
    Lecturer -->|"Submit manual attendance with reason"| P4
    P4 <-->|"Verify token validity & expiration"| D3
    P4 <-->|"Verify active enrolment"| D2
    P4 <-->|"Check duplicate & write attendance"| D4
    P4 -->|"Immediate check-in feedback"| Student
    P4 -->|"Live count polling updates"| Lecturer
    P4 -.->|"Log invalid/suspicious check-in attempts"| D5

    %% Process 5.0 Flows
    Student -->|"File correction request"| P5
    Lecturer -->|"Approve / Reject correction with note"| P5
    P5 <-->|"Read record, write dispute status"| D4
    P5 -.->|"Write immutable revision history"| D4
    P5 -.->|"Log dispute adjudication"| D5

    %% Process 6.0 Flows
    Lecturer & Admin -->|"Request report (PDF/Excel)"| P6
    P6 <-->|"Aggregate attendance metrics"| D4
    P6 <-->|"Fetch course & student metadata"| D2
    P6 -->|"Compiled ReportLab PDF / Excel sheet"| Lecturer & Admin

    %% Process 7.0 Flows
    Auditor -->|"Query audit logs & revisions"| P7
    P7 <-->|"Read-only access to immutable event ledger"| D5
    P7 <-->|"Read-only access to record revision history"| D4
    P7 -->|"Forensic diffs and compliance tables"| Auditor
```

---

### 2.3 DFD Level 2: Attendance Capture & Validation Sub-Process (Process 4.0)

A detailed decomposition of the core attendance verification engine showing all algorithmic checks, validation gates, atomic transactions, and failure branches.

```mermaid
flowchart TD
    StartCheckIn(["Student submits QR Token Payload\n(KUQR1.<nonce> + Bearer JWT)"])

    P4_1["4.1 Authenticate & Extract Identity\n(Resolve Student Profile & User ID)"]
    P4_2["4.2 Resolve Session & Cryptotoken\n(Lookup Session ID & Token Hash in D3)"]
    P4_3{"Is Token Valid\n& Not Expired?\n(Now <= expires_at + grace)"}
    P4_4{"Is Session OPEN?\n(status == 'OPEN')"}
    P4_5{"Is Student Actively\nEnrolled in Course?\n(Lookup D2 Enrolments)"}
    P4_6{"Has Student Already\nChecked In?\n(Lookup D4 Records)"}
    P4_7["4.3 Evaluate Lateness Rule\n(Check elapsed time against late_after_minutes)"]
    P4_8["4.4 Atomic Database Transaction:\n- Create AttendanceRecord\n- Set method = 'QR'\n- Set validation_outcome = 'VALID'"]
    P4_9["4.5 Record Telemetry in CheckInAttempt\n(Record student, session, outcome = 'SUCCESS')"]
    P4_10["4.6 Return HTTP 201 Created\n(Status: PRESENT or LATE)"]

    %% Rejection Branches
    R_Auth["Reject: 401 Unauthorized"]
    R_Token["Reject: 400 Bad Request\n(Token expired or invalid)"]
    R_Session["Reject: 400 Bad Request\n(Session is closed or cancelled)"]
    R_Enrol["Reject: 403 Forbidden\n(Student not enrolled in course)"]
    R_Dup["Reject: 409 Conflict\n(Attendance already recorded)"]

    LogAttempt["Record CheckInAttempt in D3\n(Outcome: EXPIRED / NOT_ENROLLED / CONFLICT)"]

    %% Flow connections
    StartCheckIn --> P4_1
    P4_1 -->|Invalid Auth| R_Auth
    P4_1 -->|Valid Auth| P4_2

    P4_2 --> P4_3
    P4_3 -- No --> R_Token --> LogAttempt
    P4_3 -- Yes --> P4_4

    P4_4 -- No --> R_Session --> LogAttempt
    P4_4 -- Yes --> P4_5

    P4_5 -- No --> R_Enrol --> LogAttempt
    P4_5 -- Yes --> P4_6

    P4_6 -- Yes --> R_Dup --> LogAttempt
    P4_6 -- No --> P4_7

    P4_7 --> P4_8
    P4_8 --> P4_9
    P4_9 --> P4_10
```

---

## 3. Entity-Relationship Diagram (ERD)

The relational schema maps out all entities, primary/foreign keys, cardinality, constraints, and audit trails.

```mermaid
erDiagram
    accounts_user {
        uuid id PK
        varchar email UK
        varchar password
        varchar full_name
        varchar phone
        boolean is_active
        boolean is_staff
        boolean is_superuser
        boolean must_change_password
        smallint failed_login_count
        timestamptz locked_until
        timestamptz last_login
        timestamptz created_at
        timestamptz updated_at
    }

    accounts_role {
        bigint id PK
        varchar code UK
        varchar description
    }

    accounts_userrole {
        uuid id PK
        uuid user_id FK
        bigint role_id FK
        uuid department_id FK
        uuid assigned_by_id FK
        timestamptz created_at
    }

    departments_department {
        uuid id PK
        varchar code UK
        varchar name
        text description
        uuid admin_id FK
        boolean is_active
        timestamptz created_at
    }

    academics_academicyear {
        uuid id PK
        varchar label UK
        date start_date
        date end_date
        boolean is_active
        timestamptz created_at
    }

    academics_semester {
        uuid id PK
        uuid academic_year_id FK
        smallint number
        date start_date
        date end_date
        date registration_start
        date registration_end
        boolean is_active
        timestamptz created_at
    }

    programmes_programme {
        uuid id PK
        varchar code UK
        varchar name
        uuid department_id FK
        smallint duration_years
        varchar qualification_level
        boolean is_active
        timestamptz created_at
    }

    students_studentprofile {
        uuid id PK
        uuid user_id FK,UK
        varchar registration_number UK
        uuid programme_id FK
        uuid department_id FK
        smallint year_of_study
        uuid intake_year_id FK
        timestamptz created_at
    }

    lecturers_lecturerprofile {
        uuid id PK
        uuid user_id FK,UK
        varchar staff_id UK
        uuid department_id FK
        timestamptz created_at
    }

    courses_course {
        uuid id PK
        varchar code
        varchar title
        text description
        smallint credit_units
        uuid department_id FK
        uuid programme_id FK
        smallint year_of_study
        uuid semester_id FK
        boolean is_active
        timestamptz created_at
    }

    courses_courseassignment {
        uuid id PK
        uuid course_id FK
        uuid lecturer_id FK
        boolean is_primary
        timestamptz ended_at
        timestamptz created_at
    }

    enrolments_courseenrolment {
        uuid id PK
        uuid student_id FK
        uuid course_id FK
        varchar status
        timestamptz created_at
    }

    qr_sessions_attendancerule {
        uuid id PK
        uuid department_id FK
        uuid course_id FK
        smallint late_after_minutes
        smallint token_ttl_seconds
        smallint token_grace_seconds
        smallint refresh_interval_seconds
        smallint low_attendance_threshold
        smallint correction_window_days
        timestamptz created_at
    }

    qr_sessions_attendancesession {
        uuid id PK
        uuid course_id FK
        uuid lecturer_id FK
        varchar title
        timestamptz scheduled_start
        timestamptz scheduled_end
        varchar status
        timestamptz opened_at
        timestamptz closed_at
        smallint late_after_minutes
        uuid created_by_id FK
        timestamptz created_at
    }

    qr_sessions_qrtoken {
        uuid id PK
        uuid session_id FK
        varchar token_hash UK
        timestamptz expires_at
        timestamptz revoked_at
        timestamptz created_at
    }

    qr_sessions_checkinattempt {
        uuid id PK
        uuid session_id FK
        uuid student_id FK
        varchar outcome
        jsonb metadata
        timestamptz created_at
    }

    attendance_attendancerecord {
        uuid id PK
        uuid session_id FK
        uuid student_id FK
        uuid course_id FK
        varchar status
        varchar method
        varchar validation_outcome
        timestamptz recorded_at
        uuid operator_id FK
        varchar reason
        varchar idempotency_key UK
        timestamptz created_at
    }

    attendance_attendancerecordrevision {
        uuid id PK
        uuid record_id FK
        varchar previous_status
        varchar new_status
        uuid actor_id FK
        varchar reason
        uuid correction_request_id FK
        timestamptz created_at
    }

    attendance_attendancecorrectionrequest {
        uuid id PK
        uuid record_id FK
        uuid requested_by_id FK
        varchar requested_status
        text reason
        varchar status
        uuid reviewed_by_id FK
        varchar review_note
        timestamptz reviewed_at
        timestamptz created_at
    }

    audit_logs_auditevent {
        uuid id PK
        uuid actor_id FK
        varchar actor_label
        varchar action
        varchar target_type
        varchar target_id
        varchar outcome
        inet ip_address
        jsonb metadata
        timestamptz created_at
    }

    notifications_notification {
        uuid id PK
        uuid recipient_id FK
        varchar type
        varchar title
        text body
        jsonb payload
        timestamptz read_at
        timestamptz created_at
    }

    notifications_announcement {
        uuid id PK
        uuid author_id FK
        varchar title
        text body
        varchar audience_role
        uuid department_id FK
        uuid course_id FK
        timestamptz published_at
        integer recipient_count
        timestamptz created_at
    }

    reports_reportexport {
        uuid id PK
        uuid requested_by_id FK
        varchar status
        varchar error
        varchar report_type
        varchar file_format
        jsonb parameters
        varchar file
        integer row_count
        integer file_size
        timestamptz expires_at
        timestamptz created_at
    }

    %% Relationships
    accounts_user ||--o{ accounts_userrole : "assigned"
    accounts_role ||--o{ accounts_userrole : "granted_in"
    departments_department ||--o{ accounts_userrole : "scopes"
    accounts_user ||--o| students_studentprofile : "has_profile"
    accounts_user ||--o| lecturers_lecturerprofile : "has_profile"
    departments_department ||--o{ programmes_programme : "offers"
    departments_department ||--o{ courses_course : "owns"
    academics_academicyear ||--o{ academics_semester : "comprises"
    academics_academicyear ||--o{ students_studentprofile : "intake_cohort"
    programmes_programme ||--o{ courses_course : "includes"
    programmes_programme ||--o{ students_studentprofile : "enrols"
    academics_semester ||--o{ courses_course : "delivered_in"
    courses_course ||--o{ courses_courseassignment : "allocated"
    lecturers_lecturerprofile ||--o{ courses_courseassignment : "teaches"
    students_studentprofile ||--o{ enrolments_courseenrolment : "registers"
    courses_course ||--o{ enrolments_courseenrolment : "registered_in"
    courses_course ||--o{ qr_sessions_attendancesession : "holds"
    lecturers_lecturerprofile ||--o{ qr_sessions_attendancesession : "instructs"
    qr_sessions_attendancesession ||--o{ qr_sessions_qrtoken : "generates"
    qr_sessions_attendancesession ||--o{ qr_sessions_checkinattempt : "logs_attempt"
    students_studentprofile ||--o{ qr_sessions_checkinattempt : "makes_attempt"
    qr_sessions_attendancesession ||--o{ attendance_attendancerecord : "records"
    students_studentprofile ||--o{ attendance_attendancerecord : "attends"
    courses_course ||--o{ attendance_attendancerecord : "tallied_for"
    attendance_attendancerecord ||--o{ attendance_attendancerecordrevision : "tracks_history"
    attendance_attendancerecord ||--o| attendance_attendancecorrectionrequest : "disputed_in"
    accounts_user ||--o{ audit_logs_auditevent : "triggered_by"
    accounts_user ||--o{ notifications_notification : "receives"
    accounts_user ||--o{ notifications_announcement : "authors"
    accounts_user ||--o{ reports_reportexport : "requests"
```

---

## 4. Entity-Relationship & Relational Integrity Matrix

| Entity | Primary Key | Foreign Key Dependencies | Integrity Constraints | Trigger Guards |
|---|---|---|---|---|
| `accounts_user` | `id` (UUID) | None | `UNIQUE (email)` | Lockout policy at 5 failures |
| `accounts_userrole` | `id` (UUID) | `user_id`, `role_id`, `department_id` | Compound uniqueness on scoped / unscoped roles | None |
| `academics_academicyear` | `id` (UUID) | None | `CHECK (start_date < end_date)`, at most 1 active year | None |
| `academics_semester` | `id` (UUID) | `academic_year_id` | `UNIQUE (academic_year_id, number)`, at most 1 active semester | None |
| `students_studentprofile` | `id` (UUID) | `user_id`, `programme_id`, `department_id`, `intake_year_id` | `UNIQUE (user_id)`, `UNIQUE (registration_number)` | None |
| `courses_course` | `id` (UUID) | `department_id`, `programme_id`, `semester_id` | `UNIQUE (code, semester_id)` | `ON DELETE RESTRICT` |
| `enrolments_courseenrolment` | `id` (UUID) | `student_id`, `course_id` | `UNIQUE (student_id, course_id)` | Enforces scan eligibility |
| `qr_sessions_attendancesession` | `id` (UUID) | `course_id`, `lecturer_id`, `created_by_id` | `CHECK (scheduled_start < scheduled_end)`, 1 open session per course | Auto-seal on end |
| `qr_sessions_qrtoken` | `id` (UUID) | `session_id` | `UNIQUE (token_hash)`, 30s TTL | Immediate revocation on close |
| `attendance_attendancerecord` | `id` (UUID) | `session_id`, `student_id`, `course_id`, `operator_id` | `UNIQUE (session_id, student_id)`, `UNIQUE (idempotency_key)` | Manual entry justification check |
| `attendance_attendancerecordrevision` | `id` (UUID) | `record_id`, `actor_id`, `correction_request_id` | Foreign keys reference record and reviewer | **APPEND-ONLY TRIGGER:** Blocks `UPDATE` and `DELETE` |
| `attendance_attendancecorrectionrequest` | `id` (UUID) | `record_id`, `requested_by_id`, `reviewed_by_id` | Partial unique: 1 `PENDING` request per record | 14-day window limit |
| `audit_logs_auditevent` | `id` (UUID) | `actor_id` | INET IP storage, JSONB payload | **APPEND-ONLY TRIGGER:** Blocks `UPDATE` and `DELETE` |
