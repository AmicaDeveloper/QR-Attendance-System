import re

from django.contrib.auth.password_validation import validate_password
from rest_framework import serializers

from apps.departments.models import Department

from .models import RoleCode, User, UserRole


USERNAME_RE = re.compile(r"^[a-z0-9._-]+$")


class RoleAssignmentSerializer(serializers.Serializer):
    role = serializers.ChoiceField(choices=RoleCode.choices)
    department = serializers.PrimaryKeyRelatedField(queryset=Department.objects.all(), required=False, allow_null=True)

    def validate(self, attrs):
        role, dept = attrs["role"], attrs.get("department")
        if role == RoleCode.ACADEMIC_ADMIN and dept is None:
            raise serializers.ValidationError({"department": "A department is required for Academic Administrators."})
        if role != RoleCode.ACADEMIC_ADMIN and dept is not None:
            raise serializers.ValidationError({"department": "Only Academic Administrator roles are department-scoped."})
        return attrs


class UserRoleReadSerializer(serializers.ModelSerializer):
    role = serializers.CharField(source="role.code")

    class Meta:
        model = UserRole
        fields = ["role", "department"]


class UserSerializer(serializers.ModelSerializer):
    roles = UserRoleReadSerializer(source="user_roles", many=True, read_only=True)
    is_locked = serializers.BooleanField(read_only=True)

    class Meta:
        model = User
        fields = ["id", "email", "full_name", "phone", "is_active", "is_locked", "must_change_password", "last_login", "created_at", "roles"]
        read_only_fields = fields


class ProfileSerializer(UserSerializer):
    """Own profile. Everyone may edit full_name, phone and bio; only administrators may change username and email."""

    username = serializers.CharField(required=False, allow_blank=True, allow_null=True, max_length=30)
    bio = serializers.CharField(required=False, allow_blank=True, max_length=500)

    student_id = serializers.SerializerMethodField()
    student_registration_number = serializers.SerializerMethodField()
    student_number = serializers.SerializerMethodField()
    lecturer_id = serializers.SerializerMethodField()
    lecturer_staff_id = serializers.SerializerMethodField()

    class Meta(UserSerializer.Meta):
        fields = UserSerializer.Meta.fields + [
            "student_id", "student_registration_number", "student_number",
            "lecturer_id", "lecturer_staff_id",
            "username", "bio", "avatar",
        ]
        read_only_fields = [f for f in fields if f not in ("full_name", "phone", "bio", "username", "email")]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        user = self.instance
        if user is not None and not (user.is_superuser or user.has_role(RoleCode.SUPER_ADMIN)):
            self.fields["username"].read_only = True
            self.fields["email"].read_only = True

    def validate_email(self, value):
        value = value.strip().lower()
        if User.objects.filter(email__iexact=value).exclude(pk=self.instance.pk).exists():
            raise serializers.ValidationError("A user with this email already exists.")
        return value

    def validate_username(self, value):
        value = (value or "").strip().lower()
        if not value:
            return None
        if len(value) < 3:
            raise serializers.ValidationError("Use at least 3 characters.")
        if not USERNAME_RE.match(value):
            raise serializers.ValidationError("Use letters, numbers, dots, dashes and underscores only (no spaces or @).")
        # A username must never shadow another sign-in identifier (student Reg. No., staff No.) or another account.
        from apps.lecturers.models import LecturerProfile
        from apps.students.models import StudentProfile

        taken = (
            User.objects.filter(username__iexact=value).exclude(pk=self.instance.pk).exists()
            or StudentProfile.objects.filter(registration_number__iexact=value).exists()
            or LecturerProfile.objects.filter(staff_id__iexact=value).exists()
        )
        if taken:
            raise serializers.ValidationError("This username is not available.")
        return value

    def get_student_id(self, obj) -> str | None:
        p = getattr(obj, "student_profile", None)
        return str(p.pk) if p else None

    def get_student_registration_number(self, obj) -> str | None:
        p = getattr(obj, "student_profile", None)
        return p.registration_number if p else None

    def get_student_number(self, obj) -> str | None:
        p = getattr(obj, "student_profile", None)
        return getattr(p, "student_no", None) if p else None

    def get_lecturer_id(self, obj) -> str | None:
        p = getattr(obj, "lecturer_profile", None)
        return str(p.pk) if p else None

    def get_lecturer_staff_id(self, obj) -> str | None:
        p = getattr(obj, "lecturer_profile", None)
        return p.staff_id if p else None


class UserCreateSerializer(serializers.ModelSerializer):
    roles = RoleAssignmentSerializer(many=True, required=False)

    class Meta:
        model = User
        fields = ["email", "full_name", "phone", "roles"]

    def validate_email(self, value):
        value = value.strip().lower()
        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError("A user with this email already exists.")
        return value


class UserUpdateSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ["email", "full_name", "phone"]

    def validate_email(self, value):
        value = value.strip().lower()
        if User.objects.filter(email__iexact=value).exclude(pk=self.instance.pk).exists():
            raise serializers.ValidationError("A user with this email already exists.")
        return value


class LoginSerializer(serializers.Serializer):
    email = serializers.CharField(max_length=255, trim_whitespace=True)  # Accepts email, student Reg. No. or lecturer Staff ID
    password = serializers.CharField(trim_whitespace=False, write_only=True)


class PasswordResetRequestSerializer(serializers.Serializer):
    email = serializers.EmailField()


class PasswordResetConfirmSerializer(serializers.Serializer):
    uid = serializers.CharField()
    token = serializers.CharField()
    new_password = serializers.CharField(trim_whitespace=False, write_only=True)


class ChangePasswordSerializer(serializers.Serializer):
    old_password = serializers.CharField(trim_whitespace=False, write_only=True)
    new_password = serializers.CharField(trim_whitespace=False, write_only=True)

    def validate(self, attrs):
        user = self.context["request"].user
        if not user.check_password(attrs["old_password"]):
            raise serializers.ValidationError({"old_password": "Current password is incorrect."})
        validate_password(attrs["new_password"], user)
        return attrs
