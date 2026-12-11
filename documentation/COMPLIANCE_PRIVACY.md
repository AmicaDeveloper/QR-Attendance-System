# Regulatory Compliance, Data Privacy & Accessibility Framework
## Proposed QR-Code University Attendance Management System — Kampala University (Uganda)

> [!IMPORTANT]
> **Institutional Notice:**
> This document sets out the legal compliance, data privacy governance, ethical surveillance boundaries, and accessibility accommodations designed for the proposed Kampala University Attendance Management System. Before operational deployment across campuses, this framework must be reviewed and formally ratified by the Kampala University Legal Counsel, Data Protection Officer (DPO), and the University Senate.

---

## 1. Statutory Alignment: Uganda Data Protection and Privacy Act, 2019 (DPPA 2019)

The system architecture is engineered to uphold the principles articulated in the **Uganda Data Protection and Privacy Act, 2019** and the **Data Protection and Privacy Regulations, 2021**.

### 1.1 Institutional Role & Lawful Basis for Processing
- **Data Controller:** Kampala University (acting through the Academic Registrar and ICT Directorate).
- **Data Subjects:** Registered undergraduate and postgraduate students, academic staff (lecturers), and academic administrators.
- **Lawful Basis (Section 7, DPPA 2019):** Processing of attendance data is necessary for the **performance of the educational contract** between Kampala University and the enrolled student (enforcing degree completion requirements and exam qualification criteria) and in fulfillment of institutional obligations under the **Universities and Other Tertiary Institutions Act, 2001**.

### 1.2 The Seven Core Principles of Data Protection

| DPPA Principle | Architectural Implementation | Verification |
|---|---|---|
| **1. Accountability** | Centralized, immutable audit ledger (`audit_logs_auditevent`) capturing every login, record modification, and data export with actor identity, timestamp, and IP address. | Protected by database-level append-only triggers. |
| **2. Lawfulness & Fairness** | Attendance data is collected transparently during scheduled class hours. Students receive instant onscreen confirmation of their check-in record. | Clear student dashboard displays complete personal attendance history. |
| **3. Purpose Limitation** | Attendance records are collected strictly for academic tracking, course progression, and examination eligibility. They are never repurposed for commercial advertising or third-party marketing. | Enforced by strict database table design and role-based access control. |
| **4. Data Minimisation** | The dynamic QR engine does **not** collect GPS coordinates, device IMEI numbers, phone numbers from the scanner, or biometric facial scans. Only the cryptographic token, session ID, and student authenticated user ID are processed. | Zero invasive telemetry collected in check-in payloads. |
| **5. Accuracy & Rectification** | Formal 14-day dispute resolution mechanism (`attendance_attendancecorrectionrequest`) enabling students to challenge inaccurate records (e.g., scanner glitch or approved medical leave). | Every correction records original status, new status, reviewer note, and actor in an immutable revision log. |
| **6. Storage Limitation** | Automated background maintenance (`purge_expired_exports` and `purge_old_records`) disposes of temporary export files and enforces approved retention settings. | Supabase Cron invokes protected Django endpoints on Vercel. Configure durable private storage for generated/imported files before production use; Vercel's function filesystem is ephemeral. |
| **7. Integrity & Confidentiality** | Argon2/PBKDF2 password hashing, short-lived JWT access tokens, HTTPS-only transport, strict CSP, and Role-Based Access Control preventing unauthorized access. | Automated pen-test test suite and IDOR prevention tests. |

---

## 2. Ethical Surveillance Limits & Proportionality

### 2.1 What Dynamic QR Codes Prove (and What They Do Not)
A fundamental tenet of this system is ethical realism regarding technological capabilities:

> [!CAUTION]
> **Ethical & Practical Disclaimer:**
> A successful QR scan confirms that an authenticated student user account submitted a valid single-use cryptographic token during the designated classroom session window.
>
> A dynamic QR scan **does not** provide absolute, indisputable biometric proof of physical presence, nor does it guarantee that the registered student was physically in the lecture room. For example, a student could conceivably share account credentials or capture a high-speed video stream of the lecturer's projector to proxy-scan.

