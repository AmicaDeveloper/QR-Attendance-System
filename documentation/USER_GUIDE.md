# User Operational Manual
## Proposed QR-Code University Attendance Management System — Kampala University (Uganda)

> [!IMPORTANT]
> **Institutional Notice:**
> This operational manual is developed for the proposed Kampala University Attendance Management System. All workflows, approval chains, and attendance percentage regulations represent proposed institutional standards and are subject to Senate and Academic Registrar validation.

---

## 1. System Overview & User Authentication

The Kampala University QR-Code Attendance System replaces paper sign-in sheets with cryptographically secure, dynamic QR codes displayed during lectures.

### 1.1 Role-Specific Authentication Identifiers
To streamline user access across diverse student and staff populations, authentication is tailored by user role:
1. **Students:** Log in using their official university **Registration Number** (e.g. `KU0049922023` or `ku0049922025`, at least 12 characters, case-insensitive) and password. Students are not required to remember or manage personal email addresses.
2. **Lecturers:** Log in using their official university **Staff Number / ID** (e.g. `STAFF001` or `STAFF/KU/2026/01`, case-insensitive) and password.
3. **Administrators (Super Admin & Academic Admin):** Log in using their institutional university **Email** (e.g. `admin@ku.ac.ug`) and password.

### 1.2 Targeted Attendance Alerts
The system is configured so that students and lecturers exclusively receive targeted attendance alerts, minimizing notification fatigue:
- **Student Attendance Alerts:** Instant alerts upon check-in confirmation (`Attendance Alert: Present`, `Attendance Alert: Late`), manual lecturer recording (`Attendance Alert: Manual`), and session closure (`Attendance Alert: Present / Absent`).
- **Lecturer Attendance Alerts:** Automated summary alert upon session finalization (`Attendance Alert: Course Summary`) detailing total present, late, manual, and absent counts.

### 1.3 User Roles and Access Scope
The system enforces server-side Role-Based Access Control (RBAC) across five user roles:
1. **Super Administrator (`SUPER_ADMIN`):** University-wide configuration, academic structure, user lifecycle management, student device resets, attendance rules, and complete system audit.
2. **Academic Administrator (`ACADEMIC_ADMIN`):** Departmental and programme management, lecturer course allocations, student enrolment oversight, departmental reports, and attendance dispute resolution.
3. **Lecturer / Instructor (`LECTURER`):** Lecture session scheduling, dynamic QR code projection, real-time check-in monitoring, manual entry fallback, and course attendance verification.
4. **Student (`STUDENT`):** Mobile QR scanning, real-time attendance tracking, attendance percentage monitoring, personal report generation, and correction request submission.
5. **Privacy / Audit Reviewer (`AUDIT_REVIEWER`):** Independent compliance oversight, access to immutable audit trails, and data protection verification.

---

## 2. Super Administrator Manual

The Super Administrator possesses unrestricted institutional management permissions accessible via the `/admin` navigation tree.

### 2.1 Academic Structure Configuration
Before students can enrol or lecturers can teach, administrators must establish the institutional hierarchy:
1. **Academic Years & Semesters (`/admin/calendar`):**
   - Click **Add Academic Year** (e.g., `2026/2027`, Start: `2026-08-15`, End: `2027-06-30`).
   - Define Semesters within the academic year (Semester 1, Semester 2, or Recess term), specifying teaching dates and registration periods. Set the active semester toggle.
2. **Departments (`/admin/departments`):**
   - Create university departments (e.g., *Department of Computer Science & Information Technology*, Code: `CIT`).
   - Assign designated Departmental Deans or Academic Administrators.
3. **Programmes (`/admin/programmes`):**
   - Register degree offerings (e.g., *Bachelor of Information Technology*, Code: `BIT`, Duration: 3 Years, Level: `BACHELORS`).
4. **Courses (`/admin/courses`):**
   - Create course units (e.g., `BIT1101` — *Introduction to Information Technology*, 3 Credit Units), binding them to their respective department, programme, year of study, and semester.

