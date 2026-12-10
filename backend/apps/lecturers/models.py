from django.conf import settings
from django.db import models

from apps.core.models import TimeStampedModel


class LecturerProfile(TimeStampedModel):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="lecturer_profile")
    staff_id = models.CharField(max_length=40, unique=True)
    department = models.ForeignKey("departments.Department", on_delete=models.PROTECT, related_name="lecturers")

    class Meta:
        ordering = ["staff_id"]

    def __str__(self):
        return self.staff_id
