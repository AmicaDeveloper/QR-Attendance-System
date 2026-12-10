export const studentDashboard = {
  generated_at: "2026-11-13T08:00:00Z", filters: {},
  attendance: { total: 4, present: 2, late: 0, manual_entry: 0, excused: 0, absent: 2, pending_review: 0, attended: 2, rate: 50, sessions: 4 },
  distribution: [{ status: "present", label: "Present", count: 2 }, { status: "absent", label: "Absent", count: 2 }],
  courses: [{ course: "c1", course_code: "CSC101", course_title: "Intro to Computing", rate: 50, threshold: 75, below_threshold: true, attended: 2, late: 0, excused: 0, absent: 2, total: 4 }],
  low_attendance_courses: ["CSC101"],
  trend: [{ week: "2026-11-02T00:00:00+03:00", total: 4, attended: 2, rate: 50 }],
  recent_activity: [{ record: "r1", course_code: "CSC101", session_title: "", session_date: "2026-11-10T08:00:00Z", status: "ABSENT", method: "SYSTEM", recorded_at: "2026-11-10T09:00:00Z" }],
  open_sessions: [], pending_correction_requests: 1,
};
export const notification = (over = {}) => ({ id: "n1", type: "ATTENDANCE_RECORDED", title: "Attendance recorded", body: "CSC101: you are marked present.", payload: {}, read: false, read_at: null, created_at: "2026-11-13T07:00:00Z", ...over });

export const adminDashboard = {
  generated_at: "2026-11-13T08:00:00Z",
  totals: { students: 150, lecturers: 20, departments: 4, programmes: 6, courses: 25, attendance_sessions: 60 },
  sessions_by_status: { SCHEDULED: 5, OPEN: 2, CLOSED: 50, CANCELLED: 3 },
  attendance: { total: 500, attended: 450, present: 430, late: 20, manual_entry: 10, excused: 10, absent: 40, pending_review: 0, rate: 90.0, sessions: 50 },
  distribution: [{ status: "present", label: "Present", count: 430 }, { status: "absent", label: "Absent", count: 40 }],
  by_department: [{ department: "d1", code: "CIT", name: "Computing and IT", total: 300, attended: 270, rate: 90.0, present: 260, late: 10, absent: 30, excused: 0 }],
  usage_trend: [{ day: "2026-11-12", check_ins: 45, manual_entries: 2, students: 40, sessions_closed: 3 }],
  pending_corrections: 2,
  recent_activity: [{ at: "2026-11-13T09:00:00Z", actor: "lecturer@example.com", action: "ATTENDANCE_CHECK_IN", target_type: "session", outcome: "SUCCESS" }],
};

export const academicDashboard = {
  generated_at: "2026-11-13T08:00:00Z",
  attendance: { total: 300, attended: 270, present: 260, late: 10, manual_entry: 5, excused: 5, absent: 25, pending_review: 0, rate: 90.0, sessions: 30 },
  distribution: [{ status: "present", label: "Present", count: 260 }, { status: "absent", label: "Absent", count: 25 }],
  departments: [{ id: "d1", code: "CIT", name: "Computing and IT", students: 100, lecturers: 12, programmes: 3, courses: 15, attendance: { rate: 90.0, attended: 270, total: 300 } }],
  courses: [{ course: "c1", code: "BIT1101", title: "Information Technology", enrolled: 45, sessions: 8, rate: 92.5, threshold: 75, below_threshold: false }],
  lecturers: [{ lecturer: "l1", staff_id: "STF-001", name: "Dr. Jane Doe", sessions: 12, closed: 11, open: 1, cancelled: 0, last_session: "2026-11-13T10:00:00Z", average_attendance_rate: 91.0 }],
  exceptions: { pending_corrections: 1, oldest_pending_correction: "2026-11-12T14:00:00Z", records_pending_review: 0, manual_entries: 5, rejected_check_ins: {} },
  follow_up: { min_sessions: 3, total: 1, students: [{ student: "s1", registration_number: "2026/U/001", name: "John Doe", programme: "BSCS", course_code: "BIT1101", rate: 50.0, threshold: 75, attended: 2, total: 4, absent: 2 }] },
};

export const auditDashboard = {
  days: 30,
  events: 1250,
  by_outcome: { SUCCESS: 1180, FAILURE: 45, DENIED: 25 },
  security: { failed_logins: 12, denied_logins: 3, accounts_locked: 1, password_resets_completed: 8, rejected_check_ins: 15 },
  sensitive_activity: { report_exports: 14, report_downloads: 22, role_changes: 4, manual_entries: 9, attendance_corrections: 6, user_changes: 5 },
  top_actions: [{ action: "ATTENDANCE_CHECK_IN", count: 850 }, { action: "LOGIN", count: 210 }],
  trend: [{ day: "2026-11-12", total: 45, failures: 2 }],
  top_actors: [{ actor: "admin@example.com", count: 48 }],
};
