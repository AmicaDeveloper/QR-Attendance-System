"""Dashboard queries. Every figure is computed from database rows; nothing is hard-coded.
Attendance figures use apps.attendance.stats (closed sessions only; excused and pending leave the denominator)."""
from datetime import datetime, time, timedelta

from django.db.models import Count, Max, Q
from django.db.models.functions import TruncDate, TruncWeek
from django.utils import timezone

from apps.accounts.models import RoleCode
from apps.accounts.permissions import department_scope
from apps.attendance import stats
from apps.attendance.models import AttendanceCorrectionRequest, AttendanceRecord, AttendanceStatus as S
from apps.attendance.scoping import assigned_course_ids, scope_records
from apps.audit_logs.models import AuditEvent
from apps.courses.models import Course
from apps.departments.models import Department
from apps.enrolments.models import CourseEnrolment
from apps.lecturers.models import LecturerProfile
from apps.programmes.models import Programme
from apps.qr_sessions.models import AttendanceSession, CheckInAttempt
from apps.qr_sessions.rules import RuleResolver
from apps.students.models import StudentProfile

COUNT_KEYS = ("total", "present", "late", "manual_entry", "excused", "absent", "pending_review")
STATUS_LABELS = [("present", "Present"), ("late", "Late"), ("manual_entry", "Manual entry"), ("excused", "Excused"), ("absent", "Absent"), ("pending_review", "Pending review")]
NOISY_AUDIT_PREFIXES = ("LOGIN", "LOGOUT", "ATTENDANCE_CHECK_IN", "QR_DISPLAY", "PROFILE_", "PASSWORD_RESET_REQUESTED", "PASSWORD_RESET_FAILED")


# ---------------------------------------------------------------- helpers
def closed_records(user, flt):
    return scope_records(AttendanceRecord.objects.filter(session__status="CLOSED"), user).filter(flt.for_records())


def summarise(qs):
    s = stats.finish(dict(qs.aggregate(**stats.count_annotations())))
    s["sessions"] = qs.values("session").distinct().count()
    return s


def distribution(summary):
    return [{"status": k, "label": label, "count": summary[k]} for k, label in STATUS_LABELS]


def grouped(qs, mapping):
    """Group records by ORM fields; returns finished rows keyed by the friendly names in `mapping`."""
    out = []
    for r in qs.values(*mapping.values()).annotate(**stats.count_annotations()):
        row = {k: r[v] for k, v in mapping.items()}
        row.update({c: r[c] for c in COUNT_KEYS})
        out.append(stats.finish(row))
    return out


def flag_low(rows, thresholds, key="course"):
    for r in rows:
        r["threshold"] = thresholds.get(r[key])
        r["below_threshold"] = r["rate"] is not None and r["threshold"] is not None and r["rate"] < r["threshold"]
    return rows


def low_attendance(qs, min_sessions, limit=50):
    rows = grouped(qs, {"student": "student_id", "registration_number": "student__registration_number", "name": "student__user__full_name",
                        "programme": "student__programme__code", "course": "course_id", "course_code": "course__code"})
    thresholds = RuleResolver().thresholds({r["course"] for r in rows})
    flag_low(rows, thresholds)
    flagged = [r for r in rows if r["below_threshold"] and r["total"] >= min_sessions]
    flagged.sort(key=lambda r: (r["rate"], r["registration_number"]))
    return flagged[:limit], len(flagged)


def fill_days(rows, start, end):
    by_day = {r["day"]: r for r in rows}
    out, day = [], start
    while day <= end and len(out) < 400:
        out.append(by_day.get(day, {"day": day, "check_ins": 0, "manual_entries": 0, "students": 0, "sessions_closed": 0}))
        day += timedelta(days=1)
    return out


def usage_trend(days, flt=None):
    end = timezone.localdate()
    start = end - timedelta(days=days - 1)
    since = timezone.make_aware(datetime.combine(start, time.min))
    recs = (AttendanceRecord.objects.filter(recorded_at__gte=since).exclude(method="SYSTEM").annotate(day=TruncDate("recorded_at")).values("day")
            .annotate(check_ins=Count("pk", filter=Q(method="QR")), manual_entries=Count("pk", filter=Q(method="MANUAL")),
                      students=Count("student", distinct=True)))
    rows = {r["day"]: {**r, "sessions_closed": 0} for r in recs}
    closed = (AttendanceSession.objects.filter(status="CLOSED", closed_at__gte=since).annotate(day=TruncDate("closed_at")).values("day").annotate(n=Count("pk")))
    for r in closed:
        rows.setdefault(r["day"], {"day": r["day"], "check_ins": 0, "manual_entries": 0, "students": 0})["sessions_closed"] = r["n"]
    return fill_days(list(rows.values()), start, end)


