"""Notification hooks for attendance events (kept out of the business logic so a failure here never affects it)."""
from django.db.models import F, Q

from apps.accounts.models import RoleCode, User
from apps.courses.models import CourseAssignment
from apps.enrolments.models import CourseEnrolment
from apps.notifications import services as ns
from apps.notifications.models import Notification as N
from apps.qr_sessions.rules import RuleResolver

from .models import AttendanceRecord, AttendanceStatus

LABEL = {s.value: s.label for s in AttendanceStatus}


def enrolled_user_ids(course_id):
    return set(CourseEnrolment.objects.filter(course_id=course_id, status="ACTIVE", student__user__is_active=True).values_list("student__user_id", flat=True))


def lecturer_user_ids(course_id):
    return set(CourseAssignment.objects.filter(course_id=course_id, ended_at__isnull=True).values_list("lecturer__user_id", flat=True))


def reviewers(course):
    """Lecturers assigned to the course plus academic administrators of its department."""
    q = Q(lecturer_profile__assignments__course=course, lecturer_profile__assignments__ended_at__isnull=True) | Q(
        user_roles__role__code=RoleCode.ACADEMIC_ADMIN, user_roles__department_id=course.department_id)
    return set(User.objects.filter(q, is_active=True).values_list("pk", flat=True).distinct())


def check_in_recorded(user_id, course_code, status, record_id, session_id):
    ns.later(lambda: ns.notify([user_id], N.Type.ATTENDANCE_RECORDED, "Attendance recorded",
                               f"{course_code}: you are marked {LABEL[status].lower()}.", {"record": str(record_id), "session": str(session_id)}))


def check_in_rejected(user_id, outcome, session_id):
    if outcome in ("INVALID", "EXPIRED"):
        ns.later(lambda: ns.notify([user_id], N.Type.QR_INVALID, "QR code not accepted",
                                   "That QR code is invalid or has expired. Scan the code currently shown by your lecturer.",
                                   {"outcome": outcome}, dedupe_key="qr-invalid", dedupe_minutes=5))
    elif outcome == "DUPLICATE":
        ns.later(lambda: ns.notify([user_id], N.Type.DUPLICATE, "Attendance already recorded",
                                   "Your attendance for this session was already recorded.", {"session": str(session_id)},
                                   dedupe_key=f"dup-{session_id}", dedupe_minutes=10))


def manual_entry(record):
    ns.later(lambda: ns.notify([record.student.user_id], N.Type.ATTENDANCE_RECORDED, "Attendance recorded manually",
                               f"{record.course.code}: your lecturer recorded you as {LABEL[record.status].lower()}.", {"record": str(record.pk)}))


def record_corrected(record, old, new):
    ns.later(lambda: ns.notify([record.student.user_id], N.Type.ATTENDANCE_CORRECTED, "Attendance corrected",
                               f"{record.course.code}: your attendance changed from {LABEL[old].lower()} to {LABEL[new].lower()}.", {"record": str(record.pk)}))


def session_opened(session):
    ns.later(lambda: ns.notify(enrolled_user_ids(session.course_id), N.Type.SESSION_OPENED, f"Attendance is open: {session.course.code}",
                               "Scan the QR code shown in class to record your attendance.", {"session": str(session.pk), "course": session.course.code}))


def session_closed(session, automatic):
    def send():
        recs = list(AttendanceRecord.objects.filter(session=session, student__user__is_active=True).values_list("student__user_id", "status"))
        ns.notify_each([(uid, f"Attendance Alert: {LABEL.get(st, 'Status')} ({session.course.code})",
                         f"Your attendance status for this session is marked {LABEL[st].lower()}.",
                         {"session": str(session.pk), "status": st}) for uid, st in recs], N.Type.SESSION_CLOSED)
        if automatic:
            checked_in = sum(1 for _, st in recs if st in (AttendanceStatus.PRESENT, AttendanceStatus.LATE, AttendanceStatus.MANUAL_ENTRY))
            absent = sum(1 for _, st in recs if st == AttendanceStatus.ABSENT)
            ns.notify(
                lecturer_user_ids(session.course_id),
                N.Type.SESSION_CLOSED,
                f"Attendance Alert: {session.course.code} Summary",
                f"Attendance finalized for session: {checked_in} attended, {absent} marked absent (closed automatically by system).",
                {"session": str(session.pk), "course": session.course.code, "checked_in": checked_in, "absent": absent}
            )
        warn_low_attendance([session.course_id])
    ns.later(send)


def correction_submitted(req):
    course = req.record.course
    ns.later(lambda: ns.notify(reviewers(course), N.Type.CORRECTION_SUBMITTED, "Attendance correction requested",
                               f"{req.record.student.registration_number} asked to change {course.code} attendance to {LABEL[req.requested_status].lower()}.",
                               {"request": str(req.pk), "record": str(req.record_id)}))


def correction_reviewed(req):
    approved = req.status == "APPROVED"
    ns.later(lambda: ns.notify([req.requested_by_id], N.Type.CORRECTION_REVIEWED, f"Correction request {req.status.lower()}",
                               f"{req.record.course.code}: your request was {req.status.lower()}." + (f" Note: {req.review_note}" if req.review_note else ""),
                               {"request": str(req.pk), "approved": approved}))


def warn_low_attendance(course_ids=None, min_sessions=3, repeat_days=14):
    """Warn active, enrolled students whose attendance in a course is below its threshold (at most once per repeat_days)."""
    qs = AttendanceRecord.objects.filter(session__status="CLOSED", student__user__is_active=True,
                                         student__enrolments__course_id=F("course_id"), student__enrolments__status="ACTIVE")
    if course_ids is not None:
        qs = qs.filter(course_id__in=course_ids)
    from apps.analytics.services import grouped

    rows = grouped(qs, {"user": "student__user_id", "course": "course_id", "code": "course__code"})
    thresholds = RuleResolver().thresholds({r["course"] for r in rows})
    sent = 0
    for r in rows:
        if r["total"] >= min_sessions and r["rate"] is not None and r["rate"] < thresholds[r["course"]]:
            sent += ns.notify([r["user"]], N.Type.LOW_ATTENDANCE, f"Low attendance: {r['code']}",
                              f"Your attendance in {r['code']} is {r['rate']}%, below the {thresholds[r['course']]}% threshold.",
                              {"course": str(r["course"]), "rate": r["rate"]}, dedupe_key=f"low-{r['course']}", dedupe_minutes=repeat_days * 24 * 60)
    return sent
