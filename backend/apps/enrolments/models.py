from django.db import models

from apps.core.models import TimeStampedModel


class CourseEnrolment(TimeStampedModel):
    class Status(models.TextChoices):
        ACTIVE = "ACTIVE", "Active"
        DROPPED = "DROPPED", "Dropped"

    student = models.ForeignKey("students.StudentProfile", on_delete=models.PROTECT, related_name="enrolments")
    course = models.ForeignKey("courses.Course", on_delete=models.PROTECT, related_name="enrolments")
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.ACTIVE)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["student", "course"], name="uq_enrolment_student_course")]
        indexes = [models.Index(fields=["course", "status"])]
