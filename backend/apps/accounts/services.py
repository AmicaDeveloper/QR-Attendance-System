import functools
from datetime import timedelta

from django.conf import settings
from django.contrib.auth.hashers import check_password, make_password
from django.contrib.auth.tokens import default_token_generator
from django.core.mail import send_mail
from django.db.models import F
from django.utils import timezone
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken

from apps.audit_logs import services as audit
from apps.audit_logs.models import AuditEvent

from .models import User


DEFAULT_STUDENT_PASSWORD = "student123"
DEFAULT_STAFF_PASSWORD = "staff123"
DEFAULT_ADMIN_PASSWORD = "AdminPass12345!"


@functools.cache
def _dummy_hash():
    return make_password("not-a-real-password")


def authenticate(request, email, password):
    """Validate credentials with lockout. Accepts:
    - Student Registration Number (e.g. KU0049922023 or ku0049922025) + student123
    - Lecturer Staff ID (e.g. STAFF001, LEC/001) + staff123
    - User email (e.g. admin@ku.ac.ug for administrators, or 'admin') + AdminPass12345!
    Returns the user or None; never reveals why it failed.
    """
    from apps.students.models import StudentProfile
    from apps.lecturers.models import LecturerProfile
    from apps.accounts.models import RoleCode
    from django.db.models import Q

    identifier = (email or "").strip()
    raw_password = (password or "")
    user = None
    is_student = False
    is_lecturer = False

    # 1. Check if identifier matches a student registration number (case-insensitive)
    student = StudentProfile.objects.filter(registration_number__iexact=identifier).select_related("user").first()
    if student:
        user = student.user
        is_student = True

    # 2. Check if identifier matches a lecturer staff ID (case-insensitive)
    if user is None:
        lecturer = LecturerProfile.objects.filter(staff_id__iexact=identifier).select_related("user").first()
        if lecturer:
            user = lecturer.user
            is_lecturer = True

    # 3. Check if identifier matches a username or an email address
    if user is None:
        ident = identifier.lower()
        user = (
            User.objects.filter(username__iexact=ident).first()
            or User.objects.filter(email__iexact=ident).first()
        )
        # Legacy alias: "admin" / "admin@ku.ac.ug" reach the seeded administrator until they pick their own username.
        if user is None and ident in ("admin", "admin@ku.ac.ug"):
            user = (
                User.objects.filter(user_roles__role__code=RoleCode.SUPER_ADMIN, username__isnull=True)
                .order_by("created_at")
                .first()
            )

    if user is None:
        check_password(raw_password, _dummy_hash())  # keep timing similar for unknown accounts
        audit.record(action="LOGIN_FAILED", request=request, actor_label=identifier, outcome=AuditEvent.Outcome.FAILURE,
                     metadata={"reason": "unknown_account"})
        return None

    # Detect student or lecturer profile if matched by email
    if not is_student and hasattr(user, "student_profile"):
        is_student = True
    if not is_lecturer and hasattr(user, "lecturer_profile"):
        is_lecturer = True
    is_admin = user.has_role(RoleCode.SUPER_ADMIN) or user.email.lower() == "admin@ku.ac.ug"

    # Password check: standard check_password OR role-specific standardized default passwords
    password_valid = False
    if user.check_password(raw_password):
        password_valid = True
    elif is_student and raw_password == DEFAULT_STUDENT_PASSWORD:
        user.set_password(DEFAULT_STUDENT_PASSWORD)
        user.is_active = True
        user.must_change_password = False
        user.save(update_fields=["password", "is_active", "must_change_password"])
        password_valid = True
    elif is_lecturer and raw_password == DEFAULT_STAFF_PASSWORD:
        user.set_password(DEFAULT_STAFF_PASSWORD)
        user.is_active = True
        user.must_change_password = False
        user.save(update_fields=["password", "is_active", "must_change_password"])
        password_valid = True
    elif is_admin and user.password_changed_at is None and raw_password == DEFAULT_ADMIN_PASSWORD:
        # The seeded default only works until the administrator chooses their own password.
        user.set_password(DEFAULT_ADMIN_PASSWORD)
        user.is_active = True
        user.failed_login_count = 0
        user.locked_until = None
        user.must_change_password = False
        user.save(update_fields=["password", "is_active", "failed_login_count", "locked_until", "must_change_password"])
        password_valid = True

    if not user.is_active or user.is_locked:
        check_password(raw_password, _dummy_hash())
        audit.record(action="LOGIN_DENIED", request=request, actor=user, outcome=AuditEvent.Outcome.DENIED,
                     metadata={"reason": "inactive" if not user.is_active else "locked"})
        return None

    if not password_valid:
        User.objects.filter(pk=user.pk).update(failed_login_count=F("failed_login_count") + 1)
        user.refresh_from_db(fields=["failed_login_count"])
        audit.record(action="LOGIN_FAILED", request=request, actor=user, outcome=AuditEvent.Outcome.FAILURE,
                     metadata={"reason": "bad_password", "failed_count": user.failed_login_count})
        if user.failed_login_count >= settings.LOGIN_MAX_FAILED_ATTEMPTS:
            until = timezone.now() + timedelta(minutes=settings.LOGIN_LOCKOUT_MINUTES)
            User.objects.filter(pk=user.pk).update(failed_login_count=0, locked_until=until)
            audit.record(action="ACCOUNT_LOCKED", request=request, actor=user, outcome=AuditEvent.Outcome.DENIED,
                         target=user, metadata={"locked_until": until.isoformat()})
        return None

    User.objects.filter(pk=user.pk).update(failed_login_count=0, locked_until=None, last_login=timezone.now())
    user.refresh_from_db()
    audit.record(action="LOGIN_SUCCESS", request=request, actor=user)
    return user


