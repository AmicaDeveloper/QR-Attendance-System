from django.db import models

from apps.core.models import TimeStampedModel


class Programme(TimeStampedModel):
    class Level(models.TextChoices):
        CERTIFICATE = "CERTIFICATE", "Certificate"
        DIPLOMA = "DIPLOMA", "Diploma"
        BACHELOR = "BACHELOR", "Bachelor's"
        POSTGRAD_DIPLOMA = "PG_DIPLOMA", "Postgraduate Diploma"
        MASTERS = "MASTERS", "Master's"
        DOCTORATE = "DOCTORATE", "Doctorate"

    name = models.CharField(max_length=200)
    code = models.CharField(max_length=20, unique=True)
    department = models.ForeignKey("departments.Department", on_delete=models.PROTECT, related_name="programmes")
    duration_years = models.PositiveSmallIntegerField(default=3)
    qualification_level = models.CharField(max_length=20, choices=Level.choices, default=Level.BACHELOR)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]
        constraints = [models.CheckConstraint(condition=models.Q(duration_years__gte=1), name="ck_programme_duration")]

    def __str__(self):
        return self.code