### 2.2 User Lifecycle Management (`/admin/users` & `/admin/students`)
Administrators manage institutional accounts for staff and students:
- **Provisioning Students (`/admin/students`):**
  - Click **Add Student** and provide:
    - **Registration Number:** Mandatory official university reg number (e.g. `KU0049922023`, at least 12 characters).
    - **Student Number:** Mandatory secondary student identifier (e.g. `BCSIT/04/028D/AUG/2026`, min 22 characters).
    - **Full Legal Name:** Student's complete official name.
    - **Programme & Department:** Academic degree curriculum.
    - **Year of Study:** Academic level (Year 1 to Year 5).
    - **Email (Optional):** If left blank, the system automatically assigns the official institutional student email (`<reg_no>@student.ku.ac.ug`).
- **Student Hardware Device Locking & Reset:**
  - Each student is locked to one physical smartphone device upon their first successful attendance scan.
  - If a student reports a damaged, lost, or upgraded phone, an authorized administrator can navigate to `/admin/students`, locate the student record, and click **Reset Device**. This safely disassociates the previous hardware signature and permits the student to bind their new device on their next attendance scan.
- **Provisioning Lecturers & Staff (`/admin/users` & `/admin/lecturers`):**
  - Supply legal name, official university email (`@ku.ac.ug`), phone number, department assignment, and **Staff Number / ID** (e.g. `STAFF/KU/2026/01`). Lecturers use their Staff ID for all logins.
- **Account Lockout & Password Resets:** If an account is locked due to 5 consecutive failed login attempts, click **Unlock Account**. Administrators can issue secure password reset links or flag accounts with **Must Change Password on Next Login**.
- **Deactivation:** Deactivating an account revokes all active JWT tokens immediately without deleting historical attendance or audit logs.

### 2.3 Attendance Rule Governance (`/admin/settings`)
Administrators can fine-tune attendance policies across the university:
- **Default Policy:** Global settings apply to all courses unless overridden.
- **Department & Course Overrides:** Select a specific Department or Course to customize:
  - **Lateness Cutoff (Minutes):** Minutes after lecture start when check-in is flagged `LATE` rather than `PRESENT` (Default: 15 min).
  - **QR Code Lifetime (Seconds):** Cryptotoken validity duration (Default: 30s).
  - **Grace Period (Seconds):** Clock skew buffer accommodating slow network transmission (Default: 5s).
  - **Screen Rotation Frequency (Seconds):** Refresh cadence for the lecturer projector display (Default: 25s).
  - **Low Attendance Alarm Threshold (%):** Threshold under which warning notifications are triggered to students and advisors (Default: 75%).
  - **Dispute Resolution Window (Days):** Number of days after lecture completion during which correction requests can be filed (Default: 14 days).

---

## 3. Academic Administrator Manual

Academic Administrators supervise their assigned academic departments via `/academic`.

### 3.1 Course Allocations & Rosters
- **Assigning Lecturers (`/admin/courses` or `/academic`):** Allocate course units to qualified lecturers, designating one instructor as the primary lead.
- **Student Enrolments (`/admin/enrolments`):** Verify student course registrations. Support is provided for single enrolments or bulk CSV importation. Only actively enrolled students can scan for attendance.

### 3.2 Departmental Monitoring & Reports
- **Executive Dashboard:** Access real-time departmental attendance rates, course-by-course attendance distributions, and a roster of students at risk of falling below the 75% exam sitting threshold.
- **Official Exports (`/shared/reports`):** Generate signed departmental attendance sheets and semester summary reports in PDF or Excel format for examination boards.

---

## 4. Lecturer / Instructor Manual

The Lecturer portal (`/lecturer`) is optimized for classroom management and rapid attendance capture.

