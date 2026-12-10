"""Manual entries, direct corrections, and student correction requests.
Nothing is overwritten silently: every status change adds an immutable AttendanceRecordRevision row."""
from datetime import timedelta

from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError

from apps.accounts.models import RoleCode
from apps.accounts.permissions import role_codes
from apps.audit_logs import services as audit
from apps.enrolments.models import CourseEnrolment
from apps.qr_sessions.models import AttendanceSession
from apps.qr_sessions.rules import resolve_rule

from . import notify
from .models import AttendanceCorrectionRequest as Request
from .models import AttendanceRecord, AttendanceRecordRevision, AttendanceStatus as S
from .scoping import can_manage_course


class RecordConflict(ValidationError):
    status_code = 409
    default_code = "record_exists"


def ensure_in_window(user, session, course):
    """Corrections after a session closed are limited to the configured window (super admins may override)."""
    if RoleCode.SUPER_ADMIN in role_codes(user) or session.status == AttendanceSession.Status.OPEN:
        return
    rule = resolve_rule(course)
    reference = session.closed_at or session.scheduled_end
    if timezone.now() > reference + timedelta(days=rule.correction_window_days):
        raise ValidationError({"detail": f"The {rule.correction_window_days}-day correction window for this session has passed. Ask a super administrator."})


def manual_entry(*, actor, session_id, student, status, reason, request=None):
    now = timezone.now()
    with transaction.atomic():
        session = AttendanceSession.objects.select_for_update().select_related("course").get(pk=session_id)
        if not can_manage_course(actor, session.course):
            raise PermissionDenied("You cannot record attendance for this course.")
        if session.status not in (AttendanceSession.Status.OPEN, AttendanceSession.Status.CLOSED):
            raise ValidationError({"session": "Manual entries need an open or closed session."})
        ensure_in_window(actor, session, session.course)
        if not CourseEnrolment.objects.filter(student=student, course=session.course, status=CourseEnrolment.Status.ACTIVE).exists():
            raise ValidationError({"student": "This student is not actively enrolled in the course."})
        existing = AttendanceRecord.objects.filter(session=session, student=student).first()
        if existing:
            raise RecordConflict({"detail": "A record already exists for this student in this session. Use a correction to change it.", "record": str(existing.pk)})
        record = AttendanceRecord.objects.create(
            session=session, student=student, course=session.course, status=status, method=AttendanceRecord.Method.MANUAL,
            validation_outcome=AttendanceRecord.Outcome.MANUAL, recorded_at=now, operator=actor, reason=reason,
        )
    audit.record(action="ATTENDANCE_MANUAL_ENTRY", request=request, actor=actor, target=record, metadata={"status": status, "session": str(session.pk)})
    notify.manual_entry(record)
    return record


def _apply_change(record, new_status, actor, reason, correction_request=None):
    AttendanceRecordRevision.objects.create(record=record, previous_status=record.status, new_status=new_status, actor=actor,
                                            reason=reason[:500], correction_request=correction_request)
    record.status, record.validation_outcome, record.operator, record.reason = new_status, AttendanceRecord.Outcome.CORRECTED, actor, reason[:500]
    record.save(update_fields=["status", "validation_outcome", "operator", "reason", "updated_at"])


def correct_record(*, actor, record_id, new_status, reason, request=None):
    with transaction.atomic():
        record = AttendanceRecord.objects.select_for_update().select_related("session", "course").get(pk=record_id)
        if not can_manage_course(actor, record.course):
            raise PermissionDenied("You cannot change attendance for this course.")
        ensure_in_window(actor, record.session, record.course)
        if record.status == new_status:
            raise ValidationError({"status": "The record already has this status."})
        old = record.status
        _apply_change(record, new_status, actor, reason)
    audit.record(action="ATTENDANCE_CORRECTED", request=request, actor=actor, target=record, metadata={"from": old, "to": new_status})
    notify.record_corrected(record, old, new_status)
    return record


STUDENT_REQUESTABLE = (S.PRESENT, S.LATE, S.EXCUSED)


def submit_request(*, user, record_id, requested_status, reason, request=None):
    with transaction.atomic():
        record = AttendanceRecord.objects.select_for_update().select_related("session", "course", "student").filter(pk=record_id, student__user=user).first()
        if record is None:
            raise ValidationError({"record": "Record not found."})  # same answer for missing and someone else's record
        if record.session.status != AttendanceSession.Status.CLOSED:
            raise ValidationError({"record": "Corrections can be requested after the session has closed."})
        if requested_status not in STUDENT_REQUESTABLE:
            raise ValidationError({"requested_status": "Request Present, Late or Excused."})
        if requested_status == record.status:
            raise ValidationError({"requested_status": "The record already has this status."})
        ensure_in_window(user, record.session, record.course)
        try:
            with transaction.atomic():
                req = Request.objects.create(record=record, requested_by=user, requested_status=requested_status, reason=reason)
        except IntegrityError:
            raise ValidationError({"record": "A correction request for this record is already pending."})
    audit.record(action="CORRECTION_REQUESTED", request=request, actor=user, target=req, metadata={"record": str(record.pk), "requested": requested_status})
    notify.correction_submitted(req)
    return req


def review_request(*, reviewer, request_id, approve, note, request=None):
    with transaction.atomic():
        req = Request.objects.select_for_update().select_related("record__session", "record__course").get(pk=request_id)
        record = req.record
        if req.status != Request.Status.PENDING:
            raise ValidationError({"detail": f"This request has already been {req.status.lower()}."})
        if req.requested_by_id == reviewer.pk:
            raise PermissionDenied("You cannot review your own correction request.")
        if not can_manage_course(reviewer, record.course):
            raise PermissionDenied("You cannot review requests for this course.")
        if not approve and len(note.strip()) < 5:
            raise ValidationError({"note": "Give a reason for rejecting the request."})
        record = AttendanceRecord.objects.select_for_update().get(pk=record.pk)
        if approve and record.status != req.requested_status:
            _apply_change(record, req.requested_status, reviewer, f"Approved student request: {req.reason}", correction_request=req)
        req.status = Request.Status.APPROVED if approve else Request.Status.REJECTED
        req.reviewed_by, req.review_note, req.reviewed_at = reviewer, note.strip()[:500], timezone.now()
        req.save(update_fields=["status", "reviewed_by", "review_note", "reviewed_at", "updated_at"])
    audit.record(action="CORRECTION_APPROVED" if approve else "CORRECTION_REJECTED", request=request, actor=reviewer, target=req,
                 metadata={"record": str(record.pk), "requested": req.requested_status})
    notify.correction_reviewed(req)
    return req


def withdraw_request(*, user, request_id, request=None):
    with transaction.atomic():
        req = Request.objects.select_for_update().filter(pk=request_id, requested_by=user).first()
        if req is None:
            raise ValidationError({"detail": "Request not found."})
        if req.status != Request.Status.PENDING:
            raise ValidationError({"detail": f"This request has already been {req.status.lower()}."})
        req.status = Request.Status.WITHDRAWN
        req.save(update_fields=["status", "updated_at"])
    audit.record(action="CORRECTION_WITHDRAWN", request=request, actor=user, target=req)
    return req
