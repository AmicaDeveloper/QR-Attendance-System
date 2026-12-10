"""Reusable role- and department-scoped viewset base used by the academic modules."""
from rest_framework import viewsets
from rest_framework.permissions import SAFE_METHODS, BasePermission

from apps.audit_logs import services as audit

from .models import RoleCode
from .permissions import department_scope, role_codes

ALL_DATA_ROLES = (RoleCode.SUPER_ADMIN, RoleCode.ACADEMIC_ADMIN, RoleCode.LECTURER, RoleCode.STUDENT)
ADMIN_ROLES = (RoleCode.SUPER_ADMIN, RoleCode.ACADEMIC_ADMIN)


class RoleBasedPermission(BasePermission):
    """Reads need a role in view.read_roles, writes a role in view.write_roles; academic-admin writes are department-scoped."""

    message = "You do not have permission to perform this action."

    def has_permission(self, request, view):
        roles = view.read_roles if request.method in SAFE_METHODS else view.write_roles
        return bool(role_codes(request.user) & set(roles))

    def has_object_permission(self, request, view, obj):
        if request.method in SAFE_METHODS:
            return True
        scope = department_scope(request.user)
        return scope is None or view.object_department_id(obj) in scope


class RoleScopedModelViewSet(viewsets.ModelViewSet):
    permission_classes = [RoleBasedPermission]
    http_method_names = ["get", "post", "patch", "head", "options"]  # no hard deletes; use is_active / end actions
    read_roles = ALL_DATA_ROLES
    write_roles = (RoleCode.SUPER_ADMIN,)
    audit_prefix = "OBJECT"

    def object_department_id(self, obj):
        return obj.department_id

    def base_queryset(self):
        raise NotImplementedError

    def filter_for_roles(self, qs):
        """Row-level visibility. Default: everything the role may read."""
        return qs

    def get_queryset(self):
        return self.filter_for_roles(self.base_queryset())

    def perform_create(self, serializer):
        obj = serializer.save()
        audit.record(action=f"{self.audit_prefix}_CREATED", request=self.request, target=obj)

    def perform_update(self, serializer):
        obj = serializer.save()
        audit.record(action=f"{self.audit_prefix}_UPDATED", request=self.request, target=obj, metadata={"fields": sorted(serializer.validated_data)})
