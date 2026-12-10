"""Apply the data-retention settings. Run daily (e.g. a Render cron job).

Purged: check-in attempt logs, QR token hashes of finished sessions, old notifications, expired report files.
Never purged here: audit events and attendance revision history (append-only by design) and attendance records themselves
(their retention period is an institutional decision that must be set and approved before any deletion is automated)."""
from datetime import timedelta

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.audit_logs.models import AuditEvent


class Command(BaseCommand):
    help = "Delete data older than the configured retention periods."

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true", help="Report what would be deleted without deleting.")

    def handle(self, *args, dry_run=False, **options):
        from apps.notifications.models import Notification
        from apps.qr_sessions.models import CheckInAttempt, QRToken

        now = timezone.now()
        plan = {
            "check_in_attempts": CheckInAttempt.objects.filter(created_at__lt=now - timedelta(days=settings.RETENTION_CHECKIN_ATTEMPT_DAYS)),
            "qr_tokens": QRToken.objects.filter(created_at__lt=now - timedelta(days=settings.RETENTION_QR_TOKEN_DAYS)).exclude(session__status="OPEN"),
            "notifications": Notification.objects.filter(created_at__lt=now - timedelta(days=settings.RETENTION_NOTIFICATION_DAYS)),
        }
        counts = {}
        for name, qs in plan.items():
            counts[name] = qs.count() if dry_run else qs.delete()[0]
        if not dry_run:
            call_command("purge_expired_exports", stdout=self.stdout)
            AuditEvent.objects.create(actor_label="system", action="RETENTION_PURGE", metadata=counts)
        self.stdout.write(("Would delete " if dry_run else "Deleted ") + ", ".join(f"{v} {k.replace('_', ' ')}" for k, v in counts.items()))
