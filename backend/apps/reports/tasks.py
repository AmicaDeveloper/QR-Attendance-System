import logging
from datetime import timedelta

from celery import shared_task
from django.conf import settings
from django.core.files.base import ContentFile
from django.utils import timezone
from rest_framework.exceptions import APIException

from apps.audit_logs import services as audit
from apps.core.csv_import import flatten

from . import services
from .models import ReportExport

log = logging.getLogger(__name__)


@shared_task
def generate_export_task(job_id):
    job = ReportExport.objects.select_related("requested_by").get(pk=job_id)
    job.status = ReportExport.Status.RUNNING
    job.save(update_fields=["status", "updated_at"])
    try:
        out = services.generate(job.requested_by, job.report_type, job.parameters, job.file_format.lower())
        job.file.save(out.filename, ContentFile(out.content), save=False)
        job.row_count, job.file_size = out.report.row_count, len(out.content)
        job.expires_at = timezone.now() + timedelta(hours=settings.EXPORT_RETENTION_HOURS)
        job.status, job.error = ReportExport.Status.DONE, ""
        audit.record(action="REPORT_EXPORTED", actor=job.requested_by, target=job,
                     metadata={"report": job.report_type, "output": job.file_format, "rows": job.row_count, "bytes": job.file_size,
                               "reference": out.reference, "async": True})
    except APIException as exc:
        job.status, job.error = ReportExport.Status.FAILED, "; ".join(flatten(exc.detail))[:500]
    except Exception:  # noqa: BLE001 - never leak internals to the user
        log.exception("Report export %s failed", job_id)
        job.status, job.error = ReportExport.Status.FAILED, "Report generation failed."
    job.save()
    return str(job.pk)
