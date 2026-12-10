"""One builder per report. Every builder receives the requesting user and applies role scoping itself,
so a report can never contain data the caller could not read through the normal APIs."""
import uuid
from dataclasses import dataclass
from datetime import timedelta

from django.db.models import Count, Q
from django.utils import timezone
from rest_framework.exceptions import NotFound, ValidationError

from apps.accounts.models import RoleCode as R
from apps.accounts.permissions import department_scope, role_codes
from apps.analytics import filters as fl
from apps.analytics.services import closed_records, grouped, low_attendance, summarise
from apps.attendance import stats
from apps.attendance.models import AttendanceCorrectionRequest, AttendanceRecord, AttendanceRecordRevision, AttendanceStatus as S
from apps.attendance.scoping import assigned_course_ids, can_manage_course, scope_records
from apps.audit_logs.models import AuditEvent
from apps.academics.models import AcademicYear
from apps.courses.models import Course, CourseAssignment
from apps.departments.models import Department
from apps.enrolments.models import CourseEnrolment
from apps.programmes.models import Programme
from apps.qr_sessions.models import AttendanceSession
from apps.qr_sessions.rules import RuleResolver, resolve_rule
from apps.students.models import StudentProfile

from .base import (COUNT_HEADS, DEFINITION_NOTES, DETAIL_LIMIT, METHOD_LABEL, STATUS_LABEL, Report, Table, count_cells, fdate, fdatetime, pct,
                   period_text, summary_rows)

STAFF = {R.SUPER_ADMIN, R.ACADEMIC_ADMIN, R.LECTURER}
ADMINS = {R.SUPER_ADMIN, R.ACADEMIC_ADMIN}
COMMON_PARAMS = {"date_from", "date_to", "course", "semester", "department", "programme"}


# ---------------------------------------------------------------- parameter helpers
def uuid_param(params, name, required=False):
    raw = params.get(name)
    if not raw:
        if required:
            raise ValidationError({name: "This parameter is required."})
        return None
    try:
        return uuid.UUID(str(raw))
    except ValueError:
        raise ValidationError({name: "Must be a valid id."})


def int_param(params, name, default, lo=1, hi=1000):
    raw = params.get(name)
    if raw in (None, ""):
        return default
    try:
        return max(lo, min(hi, int(raw)))
    except ValueError:
        raise ValidationError({name: "Must be a whole number."})


def flag(params, name):
    return str(params.get(name, "")).lower() in ("1", "true", "yes")


def capped(rows):
    """(rows, note) limited to DETAIL_LIMIT with a visible truncation note."""
    if len(rows) > DETAIL_LIMIT:
        return rows[:DETAIL_LIMIT], f"Showing the first {DETAIL_LIMIT} rows. Narrow the filters for a complete listing."
    return rows, ""


def record_rows(qs, show_student=True):
    qs = qs.select_related("course", "session", "student__user").order_by("session__scheduled_start", "student__registration_number")[: DETAIL_LIMIT + 1]
    rows = []
    for r in qs:
        row = [fdate(r.session.scheduled_start), r.course.code, r.session.title or "—"]
        if show_student:
            row += [r.student.registration_number, r.student.user.full_name]
        row += [STATUS_LABEL[r.status], METHOD_LABEL[r.method], fdatetime(r.recorded_at)]
        rows.append(row)
    return capped(rows)


def record_columns(show_student=True):
    return ["Session date", "Course", "Session"] + (["Reg. no.", "Student"] if show_student else []) + ["Status", "Method", "Recorded at"]


def student_visible(user, student):
    codes = role_codes(user)
    if R.SUPER_ADMIN in codes:
        return True
    if R.STUDENT in codes and student.user_id == user.pk:
        return True
    if R.ACADEMIC_ADMIN in codes and student.department_id in (department_scope(user) or set()):
        return True
    if R.LECTURER in codes:
        return CourseEnrolment.objects.filter(student=student, course_id__in=assigned_course_ids(user)).exists()
    return False


def sessions_visible(user):
    codes = role_codes(user)
    qs = AttendanceSession.objects.select_related("course", "lecturer__user")
    if R.SUPER_ADMIN in codes:
        return qs
    q = Q(pk__in=[])
    if R.ACADEMIC_ADMIN in codes:
        q |= Q(course__department_id__in=department_scope(user))
    if R.LECTURER in codes:
        q |= Q(course_id__in=assigned_course_ids(user))
    return qs.filter(q)


