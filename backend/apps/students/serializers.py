from django.db import transaction
from rest_framework import serializers

from apps.accounts import services as account_services
from apps.accounts.models import RoleCode, User
from apps.accounts.permissions import ensure_department_in_scope

from .models import StudentProfile


class StudentSerializer(serializers.ModelSerializer):
    email = serializers.EmailField(source="user.email", required=False, allow_blank=True)
    full_name = serializers.CharField(source="user.full_name", max_length=150)
    phone = serializers.CharField(source="user.phone", required=False, allow_blank=True, max_length=30)
    is_active = serializers.BooleanField(source="user.is_active", read_only=True)
    student_no = serializers.CharField(required=False, allow_blank=True, max_length=60)
    device_id = serializers.CharField(read_only=True)
    device_info = serializers.CharField(read_only=True)
    device_registered_at = serializers.DateTimeField(read_only=True)
    programme_code = serializers.CharField(source="programme.code", read_only=True)
    department_code = serializers.CharField(source="department.code", read_only=True)

    class Meta:
        model = StudentProfile
        fields = [
            "id", "email", "full_name", "phone", "is_active", "registration_number", "student_no",
            "device_id", "device_info", "device_registered_at",
            "programme", "programme_code", "department", "department_code", "year_of_study",
            "intake_year", "created_at", "updated_at",
        ]
        read_only_fields = ["id", "department", "device_id", "device_info", "device_registered_at", "created_at", "updated_at"]

    def validate_email(self, value):
        if not value:
            return ""
        value = value.strip().lower()
        qs = User.objects.filter(email__iexact=value)
        if self.instance:
            qs = qs.exclude(pk=self.instance.user_id)
        if qs.exists():
            raise serializers.ValidationError("A user with this email already exists.")
        return value

    def validate_registration_number(self, value):
        value = value.strip().upper()
        qs = StudentProfile.objects.filter(registration_number__iexact=value)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("A student with this registration number already exists.")
        return value

    def validate_student_no(self, value):
        if not value:
            return None
        value = value.strip().upper()
        if len(value) < 22:
            raise serializers.ValidationError("Student number must be at least 22 characters (e.g. BCSIT/04/028D/AUG/2026).")
        qs = StudentProfile.objects.filter(student_no__iexact=value)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("A student with this student number already exists.")
        return value

    def validate_programme(self, programme):
        ensure_department_in_scope(self.context["request"].user, programme.department_id)
        if not programme.is_active:
            raise serializers.ValidationError("Programme is inactive.")
        return programme

    def validate(self, attrs):
        programme = attrs.get("programme", getattr(self.instance, "programme", None))
        year = attrs.get("year_of_study", getattr(self.instance, "year_of_study", 1))
        if programme and not 1 <= year <= programme.duration_years:
            raise serializers.ValidationError({"year_of_study": f"Must be between 1 and {programme.duration_years} for this programme."})
        return attrs

    @transaction.atomic
    def create(self, validated):
        user_data = validated.pop("user")
        reg_no = validated["registration_number"].strip().upper()
        email = (user_data.get("email") or "").strip().lower()
        if not email:
            clean_reg = reg_no.lower().replace("/", "_").replace(" ", "")
            email = f"{clean_reg}@student.ku.ac.ug"
        user = account_services.create_account(
            email=email, full_name=user_data["full_name"], phone=user_data.get("phone", ""),
            role_code=RoleCode.STUDENT, actor=self.context["request"].user,
        )
        programme = validated["programme"]
        return StudentProfile.objects.create(user=user, department=programme.department, **validated)

    @transaction.atomic
    def update(self, instance, validated):
        user_data = validated.pop("user", {})
        if user_data:
            for k, v in user_data.items():
                setattr(instance.user, k, v)
            instance.user.save(update_fields=[*user_data, "updated_at"])
        for k, v in validated.items():
            setattr(instance, k, v)
        if "programme" in validated:
            instance.department = validated["programme"].department
        instance.save()
        return instance
