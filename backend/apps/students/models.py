from django.conf import settings
from django.db import models

from apps.core.models import TimeStampedModel


class StudentProfile(TimeStampedModel):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="student_profile")
    registration_number = models.CharField(max_length=40, unique=True)
    student_no = models.CharField(max_length=60, unique=True, null=True, blank=True)
    device_id = models.CharField(max_length=128, null=True, blank=True, db_index=True)
    device_info = models.CharField(max_length=255, null=True, blank=True)
    device_registered_at = models.DateTimeField(null=True, blank=True)
    programme = models.ForeignKey("programmes.Programme", on_delete=models.PROTECT, related_name="students")
    department = models.ForeignKey("departments.Department", on_delete=models.PROTECT, related_name="students")
    year_of_study = models.PositiveSmallIntegerField(default=1)
    intake_year = models.ForeignKey("academics.AcademicYear", null=True, blank=True, on_delete=models.PROTECT, related_name="+")

    class Meta:
        ordering = ["registration_number"]
        indexes = [models.Index(fields=["department", "programme"])]
        constraints = [models.CheckConstraint(condition=models.Q(year_of_study__gte=1), name="ck_student_year")]

    def __str__(self):
        return self.registration_number
