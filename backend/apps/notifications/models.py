from django.conf import settings
from django.db import models

from apps.core.models import TimeStampedModel


class Notification(TimeStampedModel):
    class Type(models.TextChoices):
        ATTENDANCE_RECORDED = "ATTENDANCE_RECORDED", "Attendance recorded"
        QR_INVALID = "QR_INVALID", "Invalid or expired QR"
        DUPLICATE = "DUPLICATE", "Duplicate attendance"
        CORRECTION_SUBMITTED = "CORRECTION_SUBMITTED", "Correction submitted"
        CORRECTION_REVIEWED = "CORRECTION_REVIEWED", "Correction reviewed"
        ATTENDANCE_CORRECTED = "ATTENDANCE_CORRECTED", "Attendance corrected"
        SESSION_OPENED = "SESSION_OPENED", "Session opened"
        SESSION_CLOSED = "SESSION_CLOSED", "Session closed"
        COURSE_ASSIGNMENT = "COURSE_ASSIGNMENT", "Course assignment changed"
        LOW_ATTENDANCE = "LOW_ATTENDANCE", "Low attendance warning"
        ANNOUNCEMENT = "ANNOUNCEMENT", "Announcement"

    recipient = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications")
    type = models.CharField(max_length=25, choices=Type.choices)
    title = models.CharField(max_length=200)
    body = models.TextField(blank=True)
    payload = models.JSONField(default=dict, blank=True)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["recipient", "read_at"]), models.Index(fields=["recipient", "-created_at"])]


class Announcement(TimeStampedModel):
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    title = models.CharField(max_length=200)
    body = models.TextField()
    audience_role = models.CharField(max_length=20, blank=True)
    department = models.ForeignKey("departments.Department", null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    course = models.ForeignKey("courses.Course", null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    published_at = models.DateTimeField(null=True, blank=True)
    recipient_count = models.PositiveIntegerField(default=0)