def by_course_table(records, title="Attendance by course"):
    rows = sorted(grouped(records, {"course": "course_id", "code": "course__code", "title": "course__title"}), key=lambda r: r["code"])
    return Table(title, ["Code", "Course"] + COUNT_HEADS, [[r["code"], r["title"], *count_cells(r)] for r in rows])


def follow_up_table(records, min_sessions=3):
    rows, total = low_attendance(records, min_sessions)
    return Table(f"Students below the attendance threshold (at least {min_sessions} sessions)",
                 ["Reg. no.", "Student", "Course", "Sessions", "Attended", "Rate", "Threshold"],
                 [[r["registration_number"], r["name"], r["course_code"], r["total"], r["attended"], pct(r["rate"]), f"{r['threshold']}%"] for r in rows],
                 note=f"{total} student-course pairs matched." if total > len(rows) else "")


# ---------------------------------------------------------------- 1. student
def student_report(user, params):
    flt = fl.parse_params(params)
    if R.STUDENT in role_codes(user) and not (role_codes(user) & STAFF):
        student = getattr(user, "student_profile", None)
        if student is None:
            raise ValidationError({"detail": "No student profile is linked to this account."})
        requested = uuid_param(params, "student")
        if requested and requested != student.pk:
            raise NotFound("Student not found.")
    else:
        student = StudentProfile.objects.select_related("user", "programme", "department").filter(pk=uuid_param(params, "student", required=True)).first()
        if student is None or not student_visible(user, student):
            raise NotFound("Student not found.")
    student = StudentProfile.objects.select_related("user", "programme", "department").get(pk=student.pk)
    records = closed_records(user, flt).filter(student=student)
    qs, note = record_rows(records, show_student=False)
    return Report(
        "students", "Student Attendance Report", period_text(flt),
        info=[("Student", student.user.full_name), ("Registration number", student.registration_number), ("Programme", student.programme.name),
              ("Department", student.department.name), ("Year of study", student.year_of_study)],
        summary=summary_rows(summarise(records)),
        tables=[by_course_table(records), Table("Attendance records", record_columns(False), qs, note)],
        notes=DEFINITION_NOTES + ([] if R.STUDENT in role_codes(user) and not (role_codes(user) & STAFF) else ["Records are limited to the courses and departments you are authorised to view."]),
        signatures=["Registrar / Academic Office"])


# ---------------------------------------------------------------- 2. course
def course_report(user, params):
    flt = fl.parse_params(params)
    course = Course.objects.select_related("department", "programme", "semester__academic_year").filter(pk=uuid_param(params, "course", required=True)).first()
    if course is None or not can_manage_course(user, course):
        raise NotFound("Course not found.")
    records = closed_records(user, flt).filter(course=course)
    threshold = resolve_rule(course).low_attendance_threshold
    sessions = sorted(grouped(records, {"session": "session_id", "title": "session__title", "date": "session__scheduled_start"}), key=lambda r: r["date"])
    students = sorted(grouped(records, {"student": "student_id", "reg": "student__registration_number", "name": "student__user__full_name"}), key=lambda r: r["reg"])
    lecturers = ", ".join(a.lecturer.user.full_name for a in CourseAssignment.objects.filter(course=course, ended_at__isnull=True).select_related("lecturer__user")) or "—"
    tables = [
        Table("Attendance by session", ["Date", "Session"] + COUNT_HEADS, [[fdate(r["date"]), r["title"] or "—", *count_cells(r)] for r in sessions]),
        Table(f"Attendance by student (threshold {threshold}%)", ["Reg. no.", "Student"] + COUNT_HEADS + ["Below threshold"],
              [[r["reg"], r["name"], *count_cells(r), "Yes" if r["rate"] is not None and r["rate"] < threshold else "No"] for r in students]),
    ]
    if flag(params, "detail"):
        rows, note = record_rows(records)
        tables.append(Table("Attendance records", record_columns(), rows, note))
    return Report("courses", "Course Attendance Report", period_text(flt),
                  info=[("Course", f"{course.code} — {course.title}"), ("Department", course.department.name), ("Programme", course.programme.name),
                        ("Semester", str(course.semester)), ("Lecturer(s)", lecturers),
                        ("Enrolled students", CourseEnrolment.objects.filter(course=course, status="ACTIVE").count())],
                  summary=summary_rows(summarise(records)), tables=tables, notes=DEFINITION_NOTES,
                  signatures=["Lecturer / Course Coordinator", "Head of Department"])