def enrolled_counts(course_ids):
    return dict(CourseEnrolment.objects.filter(course_id__in=course_ids, status="ACTIVE").values_list("course_id").annotate(n=Count("pk")))


# ---------------------------------------------------------------- super administrator
def admin_dashboard(user, flt, days=30):
    records = closed_records(user, flt)
    summary = summarise(records)
    sessions = AttendanceSession.objects.filter(flt.for_sessions())
    by_status = dict(sessions.values_list("status").annotate(n=Count("pk")))
    activity = AuditEvent.objects.all()
    for prefix in NOISY_AUDIT_PREFIXES:
        activity = activity.exclude(action__startswith=prefix)
    return {
        "totals": {
            "students": StudentProfile.objects.filter(user__is_active=True).count(),
            "lecturers": LecturerProfile.objects.filter(user__is_active=True).count(),
            "departments": Department.objects.filter(is_active=True).count(),
            "programmes": Programme.objects.filter(is_active=True).count(),
            "courses": Course.objects.filter(is_active=True).count(),
            "attendance_sessions": AttendanceSession.objects.count(),
        },
        "sessions_by_status": {k: by_status.get(k, 0) for k in ("SCHEDULED", "OPEN", "CLOSED", "CANCELLED")},
        "attendance": summary,
        "distribution": distribution(summary),
        "by_department": sorted(grouped(records, {"department": "course__department_id", "code": "course__department__code", "name": "course__department__name"}), key=lambda r: r["code"]),
        "usage_trend": usage_trend(days),
        "pending_corrections": AttendanceCorrectionRequest.objects.filter(status="PENDING").count(),
        "recent_activity": [{"at": e.created_at, "actor": e.actor_label or "system", "action": e.action, "target_type": e.target_type, "outcome": e.outcome}
                            for e in activity.order_by("-created_at")[:10]],
    }


# ---------------------------------------------------------------- academic administrator
def academic_dashboard(user, flt, min_sessions=3):
    scope = department_scope(user)
    records = closed_records(user, flt)
    depts = Department.objects.all() if scope is None else Department.objects.filter(pk__in=scope)
    if flt.department:
        depts = depts.filter(pk=flt.department)
    summary = summarise(records)
    dept_ids = list(depts.values_list("pk", flat=True))

    def per_dept(model, field="department_id", extra=Q()):
        return dict(model.objects.filter(**{f"{field}__in": dept_ids}).filter(extra).values_list(field).annotate(n=Count("pk")))

    students, lecturers = per_dept(StudentProfile), per_dept(LecturerProfile)
    programmes, courses = per_dept(Programme, extra=Q(is_active=True)), per_dept(Course, extra=Q(is_active=True))
    dept_rates = {r["department"]: r for r in grouped(records, {"department": "course__department_id"})}
    departments = [{"id": d.pk, "code": d.code, "name": d.name, "students": students.get(d.pk, 0), "lecturers": lecturers.get(d.pk, 0),
                    "programmes": programmes.get(d.pk, 0), "courses": courses.get(d.pk, 0),
                    "attendance": {k: dept_rates.get(d.pk, {}).get(k) for k in (*COUNT_KEYS, "attended", "rate")}} for d in depts.order_by("code")]

    prog_rows = grouped(records, {"programme": "student__programme_id", "code": "student__programme__code", "name": "student__programme__name"})
    course_rows = grouped(records, {"course": "course_id", "code": "course__code", "title": "course__title", "department": "course__department_id"})
    thresholds = RuleResolver().thresholds({r["course"] for r in course_rows})
    flag_low(course_rows, thresholds)
    enrolled = enrolled_counts([r["course"] for r in course_rows])
    for r in course_rows:
        r["enrolled"] = enrolled.get(r["course"], 0)

    sess = AttendanceSession.objects.filter(flt.for_sessions())
    if scope is not None:
        sess = sess.filter(course__department_id__in=scope)
    lec_rates = {r["lecturer"]: r["rate"] for r in grouped(records, {"lecturer": "session__lecturer_id"})}
    lecturer_stats = [
        {"lecturer": r["lecturer_id"], "staff_id": r["lecturer__staff_id"], "name": r["lecturer__user__full_name"], "sessions": r["n"], "closed": r["closed"],
         "open": r["open"], "cancelled": r["cancelled"], "last_session": r["last"], "average_attendance_rate": lec_rates.get(r["lecturer_id"])}
        for r in sess.values("lecturer_id", "lecturer__staff_id", "lecturer__user__full_name").annotate(
            n=Count("pk"), closed=Count("pk", filter=Q(status="CLOSED")), open=Count("pk", filter=Q(status="OPEN")),
            cancelled=Count("pk", filter=Q(status="CANCELLED")), last=Max("scheduled_start")).order_by("lecturer__staff_id")
    ]

    pending = scope_records(AttendanceCorrectionRequest.objects.filter(status="PENDING"), user, prefix="record__")
    attempts = CheckInAttempt.objects.filter(session__in=sess).exclude(outcome="ACCEPTED")
    manual = scope_records(AttendanceRecord.objects.filter(method="MANUAL", session__in=sess), user)
    follow_up, follow_up_total = low_attendance(records, min_sessions)
    return {
        "attendance": summary,
        "distribution": distribution(summary),
        "departments": departments,
        "programmes": sorted(prog_rows, key=lambda r: r["code"]),
        "courses": sorted(course_rows, key=lambda r: r["code"]),
        "lecturers": lecturer_stats,
        "exceptions": {
            "pending_corrections": pending.count(),
            "oldest_pending_correction": pending.aggregate(m=Max("created_at"))["m"],
            "records_pending_review": scope_records(AttendanceRecord.objects.filter(status="PENDING_REVIEW", session__in=sess), user).count(),
            "manual_entries": manual.count(),
            "rejected_check_ins": dict(attempts.values_list("outcome").annotate(n=Count("pk"))),
        },
        "follow_up": {"min_sessions": min_sessions, "total": follow_up_total, "students": follow_up},
    }


