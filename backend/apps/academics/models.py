from django.db import models
from django.db.models import F, Q

from apps.core.models import TimeStampedModel


class AcademicYear(TimeStampedModel):
    label = models.CharField(max_length=9, unique=True, help_text="e.g. 2026/2027")
    start_date = models.DateField()
    end_date = models.DateField()
    is_active = models.BooleanField(default=False)

    class Meta:
        ordering = ["-start_date"]
        constraints = [
            models.CheckConstraint(condition=Q(end_date__gt=F("start_date")), name="ck_year_dates"),
            models.UniqueConstraint(fields=["is_active"], condition=Q(is_active=True), name="uq_one_active_year"),
        ]

    def __str__(self):
        return self.label


class Semester(TimeStampedModel):
    academic_year = models.ForeignKey(AcademicYear, on_delete=models.PROTECT, related_name="semesters")
    number = models.PositiveSmallIntegerField()
    start_date = models.DateField()
    end_date = models.DateField()
    registration_start = models.DateField(null=True, blank=True)
    registration_end = models.DateField(null=True, blank=True)
    is_active = models.BooleanField(default=False)

    class Meta:
        ordering = ["-start_date"]
        constraints = [
            models.UniqueConstraint(fields=["academic_year", "number"], name="uq_semester_year_number"),
            models.CheckConstraint(condition=Q(end_date__gt=F("start_date")), name="ck_semester_dates"),
            models.CheckConstraint(condition=Q(number__gte=1), name="ck_semester_number"),
            models.UniqueConstraint(fields=["is_active"], condition=Q(is_active=True), name="uq_one_active_semester"),
        ]

    def __str__(self):
        return f"{self.academic_year} S{self.number}"
