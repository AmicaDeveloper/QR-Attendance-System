"""Attendance business logic: session lifecycle and QR check-in. Views stay thin; the frontend holds no rules."""
from dataclasses import dataclass
from datetime import timedelta

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.audit_logs import services as audit
from apps.audit_logs.models import AuditEvent
from apps.courses.models import CourseAssignment
from apps.enrolments.models import CourseEnrolment
from apps.qr_sessions import tokens
from apps.qr_sessions.models import AttendanceSession, CheckInAttempt, QRToken
from apps.qr_sessions.rules import resolve_rule

from . import notify
from .models import AttendanceRecord, AttendanceStatus

Outcome = CheckInAttempt.Outcome


class SessionConflict(ValidationError):
    status_code = 409
    default_code = "session_conflict"


# ---------------------------------------------------------------- permissions helpers
def can_operate(user, session):
    """Open/close/QR operators: super administrators, or lecturers with an active assignment to the course."""
    from apps.accounts.models import RoleCode
    from apps.accounts.permissions import role_codes

    codes = role_codes(user)
    if RoleCode.SUPER_ADMIN in codes:
        return True
    if RoleCode.LECTURER in codes:
        return CourseAssignment.objects.filter(course_id=session.course_id, lecturer__user=user, ended_at__isnull=True).exists()
    return False


# ---------------------------------------------------------------- lifecycle
def open_session(session_id, actor, request=None):
    now = timezone.now()
    with transaction.atomic():
        session = AttendanceSession.objects.select_for_update().select_related("course").get(pk=session_id)
        if session.status != AttendanceSession.Status.SCHEDULED:
            raise ValidationError({"detail": f"Only a scheduled session can be opened (current status: {session.status})."})
        if not session.course.is_active:
            raise ValidationError({"detail": "The course is inactive."})
        early = timedelta(minutes=settings.ATTENDANCE_DEFAULTS["EARLY_OPEN_MINUTES"])
        if now < session.scheduled_start - early:
            raise ValidationError({"detail": f"This session can be opened up to {int(early.total_seconds() // 60)} minutes before its scheduled start."})
        if now > session.scheduled_end:
            raise ValidationError({"detail": "The scheduled end time has passed."})
        try:
            with transaction.atomic():
                session.status, session.opened_at = AttendanceSession.Status.OPEN, now
                session.save(update_fields=["status", "opened_at", "updated_at"])
        except IntegrityError:
            raise SessionConflict({"detail": "Another session for this course is already open. Close it first."})
    audit.record(action="SESSION_OPENED", request=request, actor=actor, target=session, metadata={"course": str(session.course_id)})
    notify.session_opened(session)
    return session


def close_session(session_id, actor=None, request=None, automatic=False):
    """Close an open session: revoke QR tokens and record ABSENT (system) for enrolled students who did not check in."""
    now = timezone.now()
    with transaction.atomic():
        session = AttendanceSession.objects.select_for_update().get(pk=session_id)
        if session.status != AttendanceSession.Status.OPEN:
            raise ValidationError({"detail": "Only an open session can be closed."})
        session.status, session.closed_at = AttendanceSession.Status.CLOSED, now
        session.save(update_fields=["status", "closed_at", "updated_at"])
        QRToken.objects.filter(session=session, revoked_at__isnull=True).update(revoked_at=now)
        enrolled = set(CourseEnrolment.objects.filter(course_id=session.course_id, status=CourseEnrolment.Status.ACTIVE).values_list("student_id", flat=True))
        recorded = set(AttendanceRecord.objects.filter(session=session).values_list("student_id", flat=True))
        AttendanceRecord.objects.bulk_create(
            [AttendanceRecord(session=session, student_id=sid, course_id=session.course_id, status=AttendanceStatus.ABSENT,
                              method=AttendanceRecord.Method.SYSTEM, validation_outcome=AttendanceRecord.Outcome.SYSTEM, recorded_at=now)
             for sid in enrolled - recorded],
            ignore_conflicts=True,
        )
        summary = {
            "enrolled": len(enrolled),
            "checked_in": len(enrolled & recorded),
            "marked_absent": len(enrolled - recorded),
        }
        issued = QRToken.objects.filter(session=session).count()  # token rotations are summarised here instead of one audit row each
    audit.record(action="SESSION_CLOSED", request=request, actor=actor, actor_label="" if actor else "system", target=session,
                 metadata={**summary, "automatic": automatic, "qr_tokens_issued": issued})
    notify.session_closed(session, automatic)
    return session, summary


