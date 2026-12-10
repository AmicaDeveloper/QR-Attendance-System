"""Single definition of attendance figures, reused by statistics, dashboards and reports.

attendance % = attended / (sessions - excused - pending review)
  attended = PRESENT + LATE + MANUAL_ENTRY   (manual fallback entries count the same as QR check-ins)
  excused absences and records pending review are left out of the denominator until resolved.
Only CLOSED sessions are counted, because absences are recorded when a session closes."""
from django.db.models import Count, Q

from .models import AttendanceStatus as S

ATTENDED = (S.PRESENT, S.LATE, S.MANUAL_ENTRY)


def rate(attended, excused, pending, total):
    denominator = total - excused - pending
    return round(100 * attended / denominator, 1) if denominator > 0 else None


def count_annotations():
    return {
        "total": Count("pk"),
        "present": Count("pk", filter=Q(status=S.PRESENT)),
        "late": Count("pk", filter=Q(status=S.LATE)),
        "manual_entry": Count("pk", filter=Q(status=S.MANUAL_ENTRY)),
        "excused": Count("pk", filter=Q(status=S.EXCUSED)),
        "absent": Count("pk", filter=Q(status=S.ABSENT)),
        "pending_review": Count("pk", filter=Q(status=S.PENDING_REVIEW)),
    }


def finish(row):
    """Add derived figures to a dict of counts."""
    row["attended"] = row["present"] + row["late"] + row["manual_entry"]
    row["rate"] = rate(row["attended"], row["excused"], row["pending_review"], row["total"])
    return row
