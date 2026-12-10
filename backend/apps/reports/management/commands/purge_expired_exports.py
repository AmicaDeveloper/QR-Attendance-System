from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.reports.models import ReportExport


class Command(BaseCommand):
    help = "Delete generated report files past their retention time (they contain personal data). Run at least hourly."

    def handle(self, *args, **options):
        n = 0
        for job in ReportExport.objects.filter(expires_at__lt=timezone.now()).exclude(file=""):
            job.file.delete(save=False)
            job.file = None
            job.save(update_fields=["file", "updated_at"])
            n += 1
        self.stdout.write(f"Removed {n} expired export file(s).")
