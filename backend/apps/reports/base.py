"""Report data model and display helpers shared by the PDF, Excel and JSON renderers."""
from dataclasses import dataclass, field
from datetime import timedelta

from django.utils import timezone

STATUS_LABEL = {"PRESENT": "Present", "LATE": "Late", "ABSENT": "Absent", "EXCUSED": "Excused", "PENDING_REVIEW": "Pending review",
                "MANUAL_ENTRY": "Manual entry", "NO_RECORD": "No record yet"}
METHOD_LABEL = {"QR": "QR scan", "MANUAL": "Manual entry", "SYSTEM": "System (at session close)"}
DEFINITION_NOTES = [
    "Attendance % = attended ÷ (records − excused − pending review). Attended = Present + Late + Manual entry.",
    "Only closed sessions are counted unless stated otherwise.",
]
DETAIL_LIMIT = 5000
PDF_DETAIL_LIMIT = 2000


@dataclass
class Table:
    title: str
    columns: list
    rows: list
    note: str = ""


@dataclass
class Report:
    type: str
    title: str
    period: str = ""
    info: list = field(default_factory=list)       # [(label, value)] about the subject of the report
    summary: list = field(default_factory=list)    # [(label, value)] headline figures
    tables: list = field(default_factory=list)
    notes: list = field(default_factory=list)
    signatures: list = field(default_factory=list)  # roles that sign the printed report

    @property
    def row_count(self):
        return sum(len(t.rows) for t in self.tables)

    def as_dict(self):
        return {"type": self.type, "title": self.title, "period": self.period, "info": [list(i) for i in self.info],
                "summary": [list(i) for i in self.summary], "notes": self.notes, "signatures": self.signatures,
                "tables": [{"title": t.title, "columns": t.columns, "rows": t.rows, "note": t.note} for t in self.tables]}


def pct(value):
    return f"{value:.1f}%" if value is not None else "—"


def fdate(value):
    return timezone.localtime(value).strftime("%d %b %Y") if value else "—"


def fdatetime(value):
    return timezone.localtime(value).strftime("%d %b %Y %H:%M") if value else "—"


def period_text(flt, extra=""):
    parts = []
    if flt.date_from:
        parts.append(f"from {fdate(flt.date_from[0])}")
    if flt.date_to:
        end = flt.date_to[0] - timedelta(days=1) if flt.date_to[1] == "lt" else flt.date_to[0]
        parts.append(f"to {fdate(end)}")
    text = (" ".join(parts)[:1].upper() + " ".join(parts)[1:]) if parts else "All recorded sessions"
    return f"{text}{'; ' + extra if extra else ''}"


def summary_rows(s):
    return [("Sessions counted", s["sessions"]), ("Records", s["total"]), ("Present", s["present"]), ("Late", s["late"]),
            ("Manual entry", s["manual_entry"]), ("Excused", s["excused"]), ("Absent", s["absent"]),
            ("Pending review", s["pending_review"]), ("Attended", s["attended"]), ("Attendance percentage", pct(s["rate"]))]


COUNT_HEADS = ["Present", "Late", "Manual", "Excused", "Absent", "Pending", "Attended", "Rate"]


def count_cells(r):
    return [r["present"], r["late"], r["manual_entry"], r["excused"], r["absent"], r["pending_review"], r["attended"], pct(r["rate"])]
