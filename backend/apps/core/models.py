import uuid

from django.db import models


class TimeStampedModel(models.Model):
    """Abstract base: UUID primary key plus created/updated metadata."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class AppendOnlyModel(TimeStampedModel):
    """Rows may be inserted but never changed or removed (also enforced by DB triggers)."""

    class Meta:
        abstract = True

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise PermissionError(f"{self.__class__.__name__} records are append-only.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise PermissionError(f"{self.__class__.__name__} records cannot be deleted.")


class SiteBranding(TimeStampedModel):
    """Singleton institutional branding: logo, generated PWA icons, and loading/launching messages."""

    key = models.CharField(max_length=32, unique=True, default="default")
    logo = models.TextField(blank=True)
    icon_192 = models.TextField(blank=True)
    icon_512 = models.TextField(blank=True)
    loading_text = models.CharField(
        max_length=160,
        default="QR Attendance system loading, please wait...",
    )
    launching_text = models.CharField(
        max_length=160,
        default="QR Attendance system for Kampala University launching, please wait...",
    )
    slide_interval_seconds = models.PositiveSmallIntegerField(default=6)

    class Meta:
        verbose_name = "Site branding"
        verbose_name_plural = "Site branding"

    @classmethod
    def current(cls):
        obj, _ = cls.objects.get_or_create(key="default")
        return obj


class LoginSlide(TimeStampedModel):
    """Background slideshow image displayed behind the glassmorphic login card."""

    title = models.CharField(max_length=120, blank=True)
    image = models.TextField()
    sort_order = models.PositiveSmallIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["sort_order", "created_at"]

    def __str__(self):
        return self.title or f"Slide {self.sort_order}"