# ---------------------------------------------------------------- 3. session / lecturer sessions
def session_report(user, params):
    flt = fl.parse_params(params)
    session_id = uuid_param(params, "session")
    if session_id:
        session = sessions_visible(user).filter(pk=session_id).select_related("course__department", "course__semester").first()
        if session is None or not can_manage_course(user, session.course):
            raise NotFound("Session not found.")
        recs = {r.student_id: r for r in AttendanceRecord.objects.filter(session=session).select_related("student__user")}
        enrolled = list(StudentProfile.objects.filter(enrolments__course=session.course, enrolments__status="ACTIVE").select_related("user"))
        roster = {s.pk: s for s in enrolled} | {sid: r.student for sid, r in recs.items()}
        rows = []
        for sid, st in sorted(roster.items(), key=lambda kv: kv[1].registration_number):
            r = recs.get(sid)
            rows.append([st.registration_number, st.user.full_name, STATUS_LABEL[r.status] if r else STATUS_LABEL["NO_RECORD"],
                         METHOD_LABEL[r.method] if r else "—", fdatetime(r.recorded_at) if r else "—", (r.reason if r and r.method == "MANUAL" else "")])
        counts = {k: 0 for k in ("present", "late", "manual_entry", "excused", "absent", "pending_review")}
        for r in recs.values():
            counts[r.status.lower()] += 1
        total = len(roster) if session.status == "OPEN" else len(recs)
        counts["absent"] += max(len(roster) - len(recs), 0) if session.status == "OPEN" else 0
        s = {**counts, "total": total, "sessions": 1}
        stats.finish(s)
        notes = list(DEFINITION_NOTES)
        if session.status == "OPEN":
            notes.append("This session is still open: students without a record are shown as 'No record yet' and counted as absent for now.")
        return Report("sessions", "Session Attendance Report", fdate(session.scheduled_start),
                      info=[("Course", f"{session.course.code} — {session.course.title}"), ("Session", session.title or "—"),
                            ("Scheduled", f"{fdatetime(session.scheduled_start)} – {fdatetime(session.scheduled_end)}"), ("Lecturer", session.lecturer.user.full_name),
                            ("Status", session.get_status_display()), ("Opened", fdatetime(session.opened_at)), ("Closed", fdatetime(session.closed_at))],
                      summary=summary_rows(s), tables=[Table("Student attendance", ["Reg. no.", "Student", "Status", "Method", "Recorded at", "Reason (manual entries)"], rows)],
                      notes=notes, signatures=["Lecturer"])
    # lecturer mode: all sessions of one lecturer in a period
    from apps.lecturers.models import LecturerProfile

    lec_id = uuid_param(params, "lecturer")
    if lec_id is None and R.LECTURER in role_codes(user):
        lecturer = getattr(user, "lecturer_profile", None)
    else:
        lecturer = LecturerProfile.objects.select_related("user", "department").filter(pk=lec_id).first() if lec_id else None
    if lecturer is None:
        raise ValidationError({"detail": "Provide a session or a lecturer."})
    sessions = sessions_visible(user).filter(lecturer=lecturer).filter(flt.for_sessions())
    if not sessions.exists() and R.LECTURER in role_codes(user) and not (role_codes(user) & ADMINS) and lecturer.user_id != user.pk:
        raise NotFound("Lecturer not found.")
    enrolled = dict(CourseEnrolment.objects.filter(course__in=sessions.values("course"), status="ACTIVE").values_list("course_id").annotate(n=Count("pk")))
    annotated = sessions.annotate(attended=Count("records", filter=Q(records__status__in=stats.ATTENDED)), excused=Count("records", filter=Q(records__status=S.EXCUSED)),
                                  pending=Count("records", filter=Q(records__status=S.PENDING_REVIEW)), n=Count("records")).order_by("scheduled_start")
    rows, totals = [], {"attended": 0, "denominator": 0}
    for s in annotated:
        total = max(s.n, enrolled.get(s.course_id, 0)) if s.status == "OPEN" else s.n
        rate = stats.rate(s.attended, s.excused, s.pending, total)
        rows.append([fdate(s.scheduled_start), s.course.code, s.title or "—", s.get_status_display(), enrolled.get(s.course_id, 0), s.attended, pct(rate)])
        if s.status == "CLOSED":
            totals["attended"] += s.attended
            totals["denominator"] += total - s.excused - s.pending
    closed = [r for r in rows if r[3] == "Closed"]
    avg = pct(round(100 * totals["attended"] / totals["denominator"], 1)) if totals["denominator"] > 0 else "—"
    capped_rows, note = capped(rows)
    return Report("sessions", "Lecturer Session Report", period_text(flt),
                  info=[("Lecturer", lecturer.user.full_name), ("Staff ID", lecturer.staff_id), ("Department", lecturer.department.name)],
                  summary=[("Sessions in period", len(rows)), ("Closed sessions", len(closed)), ("Average attendance (closed sessions)", avg)],
                  tables=[Table("Sessions", ["Date", "Course", "Session", "Status", "Enrolled", "Attended", "Attendance %"], capped_rows, note)],
                  notes=DEFINITION_NOTES, signatures=["Lecturer", "Head of Department"])


