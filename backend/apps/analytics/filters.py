"""Shared dashboard filters. Date filters use the session's scheduled start (Africa/Kampala), so a day means a local day."""
import uuid
from dataclasses import dataclass
from datetime import datetime, time, timedelta

from django.db.models import Q
from django.utils import timezone
from django.utils.dateparse import parse_date, parse_datetime
from rest_framework.exceptions import ValidationError


def _uuid(params, name):
    value = params.get(name)
    if not value:
        return None
    try:
        return uuid.UUID(value)
    except ValueError:
        raise ValidationError({name: "Must be a valid id."})


def _bound(params, name, end):
    value = params.get(name)
    if not value:
        return None
    day = parse_date(value) if len(value) == 10 else None
    if day:
        start = timezone.make_aware(datetime.combine(day, time.min))
        return (start + timedelta(days=1), "lt") if end else (start, "gte")
    dt = parse_datetime(value)
    if dt is None:
        raise ValidationError({name: "Use YYYY-MM-DD or an ISO 8601 date-time."})
    if timezone.is_naive(dt):
        dt = timezone.make_aware(dt)
    return (dt, "lte" if end else "gte")


@dataclass
class Filters:
    date_from: tuple | None
    date_to: tuple | None
    course: uuid.UUID | None
    semester: uuid.UUID | None
    department: uuid.UUID | None
    programme: uuid.UUID | None

    def _q(self, prefix_session, prefix_course, prefix_student):
        q = Q()
        for bound in (self.date_from, self.date_to):
            if bound:
                q &= Q(**{f"{prefix_session}scheduled_start__{bound[1]}": bound[0]})
        if self.course:
            q &= Q(**{f"{prefix_course}id": self.course})
        if self.semester:
            q &= Q(**{f"{prefix_course}semester_id": self.semester})
        if self.department:
            q &= Q(**{f"{prefix_course}department_id": self.department})
        if self.programme and prefix_student:
            q &= Q(**{f"{prefix_student}programme_id": self.programme})
        return q

    def for_records(self):
        return self._q("session__", "course__", "student__")

    def for_sessions(self):
        return self._q("", "course__", None)

    def echo(self):
        return {"date_from": self.date_from[0] if self.date_from else None, "date_to": self.date_to[0] if self.date_to else None,
                "course": self.course, "semester": self.semester, "department": self.department, "programme": self.programme}


def parse_params(params):
    """Parse filters from any mapping (query params or stored job parameters)."""
    return Filters(_bound(params, "date_from", False), _bound(params, "date_to", True), _uuid(params, "course"),
                   _uuid(params, "semester"), _uuid(params, "department"), _uuid(params, "programme"))


def parse(request):
    return parse_params(request.query_params)
