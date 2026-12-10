from django.core.management.base import BaseCommand

from apps.attendance.notify import warn_low_attendance


class Command(BaseCommand):
    help = "Notify students whose attendance in a course is below the threshold (at most once every 14 days per course)."

    def add_arguments(self, parser):
        parser.add_argument("--min-sessions", type=int, default=3)

    def handle(self, *args, min_sessions, **options):
        self.stdout.write(f"Sent {warn_low_attendance(min_sessions=min_sessions)} warning(s).")
