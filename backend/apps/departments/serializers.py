from rest_framework import serializers

from apps.accounts.models import RoleCode, UserRole

from .models import Department


class DepartmentSerializer(serializers.ModelSerializer):
    """Full serializer (super admin). `admin` can only be set on update, once the department exists."""

    programme_count = serializers.SerializerMethodField()
    course_count = serializers.SerializerMethodField()

    class Meta:
        model = Department
        fields = ["id", "name", "code", "description", "admin", "is_active", "programme_count", "course_count", "created_at", "updated_at"]
        read_only_fields = ["id", "created_at", "updated_at"]

    def get_programme_count(self, obj) -> int:
        return getattr(obj, "programme_count", None) if hasattr(obj, "programme_count") else obj.programmes.count()

    def get_course_count(self, obj) -> int:
        return getattr(obj, "course_count", None) if hasattr(obj, "course_count") else obj.courses.count()

    def validate_name(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Enter a department name.")
        return value

    def validate_code(self, value):
        value = value.strip().upper()
        if not value:
            raise serializers.ValidationError("Enter a department code.")
        qs = Department.objects.filter(code__iexact=value)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("A department with this code already exists.")
        return value

    def validate_admin(self, user):
        if user is None:
            return user
        if self.instance is None:
            raise serializers.ValidationError("Assign the administrator after the department is created.")
        if not UserRole.objects.filter(user=user, role__code=RoleCode.ACADEMIC_ADMIN, department=self.instance).exists():
            raise serializers.ValidationError("User must hold the Academic Administrator role for this department.")
        return user


class DepartmentLimitedSerializer(DepartmentSerializer):
    """Academic administrators may edit descriptive fields of their own department only."""

    class Meta(DepartmentSerializer.Meta):
        read_only_fields = ["id", "code", "admin", "is_active", "programme_count", "course_count", "created_at", "updated_at"]