# ---------------------------------------------------------------- lecturer
def lecturer_dashboard(user, flt, min_sessions=3, trend_limit=10):
    course_ids = assigned_course_ids(user)
    courses = Course.objects.filter(pk__in=course_ids).select_related("semester__academic_year")
    records = closed_records(user, flt)
    summary = summarise(records)
    course_list = list(courses.order_by("code"))
    ids = [c.pk for c in course_list]
    enrolled = enrolled_counts(ids)
    per_course = {r["course"]: r for r in grouped(records, {"course": "course_id"})}
    closed_sessions = dict(records.values_list("course_id").annotate(n=Count("session", distinct=True)))
    thresholds = RuleResolver().thresholds(set(ids))
    today = timezone.localdate()

    def counted_sessions():
        return AttendanceSession.objects.filter(course_id__in=ids).select_related("course").annotate(
            attended=Count("records", filter=Q(records__status__in=stats.ATTENDED)), excused=Count("records", filter=Q(records__status=S.EXCUSED)),
            pending=Count("records", filter=Q(records__status=S.PENDING_REVIEW)), n_records=Count("records"))

    def session_row(s):
        total = max(s.n_records, enrolled.get(s.course_id, 0)) if s.status == "OPEN" else s.n_records
        return {"id": s.pk, "course": s.course_id, "course_code": s.course.code, "year_of_study": s.course.year_of_study, "title": s.title, "status": s.status, "scheduled_start": s.scheduled_start,
                "scheduled_end": s.scheduled_end, "enrolled": enrolled.get(s.course_id, 0), "attended": s.attended,
                "rate": stats.rate(s.attended, s.excused, s.pending, total)}

    # attendance trend: the most recent closed sessions per course
    trend_rows = grouped(records, {"session": "session_id", "course": "course_id", "course_code": "course__code", "date": "session__scheduled_start", "title": "session__title"})
    trend_rows.sort(key=lambda r: r["date"], reverse=True)
    trends, seen = [], {}
    for r in trend_rows:
        seen[r["course"]] = seen.get(r["course"], 0) + 1
        if seen[r["course"]] <= trend_limit:
            trends.append(r)
    trends.sort(key=lambda r: (r["course_code"], r["date"]))
    follow_up, follow_up_total = low_attendance(records, min_sessions)
    return {
        "attendance": summary,
        "distribution": distribution(summary),
        "total_enrolled_students": CourseEnrolment.objects.filter(course_id__in=ids, status="ACTIVE").values("student").distinct().count(),
        "courses": [{"id": c.pk, "code": c.code, "title": c.title, "year_of_study": c.year_of_study, "semester": str(c.semester), "enrolled": enrolled.get(c.pk, 0),
                     "sessions_closed": closed_sessions.get(c.pk, 0),
                     "attended": per_course.get(c.pk, {}).get("attended", 0), "rate": per_course.get(c.pk, {}).get("rate"),
                     "threshold": thresholds[c.pk], "below_threshold": (per_course.get(c.pk, {}).get("rate") is not None and per_course[c.pk]["rate"] < thresholds[c.pk])}
                    for c in course_list],
        "today_classes": [session_row(s) for s in counted_sessions().filter(scheduled_start__date=today).order_by("scheduled_start")],
        "active_sessions": [session_row(s) for s in counted_sessions().filter(status="OPEN").order_by("scheduled_start")],
        "recent_sessions": [session_row(s) for s in counted_sessions().filter(scheduled_start__lte=timezone.now()).exclude(status="CANCELLED").order_by("-scheduled_start")[:10]],
        "trend": [{k: r[k] for k in ("session", "course", "course_code", "date", "title", "total", "attended", "rate")} for r in trends],
        "follow_up": {"min_sessions": min_sessions, "total": follow_up_total, "students": follow_up},
    }