def close_expired_sessions(now=None):
    """Close sessions left open past their scheduled end (plus a grace period). Safe to run repeatedly."""
    now = now or timezone.now()
    cutoff = now - timedelta(minutes=settings.ATTENDANCE_DEFAULTS["AUTO_CLOSE_AFTER_MINUTES"])
    ids = list(AttendanceSession.objects.filter(status=AttendanceSession.Status.OPEN, scheduled_end__lt=cutoff).values_list("pk", flat=True))
    closed = 0
    for pk in ids:
        try:
            close_session(pk, automatic=True)
            closed += 1
        except ValidationError:
            pass  # closed concurrently
    return closed


def issue_qr(session, actor, request=None):
    """Issue a fresh rotating token for an OPEN session. Earlier tokens stay valid until their own expiry (plus grace)."""
    if session.status != AttendanceSession.Status.OPEN:
        raise SessionConflict({"detail": "QR codes are only available while the session is open."})
    rule = resolve_rule(session.course)
    first = not QRToken.objects.filter(session=session).exists()
    payload, token = tokens.issue_token(session, rule)
    if first:  # rotations are recorded in QRToken rows; the audit log notes when display started
        audit.record(action="QR_DISPLAY_STARTED", request=request, actor=actor, target=session,
                     metadata={"ttl_seconds": rule.token_ttl_seconds, "refresh_seconds": rule.refresh_interval_seconds})
    return {
        "payload": payload,
        "image": tokens.render_png_data_url(payload),
        "expires_at": token.expires_at,
        "refresh_in_seconds": rule.refresh_interval_seconds,
        "ttl_seconds": rule.token_ttl_seconds,
    }


# ---------------------------------------------------------------- check-in
@dataclass
class CheckInResult:
    outcome: str
    record: AttendanceRecord | None = None
    replay: bool = False


REJECTION_MESSAGES = {
    Outcome.INVALID: ("invalid_qr", 400, "This QR code is not valid. Scan the code currently shown by your lecturer."),
    Outcome.EXPIRED: ("expired_qr", 400, "This QR code has expired. Scan the code currently on screen."),
    Outcome.CLOSED: ("session_closed", 409, "Attendance for this session is closed."),
    Outcome.NOT_ENROLLED: ("not_enrolled", 403, "You are not enrolled in this course."),
    Outcome.DUPLICATE: ("duplicate_attendance", 409, "Your attendance for this session is already recorded."),
    Outcome.DEVICE_MISMATCH: ("device_mismatch", 403, "Your account is locked to your registered device. You can only scan attendance from your registered device."),
    Outcome.DEVICE_IN_USE: ("device_in_use", 403, "This device is already registered to another student. You cannot use this device to scan attendance for another coursemate."),
}