### 4.1 Scheduling & Initiating a Class Session
1. Log in to the Lecturer Portal.
2. Select **Sessions** > **Schedule Session**.
3. Choose the assigned course, lecture title (e.g. *Lecture 3: Relational Algebra*), date, scheduled start time, and scheduled end time.
4. When ready to begin the lecture, click **Open Attendance**. This transitions the session status to `OPEN` and activates the dynamic QR generation service.

### 4.2 Classroom QR Projection
1. Once opened, the lecturer display displays the live, rotating QR code.
2. Click **Projector Mode** (or press the `F` shortcut). The QR code will expand to full screen with a clean white background, high contrast, and large typography suitable for auditorium projectors.
3. **Rotation Mechanics:** The QR code automatically refreshes every 25 seconds. If a student attempts to scan a photographed code from an earlier rotation after its 30-second cryptographic TTL has elapsed, the server will reject the scan.
4. The display incorporates an automated **Screen Wake Lock** preventing auditorium projector displays from sleeping during active lectures.

```
+-----------------------------------------------------------+
| CSC101 - Intro to Computing       [Projector Mode]   [X]  |
|                                                           |
|             +-----------------------+                     |
|             |  [  QR CODE DISPLAY ] |                     |
|             |   Rotating every 25s  |                     |
|             |                       |                     |
|             +-----------------------+                     |
|                                                           |
|       42 of 65 students checked in (64.6%)                |
|       Next code in 14s · Server time synchronized         |
+-----------------------------------------------------------+
```

### 4.3 Real-Time Attendance Monitoring
While projecting, the lecturer dashboard continuously polls the server every 4 seconds, displaying:
- **Live Counter:** Aggregate count of checked-in students vs. total enrolled roster.
- **Categorical Breakdown:** Counters for `Present`, `Late`, `Manual Entry`, `Excused`, and `Absent`.
- **Live Ticker:** Chronological feed of recent check-ins showing student names, registration numbers, submission timestamps, and methods (`QR` vs `MANUAL`).

### 4.4 Fair Manual Attendance Fallback
To ensure accessibility and accommodate technical difficulties (students without smartphones, dead batteries, camera optical failure, or network outages):
1. In the live session view, click **Record Manually**.
2. Search for the student by registration number or name.
3. Select the attendance status (`Present (manual entry)`, `Late`, or `Excused`).
4. Enter a mandatory justification (e.g., *"Student phone battery died; verified physical presence in row 3"*).
5. Click **Record Attendance**. The entry is immediately recorded with the lecturer's name and justification, counting toward the student's attendance.

### 4.5 Sealing the Session
1. When the lecture or attendance window concludes, click **Close Attendance**.
2. A confirmation dialog outlines the session summary (e.g. *"45 of 50 students checked in; 5 will be marked absent"*).
3. Confirming seals the session:
   - Dynamic QR generation is immediately terminated.
   - All enrolled students who failed to scan or receive manual entry are automatically recorded as `ABSENT` with method `SYSTEM`.
   - The session becomes available for review and report generation.

### 4.6 Attendance Corrections & Student Requests
- **Post-Session Corrections (`/lecturer/attendance`):** Lecturers can amend records within the 14-day institutional correction window by selecting the record and supplying a reason. Every amendment creates an immutable entry in `attendance_attendancerecordrevision`.
- **Reviewing Student Disputes (`/lecturer/corrections`):** When a student files a correction request with supporting evidence (e.g., approved medical note), the lecturer reviews the petition, adds reviewer feedback, and clicks **Approve** or **Reject**.

---

## 5. Student Manual

Students access their personal academic attendance dashboard via mobile or desktop at `/student`.