# ---------------------------------------------------------------- 4. department
def department_report(user, params):
    flt = fl.parse_params(params)
    dept = Department.objects.filter(pk=uuid_param(params, "department", required=True)).first()
    scope = department_scope(user)
    if dept is None or (scope is not None and dept.pk not in scope):
        raise NotFound("Department not found.")
    records = closed_records(user, flt).filter(course__department=dept)
    programmes = sorted(grouped(records, {"code": "student__programme__code", "name": "student__programme__name"}), key=lambda r: r["code"])
    return Report("departments", "Department Attendance Report", period_text(flt),
                  info=[("Department", f"{dept.code} — {dept.name}"), ("Active students", StudentProfile.objects.filter(department=dept, user__is_active=True).count()),
                        ("Active lecturers", dept.lecturers.filter(user__is_active=True).count()), ("Active courses", Course.objects.filter(department=dept, is_active=True).count())],
                  summary=summary_rows(summarise(records)),
                  tables=[Table("Attendance by programme (students' programme)", ["Code", "Programme"] + COUNT_HEADS, [[r["code"], r["name"], *count_cells(r)] for r in programmes]),
                          by_course_table(records), follow_up_table(records, int_param(params, "min_sessions", 3, 1, 50))],
                  notes=DEFINITION_NOTES, signatures=["Head of Department", "Academic Registrar"])


# ---------------------------------------------------------------- 5. programme
def programme_report(user, params):
    flt = fl.parse_params(params)
    prog = Programme.objects.select_related("department").filter(pk=uuid_param(params, "programme", required=True)).first()
    scope = department_scope(user)
    if prog is None or (scope is not None and prog.department_id not in scope):
        raise NotFound("Programme not found.")
    records = closed_records(user, flt).filter(student__programme=prog)
    years = sorted(grouped(records, {"year": "student__year_of_study"}), key=lambda r: r["year"])
    return Report("programmes", "Programme Attendance Report", period_text(flt),
                  info=[("Programme", f"{prog.code} — {prog.name}"), ("Department", prog.department.name), ("Level", prog.get_qualification_level_display()),
                        ("Duration (years)", prog.duration_years), ("Active students", StudentProfile.objects.filter(programme=prog, user__is_active=True).count())],
                  summary=summary_rows(summarise(records)),
                  tables=[Table("Attendance by year of study", ["Year"] + COUNT_HEADS, [[f"Year {r['year']}", *count_cells(r)] for r in years]),
                          by_course_table(records), follow_up_table(records, int_param(params, "min_sessions", 3, 1, 50))],
                  notes=DEFINITION_NOTES, signatures=["Programme Coordinator", "Head of Department"])


