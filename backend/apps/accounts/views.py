"""Super-administrator user management (Phase 3). Department-scoped management arrives with students/lecturers."""
import django_filters
from django.db import transaction
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from apps.audit_logs import services as audit

from . import services
from .models import Role, RoleCode, User, UserRole
from .permissions import IsSuperAdmin
from .serializers import (
    RoleAssignmentSerializer,
    UserCreateSerializer,
    UserSerializer,
    UserUpdateSerializer,
)


class UserFilter(django_filters.FilterSet):
    role = django_filters.CharFilter(field_name="user_roles__role__code")

    class Meta:
        model = User
        fields = ["is_active", "role"]


class UserViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.CreateModelMixin, mixins.UpdateModelMixin, viewsets.GenericViewSet):
    permission_classes = [IsSuperAdmin]
    filterset_class = UserFilter
    search_fields = ["email", "full_name"]
    ordering_fields = ["full_name", "email", "created_at"]
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_queryset(self):
        return User.objects.prefetch_related("user_roles__role").distinct()

    def get_serializer_class(self):
        return {"create": UserCreateSerializer, "partial_update": UserUpdateSerializer}.get(self.action, UserSerializer)

    def create(self, request, *args, **kwargs):
        ser = UserCreateSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        roles = ser.validated_data.pop("roles", [])
        with transaction.atomic():
            user = User(**ser.validated_data, must_change_password=True)
            user.set_unusable_password()  # the user sets their own password via the emailed link
            user.save()
            for item in roles:
                UserRole.objects.create(user=user, role=Role.objects.get(code=item["role"]), department=item.get("department"), assigned_by=request.user)
        services.send_password_reset_email(user, setup=True)
        audit.record(action="USER_CREATED", request=request, target=user, metadata={"roles": [r["role"] for r in roles]})
        return Response(UserSerializer(self.get_queryset().get(pk=user.pk)).data, status=status.HTTP_201_CREATED)

    def partial_update(self, request, *args, **kwargs):
        user = self.get_object()
        ser = UserUpdateSerializer(user, data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        ser.save()
        audit.record(action="USER_UPDATED", request=request, target=user, metadata={"fields": sorted(ser.validated_data)})
        return Response(UserSerializer(self.get_queryset().get(pk=user.pk)).data)

    @action(detail=True, methods=["post"])
    def deactivate(self, request, pk=None):
        user = self.get_object()
        if user.pk == request.user.pk:
            raise ValidationError({"detail": "You cannot deactivate your own account."})
        if _is_last_super_admin(user):
            raise ValidationError({"detail": "The last active super administrator cannot be deactivated."})
        with transaction.atomic():
            user.is_active = False
            user.save(update_fields=["is_active", "updated_at"])
            services.revoke_all_refresh_tokens(user)
        audit.record(action="USER_DEACTIVATED", request=request, target=user)
        return Response(UserSerializer(user).data)

    @action(detail=True, methods=["post"])
    def activate(self, request, pk=None):
        user = self.get_object()
        user.is_active = True
        user.save(update_fields=["is_active", "updated_at"])
        audit.record(action="USER_ACTIVATED", request=request, target=user)
        return Response(UserSerializer(user).data)

    @action(detail=True, methods=["post"])
    def unlock(self, request, pk=None):
        user = self.get_object()
        user.failed_login_count, user.locked_until = 0, None
        user.save(update_fields=["failed_login_count", "locked_until", "updated_at"])
        audit.record(action="USER_UNLOCKED", request=request, target=user)
        return Response(UserSerializer(user).data)

    @action(detail=True, methods=["post"], url_path="send-password-reset")
    def send_password_reset(self, request, pk=None):
        user = self.get_object()
        services.send_password_reset_email(user)
        audit.record(action="PASSWORD_RESET_SENT_BY_ADMIN", request=request, target=user)
        return Response({"detail": "Password reset email sent."})

    @action(detail=True, methods=["post"], url_path="roles")
    def assign_role(self, request, pk=None):
        user = self.get_object()
        ser = RoleAssignmentSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        role, dept = ser.validated_data["role"], ser.validated_data.get("department")
        if UserRole.objects.filter(user=user, role__code=role, department=dept).exists():
            raise ValidationError({"role": "User already has this role."})
        UserRole.objects.create(user=user, role=Role.objects.get(code=role), department=dept, assigned_by=request.user)
        audit.record(action="ROLE_ASSIGNED", request=request, target=user, metadata={"role": role, "department": str(dept.pk) if dept else None})
        return Response(UserSerializer(self.get_queryset().get(pk=user.pk)).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"], url_path="roles/revoke")
    def revoke_role(self, request, pk=None):
        user = self.get_object()
        ser = RoleAssignmentSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        role, dept = ser.validated_data["role"], ser.validated_data.get("department")
        if role == RoleCode.SUPER_ADMIN and (user.pk == request.user.pk or _is_last_super_admin(user)):
            raise ValidationError({"detail": "The last super administrator role (or your own) cannot be revoked."})
        deleted, _ = UserRole.objects.filter(user=user, role__code=role, department=dept).delete()
        if not deleted:
            raise ValidationError({"role": "User does not have this role."})
        audit.record(action="ROLE_REVOKED", request=request, target=user, metadata={"role": role, "department": str(dept.pk) if dept else None})
        return Response(UserSerializer(self.get_queryset().get(pk=user.pk)).data)


def _is_last_super_admin(user):
    if not user.user_roles.filter(role__code=RoleCode.SUPER_ADMIN).exists():
        return False
    others = User.objects.filter(is_active=True, user_roles__role__code=RoleCode.SUPER_ADMIN).exclude(pk=user.pk)
    return not others.exists()
