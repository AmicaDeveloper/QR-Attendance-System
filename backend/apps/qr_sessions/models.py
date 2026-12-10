from django.conf import settings
from django.db import models
from django.db.models import F, Q

from apps.core.models import TimeStampedModel


class AttendanceRule(TimeStampedModel):
    """Configurable attendance policy. Resolution order: course > department > global > settings defaults."""

    department = models.ForeignKey("departments.Department", null=True, blank=True, on_delete=models.CASCADE, related_name="+")
    course = models.ForeignKey("courses.Course", null=True, blank=True, on_delete=models.CASCADE, related_name="+")
    late_after_minutes = models.PositiveSmallIntegerField(default=15)
    token_ttl_seconds = models.PositiveSmallIntegerField(default=30)
    token_grace_seconds = models.PositiveSmallIntegerField(default=10)
    refresh_interval_seconds = models.PositiveSmallIntegerField(default=25)
    low_attendance_threshold = models.PositiveSmallIntegerField(default=75)
    correction_window_days = models.PositiveSmallIntegerField(default=14)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=~(Q(department__isnull=False) & Q(course__isnull=False)), name="ck_rule_single_scope"
            ),
            models.UniqueConstraint(fields=["department"], condition=Q(department__isnull=False), name="uq_rule_department"),
            models.UniqueConstraint(fields=["course"], condition=Q(course__isnull=False), name="uq_rule_course"),
            models.CheckConstraint(
                condition=Q(refresh_interval_seconds__lte=F("token_ttl_seconds")), name="ck_rule_refresh_le_ttl"
            ),
        ]


class AttendanceSession(TimeStampedModel):
    class Status(models.TextChoices):
        SCHEDULED = "SCHEDULED", "Scheduled"
        OPEN = "OPEN", "Open"
        CLOSED = "CLOSED", "Closed"
        CANCELLED = "CANCELLED", "Cancelled"

    course = models.ForeignKey("courses.Course", on_delete=models.PROTECT, related_name="sessions")
    lecturer = models.ForeignKey("lecturers.LecturerProfile", on_delete=models.PROTECT, related_name="sessions")
    title = models.CharField(max_length=200, blank=True)
    scheduled_start = models.DateTimeField()
    scheduled_end = models.DateTimeField()
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.SCHEDULED)
    opened_at = models.DateTimeField(null=True, blank=True)
    closed_at = models.DateTimeField(null=True, blank=True)
    late_after_minutes = models.PositiveSmallIntegerField(null=True, blank=True, help_text="Overrides the rule when set.")
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")

    class Meta:
        ordering = ["-scheduled_start"]
        indexes = [
            models.Index(fields=["course", "scheduled_start"]),
            models.Index(fields=["status"]),
        ]
        constraints = [
            models.CheckConstraint(condition=Q(scheduled_end__gt=F("scheduled_start")), name="ck_session_times"),
            # A course can only have one session accepting check-ins at a time.
            models.UniqueConstraint(fields=["course"], condition=Q(status="OPEN"), name="uq_one_open_session_per_course"),
        ]


class QRToken(TimeStampedModel):
    """Only the SHA-256 hash of the token is stored; the raw token exists only in the QR shown to students."""

    session = models.ForeignKey(AttendanceSession, on_delete=models.PROTECT, related_name="qr_tokens")
    token_hash = models.CharField(max_length=64, unique=True)
    expires_at = models.DateTimeField()
    revoked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = [models.Index(fields=["session", "expires_at"])]


class CheckInAttempt(TimeStampedModel):
    """Log of every check-in outcome, including rejections. Retention-limited (see privacy documentation)."""

    class Outcome(models.TextChoices):
        ACCEPTED = "ACCEPTED", "Accepted"
        EXPIRED = "EXPIRED", "Expired token"
        INVALID = "INVALID", "Invalid token"
        DUPLICATE = "DUPLICATE", "Duplicate"
        NOT_ENROLLED = "NOT_ENROLLED", "Not enrolled"
        CLOSED = "CLOSED", "Session not open"
        DEVICE_MISMATCH = "DEVICE_MISMATCH", "Device mismatch"
        DEVICE_IN_USE = "DEVICE_IN_USE", "Device already in use"

    session = models.ForeignKey(AttendanceSession, null=True, blank=True, on_delete=models.PROTECT, related_name="attempts")
    student = models.ForeignKey("students.StudentProfile", null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    outcome = models.CharField(max_length=20, choices=Outcome.choices)
    metadata = models.JSONField(default=dict, blank=True)

    class Meta:
        indexes = [models.Index(fields=["session", "outcome"]), models.Index(fields=["student", "created_at"])]
