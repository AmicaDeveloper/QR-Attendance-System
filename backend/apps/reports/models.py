from django.conf import settings
from django.db import models

from apps.core.models import TimeStampedModel


class _Job(TimeStampedModel):
    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        RUNNING = "RUNNING", "Running"
        DONE = "DONE", "Done"
        FAILED = "FAILED", "Failed"

    requested_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    error = models.CharField(max_length=500, blank=True)

    class Meta:
        abstract = True


class ReportExport(_Job):
    report_type = models.CharField(max_length=40)
    file_format = models.CharField(max_length=5, default="PDF")
    parameters = models.JSONField(default=dict, blank=True)
    file = models.FileField(upload_to="exports/%Y/%m/", null=True, blank=True)  # removed after EXPORT_RETENTION_HOURS (personal data)
    row_count = models.PositiveIntegerField(default=0)
    file_size = models.PositiveIntegerField(default=0)
    expires_at = models.DateTimeField(null=True, blank=True)
