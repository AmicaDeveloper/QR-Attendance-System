from django.db import transaction
from rest_framework import serializers

from apps.accounts import services as account_services
from apps.accounts.models import RoleCode, User
from apps.accounts.permissions import ensure_department_in_scope

from .models import LecturerProfile


class LecturerSerializer(serializers.ModelSerializer):
    email = serializers.EmailField(source="user.email")
    full_name = serializers.CharField(source="user.full_name", max_length=150)
    phone = serializers.CharField(source="user.phone", required=False, allow_blank=True, max_length=30)
    is_active = serializers.BooleanField(source="user.is_active", read_only=True)
    department_code = serializers.CharField(source="department.code", read_only=True)

    class Meta:
        model = LecturerProfile
        fields = ["id", "email", "full_name", "phone", "is_active", "staff_id", "department", "department_code", "created_at", "updated_at"]
        read_only_fields = ["id", "created_at", "updated_at"]

    def validate_email(self, value):
        value = value.strip().lower()
        qs = User.objects.filter(email__iexact=value)
        if self.instance:
            qs = qs.exclude(pk=self.instance.user_id)
        if qs.exists():
            raise serializers.ValidationError("A user with this email already exists.")
        return value

    def validate_staff_id(self, value):
        value = value.strip().upper()
        qs = LecturerProfile.objects.filter(staff_id=value)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("A lecturer with this staff ID already exists.")
        return value

    def validate_department(self, dept):
        ensure_department_in_scope(self.context["request"].user, dept.pk)
        if not dept.is_active:
            raise serializers.ValidationError("Department is inactive.")
        return dept

    @transaction.atomic
    def create(self, validated):
        u = validated.pop("user")
        user = account_services.create_account(email=u["email"], full_name=u["full_name"], phone=u.get("phone", ""),
                                               role_code=RoleCode.LECTURER, actor=self.context["request"].user)
        return LecturerProfile.objects.create(user=user, **validated)

    @transaction.atomic
    def update(self, instance, validated):
        u = validated.pop("user", {})
        if u:
            for k, v in u.items():
                setattr(instance.user, k, v)
            instance.user.save(update_fields=[*u, "updated_at"])
        for k, v in validated.items():
            setattr(instance, k, v)
        instance.save()
        return instance