# ---------------------------------------------------------------- 6. semester and 7. academic year
def semester_report(user, params):
    from apps.academics.models import Semester

    flt = fl.parse_params(params)
    sem = Semester.objects.select_related("academic_year").filter(pk=uuid_param(params, "semester", required=True)).first()
    if sem is None:
        raise NotFound("Semester not found.")
    records = closed_records(user, flt).filter(course__semester=sem)
    depts = sorted(grouped(records, {"code": "course__department__code", "name": "course__department__name"}), key=lambda r: r["code"])
    return Report("semesters", "Semester Attendance Summary", period_text(flt, str(sem)),
                  info=[("Semester", str(sem)), ("Dates", f"{sem.start_date:%d %b %Y} – {sem.end_date:%d %b %Y}")],
                  summary=summary_rows(summarise(records)),
                  tables=[Table("Attendance by department", ["Code", "Department"] + COUNT_HEADS, [[r["code"], r["name"], *count_cells(r)] for r in depts]), by_course_table(records)],
                  notes=DEFINITION_NOTES + ["Figures are limited to the departments you are authorised to view."], signatures=["Academic Registrar", "Deputy Vice-Chancellor (Academic Affairs)"])


def academic_year_report(user, params):
    flt = fl.parse_params(params)
    year = AcademicYear.objects.filter(pk=uuid_param(params, "academic_year", required=True)).first()
    if year is None:
        raise NotFound("Academic year not found.")
    records = closed_records(user, flt).filter(course__semester__academic_year=year)
    sems = sorted(grouped(records, {"number": "course__semester__number"}), key=lambda r: r["number"])
    depts = sorted(grouped(records, {"code": "course__department__code", "name": "course__department__name"}), key=lambda r: r["code"])
    return Report("academic-years", "Academic Year Attendance Report", period_text(flt, year.label),
                  info=[("Academic year", year.label), ("Dates", f"{year.start_date:%d %b %Y} – {year.end_date:%d %b %Y}")],
                  summary=summary_rows(summarise(records)),
                  tables=[Table("Attendance by semester", ["Semester"] + COUNT_HEADS, [[f"Semester {r['number']}", *count_cells(r)] for r in sems]),
                          Table("Attendance by department", ["Code", "Department"] + COUNT_HEADS, [[r["code"], r["name"], *count_cells(r)] for r in depts])],
                  notes=DEFINITION_NOTES + ["Figures are limited to the departments you are authorised to view."], signatures=["Academic Registrar", "Deputy Vice-Chancellor (Academic Affairs)"])


# ---------------------------------------------------------------- 8. absenteeism / 9. late
def _student_course_rows(records, key, minimum):
    rows = grouped(records, {"reg": "student__registration_number", "name": "student__user__full_name", "programme": "student__programme__code",
                             "course": "course__code"})
    rows = [r for r in rows if r[key] >= minimum]
    rows.sort(key=lambda r: (-r[key], r["reg"], r["course"]))
    return rows


def absenteeism_report(user, params):
    flt = fl.parse_params(params)
    minimum = int_param(params, "min_absences", 3, 1, 200)
    records = closed_records(user, flt)
    rows = _student_course_rows(records, "absent", minimum)
    capped_rows, note = capped([[r["reg"], r["name"], r["programme"], r["course"], r["total"], r["absent"], r["excused"], r["attended"], pct(r["rate"])] for r in rows])
    return Report("absenteeism", "Absenteeism Report", period_text(flt, f"students with at least {minimum} absences in a course"),
                  info=[("Minimum absences", minimum)],
                  summary=[("Student-course pairs listed", len(rows)), ("Distinct students", len({r["reg"] for r in rows})), ("Total absences listed", sum(r["absent"] for r in rows))],
                  tables=[Table("Students by absences", ["Reg. no.", "Student", "Programme", "Course", "Sessions", "Absent", "Excused", "Attended", "Rate"], capped_rows, note)],
                  notes=DEFINITION_NOTES + ["Records are limited to the courses and departments you are authorised to view."], signatures=["Head of Department"])


