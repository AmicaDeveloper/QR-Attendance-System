from django.core.management.base import BaseCommand

from apps.attendance.services import close_expired_sessions


class Command(BaseCommand):
    help = "Close attendance sessions left open past their scheduled end (run periodically, e.g. every 10 minutes)."

    def handle(self, *args, **options):
        self.stdout.write(f"Closed {close_expired_sessions()} expired session(s).")
