from rest_framework import serializers

from apps.accounts.permissions import ensure_department_in_scope

from .models import Programme


class ProgrammeSerializer(serializers.ModelSerializer):
    department_code = serializers.CharField(source="department.code", read_only=True)

    class Meta:
        model = Programme
        fields = ["id", "name", "code", "department", "department_code", "duration_years", "qualification_level", "is_active", "created_at", "updated_at"]
        read_only_fields = ["id", "created_at", "updated_at"]

    def validate_code(self, value):
        value = value.strip().upper()
        qs = Programme.objects.filter(code=value)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("A programme with this code already exists.")
        return value

    def validate_duration_years(self, value):
        if not 1 <= value <= 8:
            raise serializers.ValidationError("Duration must be between 1 and 8 years.")
        return value

    def validate_department(self, dept):
        ensure_department_in_scope(self.context["request"].user, dept.pk)
        if not dept.is_active:
            raise serializers.ValidationError("Department is inactive.")
        return dept
