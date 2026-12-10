"""Attendance rule resolution: course rule > department rule > global rule > settings defaults."""
from dataclasses import dataclass

from django.conf import settings

from .models import AttendanceRule

FIELDS = ("late_after_minutes", "token_ttl_seconds", "token_grace_seconds", "refresh_interval_seconds",
          "low_attendance_threshold", "correction_window_days")


@dataclass(frozen=True)
class Rule:
    late_after_minutes: int
    token_ttl_seconds: int
    token_grace_seconds: int
    refresh_interval_seconds: int
    low_attendance_threshold: int
    correction_window_days: int


def resolve_rule(course):
    row = (
        AttendanceRule.objects.filter(course=course).first()
        or AttendanceRule.objects.filter(department_id=course.department_id).first()
        or AttendanceRule.objects.filter(course__isnull=True, department__isnull=True).order_by("created_at").first()
    )
    if row is not None:
        return Rule(**{f: getattr(row, f) for f in FIELDS})
    d = settings.ATTENDANCE_DEFAULTS
    return Rule(**{f: d[f.upper()] for f in FIELDS})


class RuleResolver:
    """Resolves rules for many courses with a single query (avoids one lookup per course in dashboards)."""

    def __init__(self):
        rows = list(AttendanceRule.objects.all().order_by("created_at"))
        self.by_course = {r.course_id: r for r in rows if r.course_id}
        self.by_department = {r.department_id: r for r in rows if r.department_id}
        self.global_row = next((r for r in rows if not r.course_id and not r.department_id), None)

    def rule(self, course_id, department_id):
        row = self.by_course.get(course_id) or self.by_department.get(department_id) or self.global_row
        if row is not None:
            return Rule(**{f: getattr(row, f) for f in FIELDS})
        d = settings.ATTENDANCE_DEFAULTS
        return Rule(**{f: d[f.upper()] for f in FIELDS})

    def thresholds(self, course_ids):
        """{course_id: low_attendance_threshold} using one query for the course departments."""
        from apps.courses.models import Course

        depts = dict(Course.objects.filter(pk__in=set(course_ids)).values_list("pk", "department_id"))
        return {cid: self.rule(cid, depts.get(cid)).low_attendance_threshold for cid in course_ids}