### 5.1 Scanning Classroom QR Codes & Anti-Proxy Device Locking
1. Log in to the student portal on your smartphone using your **Registration Number** (e.g. `KU0049922023`) and password.
2. Select **Scan QR** from the main menu.
3. Grant camera permissions when prompted by your browser.
4. Align your device's camera viewfinder with the QR code displayed on the lecturer's screen or projector.
5. The application detects the QR code, extracts the single-use cryptotoken, and transmits it along with the device signature to the server.
6. **Hardware Device Locking & Anti-Proxy Security:**
   - **First Check-In (Device Registration):** On your first successful check-in, the server securely binds your account to this physical smartphone.
   - **Subsequent Check-Ins:** You must continue to use your registered phone. If you attempt to log in and scan from a friend's phone or an unregistered secondary device, the server rejects the check-in with **Device Mismatch** (403 Forbidden).
   - **Anti-Coursemate Proxy Defense:** If another student attempts to use your smartphone to scan attendance for their account, the server rejects the submission with **Device In Use** (403 Forbidden). A single phone cannot be used to register multiple students.
   - **Phone Replacement Procedure:** If you lose or replace your smartphone, visit your Department Academic Administrator or University ICT Super Administrator to request a **Device Reset**. Once reset, your next scan will bind your new phone.
7. **Immediate Validation Feedback:**
   - **Green Badge (`PRESENT`):** Scan accepted within normal lecture commencement window.
   - **Yellow Badge (`LATE`):** Scan accepted after the 15-minute lateness threshold.
   - **Red Alert (`REJECTED`):** Explains specific failure cause:
     - *Token Expired:* Code rotated before camera focus; point camera at new code.
     - *Device Mismatch:* Check-in attempted from an unregistered device. Use your registered phone or ask an administrator for a device reset.
     - *Device In Use:* This phone is already bound to another student account.
     - *Not Enrolled:* You are not registered for this course; contact the academic registrar.
     - *Session Closed:* The lecturer has already closed attendance for this lecture.
     - *Already Recorded:* Your attendance for this session has already been captured.

```
       [ Student Mobile Scanner ]
+---------------------------------------+
|  Scan Classroom QR Code               |
|                                       |
|      +-------------------------+      |
|      |    [ Camera Viewport ]  |      |
|      |   Align QR in square    |      |
|      +-------------------------+      |
|                                       |
|  Status: Point camera at lecturer's   |
|          screen to record check-in    |
|                                       |
|  [ Switch Camera ]    [ Turn Flash ]  |
+---------------------------------------+
```

### 5.2 Attendance History & Course Analytics (`/student/history`)
- **Overall Attendance Percentage:** Displays student cumulative percentage across all courses.
- **Course-by-Course Rate:** Visual indicators highlight if a course attendance rate falls near or below the mandatory 75% examination eligibility threshold.
- **Detailed Log:** Inspect session-by-session records including dates, times, topics, status (`PRESENT`, `LATE`, `ABSENT`, `EXCUSED`), and capture method.

### 5.3 Submitting an Attendance Correction Request
If a student was marked absent unfairly (e.g. approved university sports representation, medical hospitalization, or verified scanner glitch):
1. Navigate to **Attendance History**.
2. Locate the specific lecture session and click **Request Correction**.
3. Select requested status (e.g. `EXCUSED` or `PRESENT`).
4. Detail the justification and cite any submitted supporting documentation (e.g. *"Hospital admission note submitted to Head of Department on 12 Nov"*).
5. Click **Submit Request**. The request enters the lecturer's review queue. The student receives an in-app notification when the request is approved or rejected.

---

## 6. Privacy & Audit Reviewer Manual

The Privacy / Audit Reviewer portal (`/audit`) provides read-only transparency into institutional operations.

### 6.1 Audit Telemetry (`/audit/logs`)
- Filter complete system logs by **Actor**, **Action Category** (`AUTH_LOGIN`, `SESSION_OPEN`, `RECORD_UPDATE`, `REPORT_EXPORT`), **Target ID**, or **IP Address**.
- Inspect complete before-and-after metadata diffs for all administrative changes.
- Verify security telemetry including blocked brute-force login attempts and session invalidations.

### 6.2 Immutable Record Revisions (`/audit/revisions`)
- Review the append-only ledger of every historical attendance alteration.
- Confirm that no attendance record was silently overwritten or erased, preserving academic integrity for university Senate examinations audits.