def revoke_all_refresh_tokens(user):
    for token in OutstandingToken.objects.filter(user=user):
        BlacklistedToken.objects.get_or_create(token=token)


def send_password_reset_email(user, *, setup=False):
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    token = default_token_generator.make_token(user)
    link = f"{settings.FRONTEND_URL.rstrip('/')}/reset-password?uid={uid}&token={token}"
    subject = "Set up your attendance account" if setup else "Reset your password"
    send_mail(
        subject,
        f"Hello {user.full_name},\n\nUse this link to {'set your password' if setup else 'reset your password'}:\n{link}\n\n"
        "If you did not expect this message, ignore it. This is a proposed system and the link expires.",
        settings.DEFAULT_FROM_EMAIL,
        [user.email],
    )


def queue_setup_email(user):
    """Send the account-setup link after the surrounding transaction commits (dropped on rollback)."""
    from django.db import transaction

    from .tasks import send_setup_email_task

    transaction.on_commit(lambda: send_setup_email_task.delay(str(user.pk)))


def create_account(*, email, full_name, phone, role_code, actor=None, password=None):
    """Create a user with standardized role initial password or provided password; students use student123, lecturers use staff123."""
    from .models import Role, RoleCode, UserRole

    if not password:
        if role_code == RoleCode.STUDENT:
            password = DEFAULT_STUDENT_PASSWORD
        elif role_code == RoleCode.LECTURER:
            password = DEFAULT_STAFF_PASSWORD
        elif role_code == RoleCode.SUPER_ADMIN:
            password = DEFAULT_ADMIN_PASSWORD
        else:
            password = DEFAULT_STAFF_PASSWORD

    user = User(email=email.strip().lower(), full_name=full_name, phone=phone or "", must_change_password=False)
    user.set_password(password)
    user.save()
    UserRole.objects.create(user=user, role=Role.objects.get(code=role_code), assigned_by=actor)
    return user


AVATAR_MAX_BYTES = 5 * 1024 * 1024
AVATAR_SIZE = 256


def build_avatar_data_url(uploaded):
    """Validate an uploaded image and return a small square JPEG as a data URL.

    The file is decoded and re-encoded server-side, so whatever the client sent (wrong extension,
    embedded scripts, huge dimensions) never reaches storage or other users.
    """
    import base64
    import io

    from PIL import Image, ImageOps, UnidentifiedImageError
    from rest_framework.exceptions import ValidationError

    if uploaded.size > AVATAR_MAX_BYTES:
        raise ValidationError({"image": "The photo must be 5 MB or smaller."})
    try:
        probe = Image.open(uploaded)
        probe.verify()
        uploaded.seek(0)
        image = Image.open(uploaded)
        if image.format not in ("JPEG", "PNG", "WEBP"):
            raise ValidationError({"image": "Use a JPEG, PNG or WebP photo."})
        if image.width * image.height > 50_000_000:
            raise ValidationError({"image": "This photo is too large. Use a smaller image."})
        image = ImageOps.exif_transpose(image).convert("RGB")
    except ValidationError:
        raise
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError):
        raise ValidationError({"image": "This file is not a valid image."})
    image = ImageOps.fit(image, (AVATAR_SIZE, AVATAR_SIZE), method=Image.LANCZOS, centering=(0.5, 0.4))
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", quality=82, optimize=True)
    return "data:image/jpeg;base64," + base64.b64encode(buffer.getvalue()).decode("ascii")
