from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.db import models
from django.db.models import Q
from django.utils import timezone

from apps.core.models import TimeStampedModel


class RoleCode(models.TextChoices):
    SUPER_ADMIN = "SUPER_ADMIN", "Super Administrator"
    ACADEMIC_ADMIN = "ACADEMIC_ADMIN", "Academic / Department Administrator"
    LECTURER = "LECTURER", "Lecturer"
    STUDENT = "STUDENT", "Student"
    AUDIT_REVIEWER = "AUDIT_REVIEWER", "Privacy / Audit Reviewer"


class UserManager(BaseUserManager):
    use_in_migrations = True

    def _create(self, email, password, **extra):
        if not email:
            raise ValueError("Email is required.")
        user = self.model(email=self.normalize_email(email).lower(), **extra)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_user(self, email, password=None, **extra):
        extra.setdefault("is_staff", False)
        extra.setdefault("is_superuser", False)
        return self._create(email, password, **extra)

    def create_superuser(self, email, password=None, **extra):
        extra.setdefault("is_staff", True)
        extra.setdefault("is_superuser", True)
        return self._create(email, password, **extra)


class User(AbstractBaseUser, PermissionsMixin, TimeStampedModel):
    email = models.EmailField(unique=True)
    full_name = models.CharField(max_length=150)
    phone = models.CharField(max_length=30, blank=True)
    # Optional sign-in name (administrators can choose one). Stored lowercase; null when unset.
    username = models.CharField(max_length=30, unique=True, null=True, blank=True)
    bio = models.TextField(max_length=500, blank=True)
    # Profile photo, resized server-side to a small JPEG and stored as a data URL (no file storage needed).
    avatar = models.TextField(blank=True)
    # Set when the user chooses their own password; until then role default passwords may still apply.
    password_changed_at = models.DateTimeField(null=True, blank=True)
    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)
    must_change_password = models.BooleanField(default=False)
    failed_login_count = models.PositiveSmallIntegerField(default=0)
    locked_until = models.DateTimeField(null=True, blank=True)

    objects = UserManager()
    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["full_name"]

    class Meta:
        ordering = ["full_name"]

    def __str__(self):
        return f"{self.full_name} <{self.email}>"

    @property
    def is_locked(self):
        return bool(self.locked_until and self.locked_until > timezone.now())

    def has_role(self, code):
        return self.user_roles.filter(role__code=code).exists()


class Role(models.Model):
    code = models.CharField(max_length=20, unique=True, choices=RoleCode.choices)
    description = models.CharField(max_length=200, blank=True)

    def __str__(self):
        return self.code


class UserRole(TimeStampedModel):
    """Role assignment; department scopes an ACADEMIC_ADMIN (null = unscoped)."""

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="user_roles")
    role = models.ForeignKey(Role, on_delete=models.PROTECT, related_name="assignments")
    department = models.ForeignKey(
        "departments.Department", null=True, blank=True, on_delete=models.PROTECT, related_name="role_assignments"
    )
    assigned_by = models.ForeignKey(
        User, null=True, blank=True, on_delete=models.PROTECT, related_name="roles_granted"
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "role", "department"], name="uq_userrole_scoped"),
            models.UniqueConstraint(
                fields=["user", "role"], condition=Q(department__isnull=True), name="uq_userrole_unscoped"
            ),
        ]
        indexes = [models.Index(fields=["user", "role"])]

    def __str__(self):
        return f"{self.user_id}:{self.role_id}"