### 2.2 Rejection of Invasive Surveillance Technologies
In adherence to the proportionality requirements of the Uganda DPPA 2019 and constitutional privacy rights (Article 27, Constitution of the Republic of Uganda):
1. **No Compulsory GPS Geofencing:** Continuous location tracking is disproportionate, battery-intensive, and unreliable inside concrete lecture halls (Ggaba Main Campus, Kansanga, etc.).
2. **No Biometric Surveillance:** Facial recognition or fingerprint matching introduces severe privacy risks, biometric database theft liabilities, and potential racial bias in optical recognition.
3. **No Hardware/Device Profiling:** The system does not harvest MAC addresses, SIM identifiers, or telephone serial numbers.

Attendance integrity is maintained through **dynamic cryptographic token rotation** (25s refresh, 30s TTL), **live lecturer monitoring counters**, and **spot checks**, rather than invasive spyware.

---

## 3. Inclusion & Accessibility: Uganda Persons with Disabilities Act, 2020

The system fulfills the mandate of the **Uganda Persons with Disabilities Act, 2020** ensuring equal access to higher education for students with disabilities and diverse socio-economic backgrounds.

### 3.1 The "No Phone Left Behind" Manual Fallback Policy
Under no circumstances may a student be penalized or marked absent due to lack of a smartphone or technological failure:
- **Fair Manual Attendance Capture:** Lecturers have a built-in, 1-click **Record Manually** option during every live class session.
- **Supported Use Cases:**
  - Students without compatible smartphones.
  - Optical camera hardware failure or cracked lenses.
  - Depleted smartphone batteries.
  - Mobile network congestion or campus Wi-Fi dropouts.
  - Students with motor or visual impairments who cannot align a smartphone camera.
- **Accountability:** Every manual entry requires a documented reason (e.g. *"Student phone dead, confirmed physical presence"*) and records the lecturer's identity, ensuring parity with automated scans.

### 3.2 Visual & Screen Reader Accessibility Standards
The user interface is engineered in **Pure CSS** without bloated utility frameworks, adhering to **WCAG 2.1 AA** accessibility standards:
- **Color Contrast:** All text tokens meet minimum 4.5:1 contrast ratios for normal text and 7:1 for headers.
- **Projector Mode Optimization:** The live QR projector display features a high-contrast black-on-white layout with large typography (minimum 24px) legible from the back of large lecture auditoriums.
- **Screen Reader Support:** All interactive elements feature descriptive `aria-label`, `role="combobox"`, `role="dialog"`, and `role="alert"` attributes.
- **Keyboard Navigability:** Full keyboard navigation support (Escape dismisses modals, Tab traverses interactive fields).

---

## 4. Institutional Data Retention & Disposal Schedule

In compliance with academic governance standards and the Uganda National Records and Archives Act:

| Record Category | Retention Period | Disposal / Archival Protocol |
|---|---|---|
| **Active Session Tokens (`qr_sessions_qrtoken`)** | 60 seconds post-expiry | Automatically discarded in-memory / truncated |
| **Temporary Reports (`reports_reportexport`)** | 24 Hours | Hard-deleted via hourly cron task `purge_expired_exports` |
| **Active Attendance Records (`attendance_attendancerecord`)** | Duration of Academic Year (365 days) | Maintained in live database for exam sitting checks |
| **Archival Attendance Records & Revisions** | 7 Years post-graduation | Cold-stored in encrypted institutional archive for Senate grade audits |
| **System Security & Audit Logs (`audit_logs_auditevent`)** | 3 Years | Maintained for forensic audits, accessible only to Audit Reviewers |

---

## 5. Security Incident Response & Breach Protocol

Under Section 23 of the Uganda Data Protection and Privacy Act 2019, data controllers must report significant data breaches to the **Personal Data Protection Office (PDPO)** within 72 hours.

### Breach Response Procedure
1. **Detection & Triage:** Any anomalous activity (e.g. repeated brute-force attacks across accounts, unauthorized export attempts) is flagged via the Audit Reviewer portal.
2. **Containment:**
   - Immediate administrative account lock (`is_locked = TRUE`).
   - Invalidation of active JWT refresh tokens.
   - Immediate revocation of active QR cryptotokens (`revoked_at = NOW()`).
3. **Forensic Audit:** Extract immutable audit logs from `audit_logs_auditevent` covering the affected actor or IP range.
4. **Institutional & Regulatory Notification:** If personal data is compromised, notify the Kampala University ICT Steering Committee and file the mandatory notification with the Uganda PDPO within 72 hours.
