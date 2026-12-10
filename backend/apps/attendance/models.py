from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone

from apps.core.models import AppendOnlyModel, TimeStampedModel


class AttendanceStatus(models.TextChoices):
    PRESENT = "PRESENT", "Present"
    ABSENT = "ABSENT", "Absent"
    LATE = "LATE", "Late"
    EXCUSED = "EXCUSED", "Excused"
    PENDING_REVIEW = "PENDING_REVIEW", "Pending review"
    MANUAL_ENTRY = "MANUAL_ENTRY", "Manual entry"


class AttendanceRecord(TimeStampedModel):
    class Method(models.TextChoices):
        QR = "QR", "QR scan"
        MANUAL = "MANUAL", "Manual entry"
        SYSTEM = "SYSTEM", "System (session close)"

    class Outcome(models.TextChoices):
        ACCEPTED = "ACCEPTED", "Accepted"
        MANUAL = "MANUAL", "Manual"
        SYSTEM = "SYSTEM", "System generated"
        CORRECTED = "CORRECTED", "Corrected"

    session = models.ForeignKey("qr_sessions.AttendanceSession", on_delete=models.PROTECT, related_name="records")
    student = models.ForeignKey("students.StudentProfile", on_delete=models.PROTECT, related_name="attendance_records")
    course = models.ForeignKey("courses.Course", on_delete=models.PROTECT, related_name="attendance_records")
    status = models.CharField(max_length=15, choices=AttendanceStatus.choices)
    method = models.CharField(max_length=10, choices=Method.choices)
    validation_outcome = models.CharField(max_length=10, choices=Outcome.choices)
    recorded_at = models.DateTimeField(default=timezone.now)  # server-generated; never accepted from clients
    operator = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    reason = models.CharField(max_length=500, blank=True)
    idempotency_key = models.CharField(max_length=64, null=True, blank=True)

    class Meta:
        ordering = ["-recorded_at"]
        constraints = [
            models.UniqueConstraint(fields=["session", "student"], name="uq_record_session_student"),
            models.UniqueConstraint(
                fields=["student", "idempotency_key"], condition=Q(idempotency_key__isnull=False), name="uq_record_idempotency"
            ),
            models.CheckConstraint(
                condition=~Q(method="MANUAL") | (Q(operator__isnull=False) & ~Q(reason="")), name="ck_manual_has_operator_reason"
            ),
        ]
        indexes = [
            models.Index(fields=["student", "course"]),
            models.Index(fields=["course", "status"]),
            models.Index(fields=["session", "status"]),
        ]


class AttendanceRecordRevision(AppendOnlyModel):
    """Immutable history: one row per status change."""

    record = models.ForeignKey(AttendanceRecord, on_delete=models.PROTECT, related_name="revisions")
    previous_status = models.CharField(max_length=15, choices=AttendanceStatus.choices)
    new_status = models.CharField(max_length=15, choices=AttendanceStatus.choices)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    reason = models.CharField(max_length=500)
    correction_request = models.ForeignKey(
        "attendance.AttendanceCorrectionRequest", null=True, blank=True, on_delete=models.PROTECT, related_name="revisions"
    )

    class Meta:
        ordering = ["created_at"]
        indexes = [models.Index(fields=["record", "created_at"])]


class AttendanceCorrectionRequest(TimeStampedModel):
    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        APPROVED = "APPROVED", "Approved"
        REJECTED = "REJECTED", "Rejected"
        WITHDRAWN = "WITHDRAWN", "Withdrawn"

    record = models.ForeignKey(AttendanceRecord, on_delete=models.PROTECT, related_name="correction_requests")
    requested_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    requested_status = models.CharField(max_length=15, choices=AttendanceStatus.choices)
    reason = models.TextField()
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    review_note = models.CharField(max_length=500, blank=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["record"], condition=Q(status="PENDING"), name="uq_one_pending_correction"),
        ]
        indexes = [models.Index(fields=["status", "created_at"])]