# ---------------------------------------------------------------- student
def student_dashboard(user, flt, weeks=12):
    student = user.student_profile
    own = AttendanceRecord.objects.filter(student=student)
    closed = own.filter(session__status="CLOSED").filter(flt.for_records())
    summary = summarise(closed)
    enrolments = list(CourseEnrolment.objects.filter(student=student, status="ACTIVE").select_related("course"))
    ids = [e.course_id for e in enrolments]
    per_course = {r["course"]: r for r in grouped(closed, {"course": "course_id"})}
    thresholds = RuleResolver().thresholds(set(ids))
    courses = []
    for e in sorted(enrolments, key=lambda e: e.course.code):
        r = per_course.get(e.course_id, {})
        row = {"course": e.course_id, "course_code": e.course.code, "course_title": e.course.title, "threshold": thresholds[e.course_id]}
        row.update({k: r.get(k, 0) for k in (*COUNT_KEYS, "attended")})
        row["rate"] = r.get("rate")
        row["below_threshold"] = row["rate"] is not None and row["rate"] < row["threshold"]
        courses.append(row)
    weekly = sorted(grouped(closed.annotate(week=TruncWeek("session__scheduled_start")), {"week": "week"}), key=lambda r: r["week"])[-weeks:]
    open_sessions = AttendanceSession.objects.filter(course_id__in=ids, status="OPEN").exclude(records__student=student).select_related("course")
    return {
        "attendance": summary,
        "distribution": distribution(summary),
        "courses": courses,
        "low_attendance_courses": [c["course_code"] for c in courses if c["below_threshold"]],
        "trend": [{"week": r["week"], "total": r["total"], "attended": r["attended"], "rate": r["rate"]} for r in weekly],
        "recent_activity": [{"record": r.pk, "course_code": r.course.code, "session_title": r.session.title, "session_date": r.session.scheduled_start,
                             "status": r.status, "method": r.method, "recorded_at": r.recorded_at}
                            for r in own.select_related("course", "session").order_by("-recorded_at")[:10]],
        "open_sessions": [{"session": s.pk, "course_code": s.course.code, "title": s.title, "scheduled_end": s.scheduled_end} for s in open_sessions.order_by("scheduled_end")],
        "pending_correction_requests": AttendanceCorrectionRequest.objects.filter(requested_by=user, status="PENDING").count(),
    }


# ---------------------------------------------------------------- audit reviewer
def audit_dashboard(days=30):
    since = timezone.now() - timedelta(days=days)
    events = AuditEvent.objects.filter(created_at__gte=since)
    by_outcome = dict(events.values_list("outcome").annotate(n=Count("pk")))

    def count(*actions):
        return events.filter(action__in=actions).count()

    daily = {r["day"]: r for r in events.annotate(day=TruncDate("created_at")).values("day").annotate(
        total=Count("pk"), failures=Count("pk", filter=Q(outcome__in=["FAILURE", "DENIED"])))}
    end = timezone.localdate()
    trend = [{"day": d, "total": daily.get(d, {}).get("total", 0), "failures": daily.get(d, {}).get("failures", 0)}
             for d in (end - timedelta(days=i) for i in range(min(days, 90) - 1, -1, -1))]
    return {
        "days": days,
        "events": events.count(),
        "by_outcome": {k: by_outcome.get(k, 0) for k in ("SUCCESS", "FAILURE", "DENIED")},
        "security": {"failed_logins": count("LOGIN_FAILED"), "denied_logins": count("LOGIN_DENIED"), "accounts_locked": count("ACCOUNT_LOCKED"),
                     "password_resets_completed": count("PASSWORD_RESET_COMPLETED"), "rejected_check_ins": count("ATTENDANCE_CHECK_IN_REJECTED")},
        "sensitive_activity": {"report_exports": count("REPORT_EXPORTED"), "report_downloads": count("REPORT_DOWNLOADED"), "role_changes": count("ROLE_ASSIGNED", "ROLE_REVOKED"),
                               "manual_entries": count("ATTENDANCE_MANUAL_ENTRY"), "attendance_corrections": count("ATTENDANCE_CORRECTED", "CORRECTION_APPROVED"),
                               "user_changes": count("USER_CREATED", "USER_UPDATED", "USER_DEACTIVATED", "USER_ACTIVATED")},
        "top_actions": [{"action": a, "count": n} for a, n in events.values_list("action").annotate(n=Count("pk")).order_by("-n")[:10]],
        "trend": trend,
        "top_actors": [{"actor": a or "system", "count": n} for a, n in events.exclude(action__startswith="LOGIN").values_list("actor_label").annotate(n=Count("pk")).order_by("-n")[:5]],
    }