def check_in(*, user, payload, idempotency_key=None, device_id=None, device_info=None, request=None):
    student = user.student_profile
    raw = tokens.extract_raw(payload)
    token = QRToken.objects.filter(token_hash=tokens.hash_token(raw)).first() if raw else None
    if token is None:
        return _finish(CheckInResult(Outcome.INVALID), None, student, request, {"reason": "unknown_token"})

    # Check device binding
    if device_id:
        from apps.students.models import StudentProfile

        # 1. Anti-friend check: is this device already registered to a different student?
        other = StudentProfile.objects.filter(device_id=device_id).exclude(pk=student.pk).first()
        if other:
            return _finish(CheckInResult(Outcome.DEVICE_IN_USE), None, student, request,
                           {"reason": "device_in_use_by_other", "device_id": device_id, "other_student": other.registration_number})

        # 2. Single-device lock: is this student already registered to a different device?
        if student.device_id and student.device_id != device_id:
            return _finish(CheckInResult(Outcome.DEVICE_MISMATCH), None, student, request,
                           {"reason": "device_mismatch", "bound_device": student.device_id, "attempted_device": device_id})

    with transaction.atomic():
        # Lock the session row so a check-in and a close cannot interleave.
        session = AttendanceSession.objects.select_for_update().select_related("course").get(pk=token.session_id)
        now = timezone.now()
        rule = resolve_rule(session.course)
        if session.status != AttendanceSession.Status.OPEN or now > session.scheduled_end:
            result = CheckInResult(Outcome.CLOSED)
        elif token.revoked_at is not None or now > token.expires_at + timedelta(seconds=rule.token_grace_seconds):
            result = CheckInResult(Outcome.EXPIRED)
        elif not CourseEnrolment.objects.filter(student=student, course_id=session.course_id, status=CourseEnrolment.Status.ACTIVE).exists():
            result = CheckInResult(Outcome.NOT_ENROLLED)
        else:
            result = _record_attendance(session, student, rule, now, idempotency_key)
            if result.outcome == Outcome.ACCEPTED and not result.replay and device_id and not student.device_id:
                student.device_id = device_id
                student.device_info = (device_info or "")[:255]
                student.device_registered_at = now
                student.save(update_fields=["device_id", "device_info", "device_registered_at", "updated_at"])
    return _finish(result, session, student, request, {})


def _record_attendance(session, student, rule, now, key):
    existing = AttendanceRecord.objects.filter(session=session, student=student).first()
    if existing is not None:
        if key and existing.idempotency_key == key:
            return CheckInResult(Outcome.ACCEPTED, existing, replay=True)  # client retry of the same request
        return CheckInResult(Outcome.DUPLICATE, existing)
    if key and AttendanceRecord.objects.filter(student=student, idempotency_key=key).exists():
        raise ValidationError({"idempotency_key": "This key was already used for another request."})
    reference = max(session.scheduled_start, session.opened_at or session.scheduled_start)
    late_after = session.late_after_minutes if session.late_after_minutes is not None else rule.late_after_minutes
    status = AttendanceStatus.LATE if now > reference + timedelta(minutes=late_after) else AttendanceStatus.PRESENT
    try:
        with transaction.atomic():
            record = AttendanceRecord.objects.create(
                session=session, student=student, course_id=session.course_id, status=status,
                method=AttendanceRecord.Method.QR, validation_outcome=AttendanceRecord.Outcome.ACCEPTED,
                recorded_at=now, idempotency_key=key or None,
            )
    except IntegrityError:  # lost a race with a concurrent submission by the same student
        return CheckInResult(Outcome.DUPLICATE, AttendanceRecord.objects.filter(session=session, student=student).first())
    return CheckInResult(Outcome.ACCEPTED, record)


def _finish(result, session, student, request, meta):
    """Log the outcome (every acceptance and rejection) outside the locking transaction."""
    CheckInAttempt.objects.create(session=session, student=student, outcome=result.outcome, metadata={**meta, "replay": result.replay} if result.replay else meta)
    if result.outcome == Outcome.ACCEPTED:
        if not result.replay:
            audit.record(action="ATTENDANCE_CHECK_IN", request=request, target=result.record, metadata={"status": result.record.status, "session": str(session.pk)})
            notify.check_in_recorded(student.user_id, session.course.code, result.record.status, result.record.pk, session.pk)
    else:
        audit.record(action="ATTENDANCE_CHECK_IN_REJECTED", request=request, outcome=AuditEvent.Outcome.DENIED,
                     target=session, metadata={"reason": result.outcome})
        notify.check_in_rejected(student.user_id, result.outcome, session.pk if session else None)
    return result