def late_report(user, params):
    flt = fl.parse_params(params)
    minimum = int_param(params, "min_late", 1, 1, 200)
    records = closed_records(user, flt)
    rows = _student_course_rows(records, "late", minimum)
    summary_rows_ = [[r["reg"], r["name"], r["programme"], r["course"], r["total"], r["late"], pct(r["rate"])] for r in rows]
    late = records.filter(status=S.LATE).select_related("course", "session", "student__user").order_by("session__scheduled_start", "student__registration_number")[: DETAIL_LIMIT + 1]
    detail = []
    for r in late:
        mins = max(int((r.recorded_at - r.session.scheduled_start).total_seconds() // 60), 0) if r.method == "QR" else None
        detail.append([fdate(r.session.scheduled_start), r.course.code, r.student.registration_number, r.student.user.full_name, fdatetime(r.recorded_at),
                       mins if mins is not None else "—", METHOD_LABEL[r.method]])
    detail, note = capped(detail)
    s_rows, s_note = capped(summary_rows_)
    return Report("late", "Late Attendance Report", period_text(flt, f"students with at least {minimum} late arrival(s) in a course"),
                  info=[("Minimum late arrivals", minimum)],
                  summary=[("Student-course pairs listed", len(rows)), ("Late arrivals listed", sum(r["late"] for r in rows))],
                  tables=[Table("Late arrivals by student", ["Reg. no.", "Student", "Programme", "Course", "Sessions", "Late", "Rate"], s_rows, s_note),
                          Table("Late arrival records", ["Session date", "Course", "Reg. no.", "Student", "Recorded at", "Minutes after scheduled start", "Method"], detail, note)],
                  notes=DEFINITION_NOTES + ["Minutes after the scheduled start are shown for QR check-ins only."], signatures=["Head of Department"])


# ---------------------------------------------------------------- 10. corrections and exceptions
def corrections_report(user, params):
    flt = fl.parse_params(params)

    def when(field):
        q = Q()
        for bound in (flt.date_from, flt.date_to):
            if bound:
                q &= Q(**{f"{field}__{bound[1]}": bound[0]})
        return q

    def where(prefix):
        q = Q()
        if flt.course:
            q &= Q(**{f"{prefix}course_id": flt.course})
        if flt.semester:
            q &= Q(**{f"{prefix}course__semester_id": flt.semester})
        if flt.department:
            q &= Q(**{f"{prefix}course__department_id": flt.department})
        return q

    reqs = scope_records(AttendanceCorrectionRequest.objects.filter(when("created_at"), where("record__")), user, prefix="record__")
    manual = scope_records(AttendanceRecord.objects.filter(method="MANUAL").filter(when("recorded_at"), where("")), user)
    revisions = AttendanceRecordRevision.objects.filter(when("created_at"), where("record__"), record__in=scope_records(AttendanceRecord.objects.all(), user))
    by_status = dict(reqs.values_list("status").annotate(n=Count("pk")))
    req_rows = [[fdate(r.created_at), r.record.course.code, r.record.student.registration_number, r.record.student.user.full_name, fdate(r.record.session.scheduled_start),
                 STATUS_LABEL[r.requested_status], r.get_status_display(), r.reviewed_by.full_name if r.reviewed_by else "—", fdate(r.reviewed_at), r.review_note or "—"]
                for r in reqs.select_related("record__course", "record__student__user", "record__session", "reviewed_by").order_by("created_at")[: DETAIL_LIMIT + 1]]
    man_rows = [[fdatetime(r.recorded_at), r.course.code, r.student.registration_number, r.student.user.full_name, STATUS_LABEL[r.status], r.operator.full_name if r.operator else "—", r.reason]
                for r in manual.select_related("course", "student__user", "operator").order_by("recorded_at")[: DETAIL_LIMIT + 1]]
    rev_rows = [[fdatetime(v.created_at), v.record.course.code, v.record.student.registration_number, STATUS_LABEL[v.previous_status], STATUS_LABEL[v.new_status], v.actor.full_name, v.reason]
                for v in revisions.select_related("record__course", "record__student", "actor").order_by("created_at")[: DETAIL_LIMIT + 1]]
    (req_rows, n1), (man_rows, n2), (rev_rows, n3) = capped(req_rows), capped(man_rows), capped(rev_rows)
    return Report("corrections", "Attendance Corrections and Exceptions Report", period_text(flt, "dates refer to when each event happened"),
                  summary=[("Correction requests", sum(by_status.values())), ("Pending", by_status.get("PENDING", 0)), ("Approved", by_status.get("APPROVED", 0)),
                           ("Rejected", by_status.get("REJECTED", 0)), ("Withdrawn", by_status.get("WITHDRAWN", 0)), ("Manual entries", len(man_rows)),
                           ("Status changes recorded", len(rev_rows))],
                  tables=[Table("Correction requests", ["Requested", "Course", "Reg. no.", "Student", "Session date", "Requested status", "Outcome", "Reviewed by", "Reviewed", "Review note"], req_rows, n1),
                          Table("Manual attendance entries", ["Recorded", "Course", "Reg. no.", "Student", "Status", "Entered by", "Reason"], man_rows, n2),
                          Table("Status change history", ["Changed", "Course", "Reg. no.", "From", "To", "Changed by", "Reason"], rev_rows, n3)],
                  notes=["Every change is kept as an immutable revision; original values are never overwritten.", "Records are limited to the courses and departments you are authorised to view."],
                  signatures=["Head of Department", "Academic Registrar"])


# ---------------------------------------------------------------- 11. administrative audit
def audit_report(user, params):
    flt = fl.parse_params(params)
    qs = AuditEvent.objects.all()
    for bound in (flt.date_from, flt.date_to):
        if bound:
            qs = qs.filter(**{f"created_at__{bound[1]}": bound[0]})
    if params.get("action"):
        qs = qs.filter(action=str(params["action"])[:60])
    if params.get("outcome"):
        if params["outcome"] not in AuditEvent.Outcome.values:
            raise ValidationError({"outcome": f"Use one of: {', '.join(AuditEvent.Outcome.values)}."})
        qs = qs.filter(outcome=params["outcome"])
    if params.get("actor"):
        qs = qs.filter(actor_label__icontains=str(params["actor"])[:100])
    by_outcome = dict(qs.values_list("outcome").annotate(n=Count("pk")))
    top = qs.values_list("action").annotate(n=Count("pk")).order_by("-n")[:10]
    rows = [[fdatetime(e.created_at), e.actor_label or "system", e.action, f"{e.target_type} {e.target_id[:8]}".strip(), e.outcome]
            for e in qs.order_by("-created_at")[: DETAIL_LIMIT + 1]]
    rows, note = capped(rows)
    return Report("audit", "Administrative Audit Report", period_text(flt),
                  summary=[("Events matched", qs.count()), ("Successful", by_outcome.get("SUCCESS", 0)), ("Failed", by_outcome.get("FAILURE", 0)), ("Denied", by_outcome.get("DENIED", 0))],
                  tables=[Table("Most frequent actions", ["Action", "Events"], [[a, n] for a, n in top]),
                          Table("Audit events (newest first)", ["Time", "Actor", "Action", "Target", "Outcome"], rows, note)],
                  notes=["Audit events are append-only. IP addresses and event metadata are not included in this report."], signatures=["Privacy / Audit Reviewer", "Data Protection Officer"])


# ---------------------------------------------------------------- registry
@dataclass(frozen=True)
class Spec:
    title: str
    description: str
    roles: frozenset
    params: tuple
    build: callable


REPORTS = {
    "students": Spec("Student attendance report", "Attendance of one student across courses, with every record.", frozenset({R.STUDENT, *STAFF}), ("student",), student_report),
    "courses": Spec("Course attendance report", "Attendance for one course by session and by student.", frozenset(STAFF), ("detail",), course_report),
    "sessions": Spec("Session / lecturer report", "One session's roster, or all sessions of a lecturer in a period.", frozenset(STAFF), ("session", "lecturer"), session_report),
    "departments": Spec("Department attendance report", "Programmes, courses and students needing follow-up in a department.", frozenset(ADMINS), ("min_sessions",), department_report),
    "programmes": Spec("Programme attendance report", "Attendance by year of study and course for a programme.", frozenset(ADMINS), ("min_sessions",), programme_report),
    "semesters": Spec("Semester attendance summary", "Attendance by department and course for a semester.", frozenset(ADMINS), (), semester_report),
    "academic-years": Spec("Academic year attendance report", "Attendance by semester and department for an academic year.", frozenset(ADMINS), ("academic_year",), academic_year_report),
    "absenteeism": Spec("Absenteeism report", "Students with many absences in a course.", frozenset(STAFF), ("min_absences",), absenteeism_report),
    "late": Spec("Late attendance report", "Students arriving late, with the individual records.", frozenset(STAFF), ("min_late",), late_report),
    "corrections": Spec("Corrections and exceptions report", "Correction requests, manual entries and status changes.", frozenset(STAFF), (), corrections_report),
    "audit": Spec("Administrative audit report", "Audit events for privacy and administrative review.", frozenset({R.SUPER_ADMIN, R.AUDIT_REVIEWER}), ("action", "outcome", "actor"), audit_report),
}


def allowed_params(rtype):
    return COMMON_PARAMS | set(REPORTS[rtype].params)


def available_for(user):
    codes = role_codes(user)
    return {k: v for k, v in REPORTS.items() if codes & v.roles}
