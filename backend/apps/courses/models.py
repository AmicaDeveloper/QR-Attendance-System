from django.db import models
from django.db.models import Q

from apps.core.models import TimeStampedModel


class Course(TimeStampedModel):
    code = models.CharField(max_length=20)
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    credit_units = models.PositiveSmallIntegerField(default=3)
    department = models.ForeignKey("departments.Department", on_delete=models.PROTECT, related_name="courses")
    programme = models.ForeignKey("programmes.Programme", on_delete=models.PROTECT, related_name="courses")
    year_of_study = models.PositiveSmallIntegerField(default=1)
    semester = models.ForeignKey("academics.Semester", on_delete=models.PROTECT, related_name="courses")
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["code"]
        constraints = [models.UniqueConstraint(fields=["code", "semester"], name="uq_course_code_semester")]
        indexes = [models.Index(fields=["department", "semester"])]

    def __str__(self):
        return f"{self.code} ({self.semester})"


class CourseAssignment(TimeStampedModel):
    course = models.ForeignKey(Course, on_delete=models.PROTECT, related_name="assignments")
    lecturer = models.ForeignKey("lecturers.LecturerProfile", on_delete=models.PROTECT, related_name="assignments")
    is_primary = models.BooleanField(default=True)
    ended_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["course", "lecturer"], condition=Q(ended_at__isnull=True), name="uq_active_course_lecturer"
            )
        ]
